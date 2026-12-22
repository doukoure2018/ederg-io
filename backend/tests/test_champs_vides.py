"""Un champ facultatif laissé vide dans un formulaire arrive comme une chaîne vide : il doit valoir « rien »."""

from tests.test_rapports import logistique  # noqa: F401


def test_entrepot_sans_localite(client, logistique):
    r = client.post("/api/entrepots", headers=logistique, json={"nom": "Entrepôt A", "localite": ""})
    assert r.status_code == 201, r.text
    assert r.json()["localite"] is None
    r = client.patch(f"/api/entrepots/{r.json()['id']}", headers=logistique, json={"localite": "   "})
    assert r.status_code == 200, r.text


def test_point_de_vente_sans_localite(client, logistique):
    r = client.post("/api/points-de-vente", headers=logistique, json={"numero": "", "nom": "PDV A", "localite": ""})
    assert r.status_code == 201, r.text
    assert r.json()["localite"] is None and r.json()["numero"] is None


def test_utilisateur_sans_telephone(client, admin):
    r = client.post(
        "/api/utilisateurs", headers=admin, json={"identifiant": "fatou", "nom": "Fatou", "role": "LOGISTIQUE", "telephone": ""}
    )
    assert r.status_code == 201, r.text
    assert r.json()["utilisateur"]["telephone"] is None


def test_commande_sans_commentaire(client, logistique):
    e = client.post("/api/entrepots", headers=logistique, json={"nom": "Entrepôt A"}).json()
    p = client.post("/api/points-de-vente", headers=logistique, json={"nom": "PDV A"}).json()
    r = client.post(
        "/api/commandes", headers=logistique, json={"pdv_id": p["id"], "entrepot_id": e["id"], "quantite": 1, "commentaire": ""}
    )
    assert r.status_code == 201, r.text


def test_longueur_toujours_controlee(client, logistique):
    r = client.post("/api/entrepots", headers=logistique, json={"nom": "Entrepôt A", "localite": "x" * 81})
    assert r.status_code == 422


def test_champs_facultatifs_envoyes_a_null(client, logistique, admin):
    # C'est ce que les écrans envoient pour un champ laissé vide.
    e = client.post("/api/entrepots", headers=logistique, json={"nom": "Entrepôt B", "localite": None})
    assert e.status_code == 201, e.text
    p = client.post("/api/points-de-vente", headers=logistique, json={"numero": None, "nom": "PDV B", "localite": None})
    assert p.status_code == 201, p.text
    u = client.post(
        "/api/utilisateurs", headers=admin, json={"identifiant": "awa", "nom": "Awa", "role": "LOGISTIQUE", "telephone": None}
    )
    assert u.status_code == 201, u.text
    c = client.post(
        "/api/commandes",
        headers=logistique,
        json={"pdv_id": p.json()["id"], "entrepot_id": e.json()["id"], "quantite": 1, "commentaire": None},
    )
    assert c.status_code == 201, c.text
    r = client.post(
        f"/api/entrepots/{e.json()['id']}/entrees",
        headers=logistique,
        json={"lignes": [{"numero": "24410000001111"}], "commentaire": None, "simulation": True},
    )
    assert r.status_code == 200, r.text
