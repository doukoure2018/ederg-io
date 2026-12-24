import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.bootstrap import creer_premier_admin
from app.database import SessionLocal
from app.main import app
from app.models import JournalAction, Role, Utilisateur
from tests.conftest import connecter, creer

NOUVEAU = {"identifiant": "Mamadou.Sow", "nom": "  Mamadou   Sow ", "telephone": "620 00 00 00", "role": "SUIVI_ENTREPOT"}


@pytest.mark.parametrize("role", [Role.LOGISTIQUE, Role.SUIVI_ENTREPOT])
def test_gestion_des_comptes_reservee_a_l_admin(client, role):
    cible = creer("cible", Role.LOGISTIQUE)
    creer("simple", role)
    entetes = connecter(client, "simple")
    appels = [
        client.get("/api/utilisateurs", headers=entetes),
        client.post("/api/utilisateurs", headers=entetes, json=NOUVEAU),
        client.patch(f"/api/utilisateurs/{cible}", headers=entetes, json={"actif": False}),
        client.post(f"/api/utilisateurs/{cible}/reinitialiser-mot-de-passe", headers=entetes),
    ]
    assert [r.status_code for r in appels] == [403] * 4
    assert client.get("/api/utilisateurs").status_code == 401


def test_creation_puis_premiere_connexion(client, admin):
    r = client.post("/api/utilisateurs", headers=admin, json=NOUVEAU)
    assert r.status_code == 201
    corps = r.json()
    assert corps["utilisateur"]["identifiant"] == "mamadou.sow"
    assert corps["utilisateur"]["nom"] == "Mamadou Sow"
    assert corps["utilisateur"]["doit_changer_mot_de_passe"] is True
    # Le secret temporaire est un code de 6 chiffres.
    assert len(corps["mot_de_passe_temporaire"]) == 6 and corps["mot_de_passe_temporaire"].isdigit()

    nouveau = TestClient(app)
    r = nouveau.post(
        "/api/auth/connexion",
        json={"identifiant": "mamadou.sow", "mot_de_passe": corps["mot_de_passe_temporaire"]},
    )
    assert r.status_code == 200
    assert r.json()["utilisateur"]["doit_changer_mot_de_passe"] is True

    with SessionLocal() as db:
        actions = db.scalars(select(JournalAction.action)).all()
    assert "UTILISATEUR_CREE" in actions


def test_identifiant_deja_utilise(client, admin):
    assert client.post("/api/utilisateurs", headers=admin, json=NOUVEAU).status_code == 201
    r = client.post("/api/utilisateurs", headers=admin, json={**NOUVEAU, "identifiant": "MAMADOU.SOW"})
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "IDENTIFIANT_DEJA_UTILISE"


@pytest.mark.parametrize(
    "champs", [{"identifiant": "a b"}, {"identifiant": "ab"}, {"nom": " "}, {"role": "CHEF"}]
)
def test_creation_refusee_si_donnees_invalides(client, admin, champs):
    r = client.post("/api/utilisateurs", headers=admin, json={**NOUVEAU, **champs})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "DONNEES_INVALIDES"


def test_liste_filtree(client, admin):
    creer("fatou", Role.LOGISTIQUE)
    creer("ibrahima", Role.SUIVI_ENTREPOT, actif=False)

    def identifiants(**params):
        return {u["identifiant"] for u in client.get("/api/utilisateurs", headers=admin, params=params).json()}

    assert identifiants() == {"admin", "fatou", "ibrahima"}
    assert identifiants(role="LOGISTIQUE") == {"fatou"}
    assert identifiants(actif=False) == {"ibrahima"}
    assert identifiants(recherche="FAT") == {"fatou"}


def test_modification(client, admin):
    cible = creer("fatou", Role.SUIVI_ENTREPOT)
    r = client.patch(
        f"/api/utilisateurs/{cible}", headers=admin, json={"nom": "Fatou Diallo", "role": "LOGISTIQUE"}
    )
    assert r.status_code == 200
    assert (r.json()["nom"], r.json()["role"], r.json()["actif"]) == ("Fatou Diallo", "LOGISTIQUE", True)
    assert client.patch("/api/utilisateurs/9999", headers=admin, json={"nom": "Personne"}).status_code == 404


def test_desactivation_coupe_l_acces_immediatement(client, admin):
    cible = creer("fatou", Role.LOGISTIQUE)
    fatou = TestClient(app)
    entetes = connecter(fatou, "fatou")
    assert fatou.get("/api/auth/moi", headers=entetes).status_code == 200

    assert client.patch(f"/api/utilisateurs/{cible}", headers=admin, json={"actif": False}).status_code == 200

    assert fatou.get("/api/auth/moi", headers=entetes).status_code == 401
    assert fatou.post("/api/auth/rafraichir").status_code == 401


def test_un_admin_ne_peut_pas_se_retirer_ses_droits(client, admin):
    with SessionLocal() as db:
        moi = db.scalar(select(Utilisateur.id).where(Utilisateur.identifiant == "admin"))
    for champs in ({"actif": False}, {"role": "LOGISTIQUE"}):
        r = client.patch(f"/api/utilisateurs/{moi}", headers=admin, json=champs)
        assert r.status_code == 400
        assert r.json()["detail"]["code"] == "ACTION_SUR_SOI"
    # Modifier son propre nom reste permis.
    assert client.patch(f"/api/utilisateurs/{moi}", headers=admin, json={"nom": "Admin Principal"}).status_code == 200


def test_un_second_admin_peut_etre_retire_mais_il_en_reste_toujours_un(client, admin):
    second = creer("second", Role.ADMIN)
    assert client.patch(f"/api/utilisateurs/{second}", headers=admin, json={"actif": False}).status_code == 200
    with SessionLocal() as db:
        actifs = db.scalars(
            select(Utilisateur.identifiant).where(Utilisateur.role == "ADMIN", Utilisateur.actif)
        ).all()
    assert actifs == ["admin"]


def test_reinitialisation_du_mot_de_passe(client, admin):
    cible = creer("fatou", Role.LOGISTIQUE)
    fatou = TestClient(app)
    entetes = connecter(fatou, "fatou")

    r = client.post(f"/api/utilisateurs/{cible}/reinitialiser-mot-de-passe", headers=admin)
    assert r.status_code == 200
    temporaire = r.json()["mot_de_passe_temporaire"]

    # Les sessions ouvertes tombent, l'ancien mot de passe ne marche plus, le temporaire oui.
    assert fatou.get("/api/auth/moi", headers=entetes).status_code == 401
    assert fatou.post("/api/auth/rafraichir").status_code == 401
    r = fatou.post("/api/auth/connexion", json={"identifiant": "fatou", "mot_de_passe": "MotDePasse-123"})
    assert r.status_code == 401
    r = fatou.post("/api/auth/connexion", json={"identifiant": "fatou", "mot_de_passe": temporaire})
    assert r.status_code == 200
    assert r.json()["utilisateur"]["doit_changer_mot_de_passe"] is True


def test_reinitialisation_leve_le_verrouillage(client, admin):
    cible = creer("fatou", Role.LOGISTIQUE)
    fatou = TestClient(app)
    for _ in range(3):
        fatou.post("/api/auth/connexion", json={"identifiant": "fatou", "mot_de_passe": "faux"})
    temporaire = client.post(f"/api/utilisateurs/{cible}/reinitialiser-mot-de-passe", headers=admin).json()[
        "mot_de_passe_temporaire"
    ]
    r = fatou.post("/api/auth/connexion", json={"identifiant": "fatou", "mot_de_passe": temporaire})
    assert r.status_code == 200


def test_premier_admin_cree_une_seule_fois(monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("ADMIN_PASSWORD", "Initial-12345")
    get_settings.cache_clear()
    try:
        assert creer_premier_admin() is True
        assert creer_premier_admin() is False
        with SessionLocal() as db:
            admins = db.scalars(select(Utilisateur)).all()
        assert [(a.identifiant, a.role, a.doit_changer_mot_de_passe) for a in admins] == [("admin", "ADMIN", True)]
    finally:
        get_settings.cache_clear()
