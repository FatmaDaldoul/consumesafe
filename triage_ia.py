"""Triage IA d'un rapport de securite (Trivy ou Semgrep, au format JSON) avec Ollama.

Principe : tout ce qui est deterministe (gravite, correctif disponible ou non, regroupement
des paquets) est calcule ici, en Python. Le modele local ne sert qu'a rediger un court resume
et une recommandation. Ainsi un petit modele ne peut pas se contredire sur la liste des alertes.

Usage :
    python triage_ia.py trivy.json
    python triage_ia.py semgrep.json
Variables facultatives : OLLAMA_URL (defaut http://localhost:11434), OLLAMA_MODEL (defaut llama3.2:3b)
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from collections import Counter

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2:3b")
MAX_LIGNES = 20  # nombre maximal de lignes affichees par section
ORDRE = {"CRITICAL": 0, "HIGH": 1, "ERROR": 1, "MEDIUM": 2, "WARNING": 2, "LOW": 3, "INFO": 3, "UNKNOWN": 4}


def lire_trivy(data):
    items = []
    for res in data.get("Results", []) or []:
        for v in res.get("Vulnerabilities", []) or []:
            correctif = v.get("FixedVersion") or ""
            items.append({
                "id": v.get("VulnerabilityID", "?"),
                "gravite": (v.get("Severity") or "UNKNOWN").upper(),
                "paquet": v.get("PkgName", "?"),
                "version": v.get("InstalledVersion", "?"),
                "correctif": correctif,
                "corrigeable": bool(correctif),
                "titre": (v.get("Title") or v.get("Description", ""))[:110],
            })
    return "Trivy", items


def lire_semgrep(data):
    items = []
    for r in data.get("results", []) or []:
        extra = r.get("extra", {})
        items.append({
            "id": r.get("check_id", "?"),
            "gravite": (extra.get("severity") or "UNKNOWN").upper(),
            "paquet": f'{r.get("path", "?")}:{r.get("start", {}).get("line", "?")}',
            "version": "",
            "correctif": "voir la regle",
            "corrigeable": True,
            "titre": extra.get("message", "")[:110],
        })
    return "Semgrep", items


def grouper(items):
    """Regroupe les lignes qui ont le meme identifiant et le meme statut (corrigeable ou non)."""
    groupes = {}
    for i in items:
        cle = (i["id"], i["corrigeable"])
        g = groupes.setdefault(cle, {"id": i["id"], "gravite": i["gravite"], "titre": i["titre"],
                                     "corrigeable": i["corrigeable"], "paquets": {}})
        g["paquets"][i["paquet"]] = (i["version"], i["correctif"])
    return sorted(groupes.values(), key=lambda g: (ORDRE.get(g["gravite"], 9), g["id"]))


def ligne(g):
    if g["corrigeable"]:
        detail = ", ".join(f"{p} {v} -> {c}" if v else p for p, (v, c) in g["paquets"].items())
    else:
        detail = ", ".join(f"{p} {v}".strip() for p, (v, _) in g["paquets"].items())
    return f'- **{g["id"]}** ({g["gravite"]}) : {detail}. {g["titre"]}'


def section(titre, groupes):
    if not groupes:
        return f"### {titre}\n\nAucune.\n"
    corps = "\n".join(ligne(g) for g in groupes[:MAX_LIGNES])
    reste = len(groupes) - MAX_LIGNES
    suite = f"\n- ... et {reste} autre(s) non affichee(s)." if reste > 0 else ""
    return f"### {titre}\n\n{corps}{suite}\n"


def verifier_url_locale(url):
    """Securite : on ne contacte qu'un Ollama local, en http (jamais file:// ni un serveur distant)."""
    analyse = urllib.parse.urlparse(url)
    if analyse.scheme != "http" or analyse.hostname not in ("localhost", "127.0.0.1"):
        sys.exit("OLLAMA_URL doit etre de la forme http://localhost:PORT ou http://127.0.0.1:PORT (securite).")


def demander_ollama(prompt):
    verifier_url_locale(OLLAMA_URL)
    corps = json.dumps({"model": MODEL, "prompt": prompt, "stream": False}).encode("utf-8")
    req = urllib.request.Request(OLLAMA_URL + "/api/generate", data=corps,
                                 headers={"Content-Type": "application/json"})
    # URL validee par verifier_url_locale (http + localhost uniquement) : exception acceptee
    with urllib.request.urlopen(req, timeout=600) as rep:  # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        return json.loads(rep.read().decode("utf-8")).get("response", "").strip()


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # accents dans la console Windows
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with open(sys.argv[1], "rb") as f:
        brut = f.read()
    # Windows PowerShell enregistre souvent en UTF-16 avec l'operateur > : on detecte le format
    if brut.startswith((b"\xff\xfe", b"\xfe\xff")):
        data = json.loads(brut.decode("utf-16"))
    else:
        data = json.loads(brut.decode("utf-8-sig"))

    outil, items = lire_semgrep(data) if "results" in data else lire_trivy(data)
    if not items:
        print(f"Aucune alerte {outil} dans {sys.argv[1]} : rien a trier.")
        return

    groupes = grouper(items)
    a_corriger = [g for g in groupes if g["corrigeable"]]
    a_surveiller = [g for g in groupes if not g["corrigeable"]]
    gravites = Counter(g["gravite"] for g in groupes)
    paquets = Counter(p for g in groupes for p in g["paquets"])
    top_paquets = ", ".join(p for p, _ in paquets.most_common(4))
    resume_chiffres = ", ".join(f"{n} {g}" for g, n in sorted(gravites.items(), key=lambda x: ORDRE.get(x[0], 9)))

    if outil == "Trivy" and not a_corriger:
        action = ("aucune alerte n'est corrigeable aujourd'hui : surveiller les correctifs a venir et "
                  "reconstruire regulierement l'image pour les recuperer. Ne propose pas de mise a jour precise")
    elif outil == "Trivy":
        action = ("reconstruire l'image avec une image de base a jour pour les alertes corrigeables, "
                  "surveiller les autres")
    else:
        action = "corriger le code en suivant le message de chaque regle, en commencant par les plus graves"
    prompt = (
        f"Tu es un ingenieur DevSecOps. Un scan {outil} d'une application Flask ConsumeSafe "
        f"(conteneur non-root) a trouve {len(groupes)} alertes distinctes : {resume_chiffres}. "
        f"{len(a_corriger)} ont un correctif publie, {len(a_surveiller)} n'en ont pas encore. "
        f"Elements les plus touches : {top_paquets}.\n"
        "Ecris en francais, en 3 phrases maximum : (1) le niveau de risque global ; "
        "(2) l'action recommandee (" + action + "). "
        "Regles : ne cite aucun identifiant CVE ni aucun numero de version ; ne dis jamais qu'une alerte "
        "sans correctif est un faux positif, elle reste un vrai risque.\n")

    print(f"{len(groupes)} alertes distinctes {outil} ({len(items)} lignes), resume par {MODEL}...\n")
    try:
        texte = demander_ollama(prompt)
    except Exception as e:
        sys.exit(f"Impossible de joindre Ollama ({OLLAMA_URL}) : {e}\nVerifiez que l'application Ollama est lancee.")

    parties = [f"# Triage IA du rapport {outil}\n", "## Resume (genere par le modele)\n", texte + "\n",
               "## Detail (calcule par le script, sans IA)\n",
               section("A corriger : un correctif existe" if outil == "Trivy"
                       else "A traiter : alertes du code (voir le message de la regle)", a_corriger)]
    if outil == "Trivy":
        parties.append(section("A surveiller : aucun correctif publie (le risque reste reel)", a_surveiller))
    parties.append(f"---\nResume redige par un modele local ({MODEL}), a relire par un humain avant toute decision. "
                   "Les listes ci-dessus viennent directement du rapport.\n")
    sortie = "\n".join(parties)
    print(sortie)
    nom = "triage_ia_" + outil.lower() + ".md"
    with open(nom, "w", encoding="utf-8") as f:
        f.write(sortie)
    print(f"Resultat enregistre dans {nom}")


if __name__ == "__main__":
    main()
