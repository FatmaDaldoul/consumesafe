import json
import re
import unicodedata
from pathlib import Path

from flask import Flask, jsonify, render_template, request

app = Flask(__name__)

DATA_FILE = Path(__file__).parent / "produits.json"
with open(DATA_FILE, encoding="utf-8-sig") as f:
    PRODUITS = json.load(f)


def normaliser(texte):
    """Minuscules, sans accents, sans ponctuation."""
    texte = unicodedata.normalize("NFD", texte.lower())
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]", "", texte).strip()


def rechercher(requete):
    q = normaliser(requete)
    if not q:
        return []
    resultats = []
    for p in PRODUITS:
        noms = [p["nom"]] + p["marques"]
        if any(q in normaliser(n) or normaliser(n) in q for n in noms if normaliser(n)):
            resultats.append(p)
    return resultats


def code_barres_israelien(requete):
    """Les codes-barres commençant par 729 correspondent à Israël."""
    code = requete.strip().replace(" ", "")
    return code.isdigit() and 8 <= len(code) <= 13 and code.startswith("729")


@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    categorie = request.args.get("categorie", "").strip()
    categories = sorted({p["categorie"] for p in PRODUITS})

    resultats = rechercher(q) if q else []
    liste = [p for p in PRODUITS if not categorie or p["categorie"] == categorie]

    return render_template(
        "index.html",
        q=q,
        categorie=categorie,
        categories=categories,
        resultats=resultats,
        liste=sorted(liste, key=lambda p: p["nom"].lower()),
        israel=code_barres_israelien(q) if q else False,
        total=len(PRODUITS),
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
    app.run(host="0.0.0.0", port=5000)
