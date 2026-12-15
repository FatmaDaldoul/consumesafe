from flask import Flask, request, render_template_string

app = Flask(__name__)

# Produit boycotté -> alternatives tunisiennes (à compléter)
BOYCOTT = {
    "coca-cola": ["Boga Cola"],
    "pepsi": ["Boga Cola"],
    "evian": ["Safia"],
}

PAGE = """
<h1>ConsumeSafe</h1>
<form method="post">
  <input name="produit" placeholder="Nom du produit" required>
  <button>Vérifier</button>
</form>
{% if resultat is not none %}
  {% if resultat %}
    <p style="color:red"><b>⚠ Produit boycotté !</b></p>
    <p>Alternatives tunisiennes : {{ resultat | join(", ") }}</p>
  {% else %}
    <p style="color:green">✅ Ce produit n'est pas dans la liste.</p>
  {% endif %}
{% endif %}
"""

@app.route("/", methods=["GET", "POST"])
def index():
    resultat = None
    if request.method == "POST":
        nom = request.form["produit"].strip().lower()
        resultat = BOYCOTT.get(nom, [])
    return render_template_string(PAGE, resultat=resultat)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
