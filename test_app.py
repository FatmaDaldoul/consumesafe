from app import app, rechercher


def test_marque_boycottee_trouvee():
    assert rechercher("Coca")[0]["nom"] == "Coca-Cola"


def test_accents_et_majuscules():
    assert rechercher("NESCAFÉ")


def test_produit_inconnu():
    assert rechercher("lait frais local") == []


def test_api_verifier():
    r = app.test_client().get("/api/verifier?q=pepsi")
    assert r.status_code == 200
    assert r.get_json()["boycotte"] is True


def test_sante():
    assert app.test_client().get("/sante").status_code == 200


def test_base_onu_recherche():
    assert rechercher("Shufersal")
    assert rechercher("Motorola")


def test_nombre_entrees():
    assert len(app.test_client().get("/api/produits").get_json()) > 200
