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


def test_lu_est_detecte():
    assert any(p["nom"] == "Mondelez" for p in rechercher("Lu"))


def test_saida_avec_nuance():
    res = rechercher("Saïda")
    assert any(p["niveau"] == "Marque locale à nuancer" for p in res)


def test_boga_signale_la_sfbt():
    res = rechercher("boga")
    assert res and "Coca-Cola" in res[0]["raison"]


def test_variantes_orthographe():
    assert rechercher("coca cola")
    assert rechercher("mcdonalds")
    assert rechercher("lays")


def test_pas_de_faux_positif_court():
    assert all(p["nom"] != "Mondelez" for p in rechercher("lait"))
