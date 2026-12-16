import json
import re
import unicodedata
from pathlib import Path

from flask import Flask, jsonify, render_template, request

app = Flask(__name__)

BASE = Path(__file__).parent
NIVEAU_ONU = "Base de donnÃ©es ONU (colonies)"


def charger(nom_fichier):
    with open(BASE / nom_fichier, encoding="utf-8-sig") as f:
        return json.load(f)


# Liste principale (BDS + campagnes populaires) puis base de donnÃ©es de l'ONU
PRODUITS = charger("produits.json") + charger("base_onu.json")


def normaliser(texte):
    """Minuscules, sans accents ni apostrophes, ponctuation remplacÃ©e par des espaces."""
    texte = unicodedata.normalize("NFD", texte.lower())
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    texte = texte.replace("'", "").replace("\u2019", "").replace("&", " and ")
    texte = re.sub(r"[^a-z0-9]+", " ", texte)
    return texte.strip()


def correspond(q, nom):
    """Vrai si la requÃªte q correspond au nom (dÃ©jÃ  normalisÃ©s)."""
    if not q or not nom:
        return False
    if q == nom:
        return True
    # La marque apparait comme mot entier dans la requete (ex. "biscuit lu")
    if re.search(r"\b" + re.escape(nom) + r"\b", q):
        return True
    # La requete est un mot entier du nom (ex. "cola" dans "coca cola")
    if re.search(r"\b" + re.escape(q) + r"\b", nom):
        return True
    # Debut de mot pour les requetes assez longues (ex. "nesc" -> "nescafe")
    return len(q) >= 4 and re.search(r"\b" + re.escape(q), nom) is not None


def rechercher(requete):
    q = normaliser(requete)
    if len(q) < 2:
        return []
    resultats = []
    for p in PRODUITS:
        noms = [p["nom"]] + p["marques"]
        if any(correspond(q, normaliser(n)) for n in noms):
            resultats.append(p)
    return resultats


def code_barres_israelien(requete):
    """Les codes-barres commenÃ§ant par 729 correspondent Ã  IsraÃ«l."""
    code = requete.strip().replace(" ", "")
    return code.isdigit() and 8 <= len(code) <= 13 and code.startswith("729")


@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    categorie = request.args.get("categorie", "").strip()
    niveau = request.args.get("niveau", "").strip()
    categories = sorted({p["categorie"] for p in PRODUITS})
    niveaux = sorted({p["niveau"] for p in PRODUITS})

    resultats = rechercher(q) if q else []
    liste = [
        p for p in PRODUITS
        if (not categorie or p["categorie"] == categorie)
        and (not niveau or p["niveau"] == niveau)
        # La base ONU (208 entrÃ©es) n'est affichÃ©e que si on la demande
        and (niveau == NIVEAU_ONU or p["niveau"] != NIVEAU_ONU)
    ]

    return render_template(
        "index.html",
        q=q,
        categorie=categorie,
        niveau=niveau,
        categories=categories,
        niveaux=niveaux,
        resultats=resultats,
        liste=sorted(liste, key=lambda p: p["nom"].lower()),
        israel=code_barres_israelien(q) if q else False,
        total=len(PRODUITS),
        total_onu=sum(1 for p in PRODUITS if p["niveau"] == NIVEAU_ONU),
        niveau_onu=NIVEAU_ONU,
    )


@app.route("/api/produits")
def api_produits():
    return jsonify(PRODUITS)


@app.route("/api/verifier")
def api_verifier():
    q = request.args.get("q", "")
    res = rechercher(q)
    return jsonify({"requete": q, "boycotte": bool(res), "resultats": res})


@app.route("/sante")
def sante():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)

