from fastapi.testclient import TestClient

from app.main import app
from app.models import Role
from tests.conftest import MOT_DE_PASSE, connecter, creer


def test_connexion_reussie_ignore_la_casse_de_l_identifiant(client):
    creer("fatou", Role.LOGISTIQUE)
    r = client.post("/api/auth/connexion", json={"identifiant": " Fatou ", "mot_de_passe": MOT_DE_PASSE})
    assert r.status_code == 200
    assert r.json()["utilisateur"]["role"] == "LOGISTIQUE"
    assert "mot_de_passe_hash" not in r.json()["utilisateur"]


def test_meme_reponse_pour_mauvais_mot_de_passe_compte_inconnu_et_compte_inactif(client):
    creer("fatou", Role.LOGISTIQUE)
    creer("ancien", Role.LOGISTIQUE, actif=False)
    reponses = [
        client.post("/api/auth/connexion", json={"identifiant": i, "mot_de_passe": m})
        for i, m in [("fatou", "faux"), ("inconnu", MOT_DE_PASSE), ("ancien", MOT_DE_PASSE)]
    ]
    assert {r.status_code for r in reponses} == {401}
    assert {r.json()["detail"]["code"] for r in reponses} == {"IDENTIFIANTS_INVALIDES"}


def test_verrouillage_apres_trop_d_echecs(client):
    creer("fatou", Role.LOGISTIQUE)
    for _ in range(3):
        r = client.post("/api/auth/connexion", json={"identifiant": "fatou", "mot_de_passe": "faux"})
        assert r.status_code == 401
    # Même le bon mot de passe est refusé pendant le verrouillage.
    r = client.post("/api/auth/connexion", json={"identifiant": "fatou", "mot_de_passe": MOT_DE_PASSE})
    assert r.status_code == 429
    assert r.json()["detail"]["code"] == "COMPTE_VERROUILLE"


def test_route_protegee_sans_jeton(client):
    assert client.get("/api/auth/moi").status_code == 401
    assert client.get("/api/auth/moi", headers={"Authorization": "Bearer n-importe-quoi"}).status_code == 401


def test_mot_de_passe_temporaire_bloque_tout_sauf_le_changement(client):
    creer("admin", Role.ADMIN, doit_changer=True)
    entetes = connecter(client, "admin")

    assert client.get("/api/auth/moi", headers=entetes).status_code == 200
    r = client.get("/api/utilisateurs", headers=entetes)
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "MOT_DE_PASSE_A_CHANGER"

    r = client.post(
        "/api/auth/changer-mot-de-passe", headers=entetes, json={"ancien": MOT_DE_PASSE, "nouveau": "Nouveau-456"}
    )
    assert r.status_code == 200
    assert r.json()["utilisateur"]["doit_changer_mot_de_passe"] is False

    # L'ancien jeton d'accès ne vaut plus rien, le nouveau ouvre l'accès.
    assert client.get("/api/utilisateurs", headers=entetes).status_code == 401
    nouveaux = {"Authorization": f"Bearer {r.json()['jeton_acces']}"}
    assert client.get("/api/utilisateurs", headers=nouveaux).status_code == 200
    connecter(client, "admin", "Nouveau-456")


def test_changement_de_mot_de_passe_refuse(client):
    creer("fatou", Role.LOGISTIQUE)
    entetes = connecter(client, "fatou")
    url = "/api/auth/changer-mot-de-passe"

    r = client.post(url, headers=entetes, json={"ancien": "faux", "nouveau": "Nouveau-456"})
    assert r.json()["detail"]["code"] == "ANCIEN_MOT_DE_PASSE_INCORRECT"
    r = client.post(url, headers=entetes, json={"ancien": MOT_DE_PASSE, "nouveau": MOT_DE_PASSE})
    assert r.json()["detail"]["code"] == "MOT_DE_PASSE_IDENTIQUE"
    r = client.post(url, headers=entetes, json={"ancien": MOT_DE_PASSE, "nouveau": "court"})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "DONNEES_INVALIDES"


def test_changer_son_mot_de_passe_deconnecte_les_autres_appareils(client):
    creer("fatou", Role.LOGISTIQUE)
    autre = TestClient(app)
    connecter(autre, "fatou")
    entetes = connecter(client, "fatou")

    client.post(
        "/api/auth/changer-mot-de-passe", headers=entetes, json={"ancien": MOT_DE_PASSE, "nouveau": "Nouveau-456"}
    )
    assert autre.post("/api/auth/rafraichir").status_code == 401
    assert client.post("/api/auth/rafraichir").status_code == 200


def test_rafraichissement_a_usage_unique(client):
    creer("fatou", Role.LOGISTIQUE)
    connecter(client, "fatou")
    ancien = client.cookies.get("ederg_session")

    r = client.post("/api/auth/rafraichir")
    assert r.status_code == 200
    assert client.get(
        "/api/auth/moi", headers={"Authorization": f"Bearer {r.json()['jeton_acces']}"}
    ).status_code == 200

    rejoue = TestClient(app)
    rejoue.cookies.set("ederg_session", ancien, path="/api/auth")
    assert rejoue.post("/api/auth/rafraichir").status_code == 401


def test_cookie_de_session_protege(client):
    creer("fatou", Role.LOGISTIQUE)
    r = client.post("/api/auth/connexion", json={"identifiant": "fatou", "mot_de_passe": MOT_DE_PASSE})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api/auth" in cookie


def test_deconnexion(client):
    creer("fatou", Role.LOGISTIQUE)
    connecter(client, "fatou")
    ancien = client.cookies.get("ederg_session")
    assert client.post("/api/auth/deconnexion").status_code == 204

    rejoue = TestClient(app)
    rejoue.cookies.set("ederg_session", ancien, path="/api/auth")
    assert rejoue.post("/api/auth/rafraichir").status_code == 401
