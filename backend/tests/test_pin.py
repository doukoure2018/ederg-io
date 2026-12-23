from app.models import Role
from tests.conftest import MOT_DE_PASSE, connecter, creer


def poser(client, h, pin="2580", mot_de_passe=MOT_DE_PASSE, appareil=None):
    return client.post("/api/auth/pin", headers=h, json={"pin": pin, "mot_de_passe": mot_de_passe, "appareil": appareil})


def entrer(client, appareil, pin):
    return client.post("/api/auth/connexion-pin", json={"appareil": appareil, "pin": pin})


def test_pin_ouvre_une_session_pour_chaque_profil(client):
    for identifiant, role in [("admin1", Role.ADMIN), ("logi", Role.LOGISTIQUE), ("magasin", Role.SUIVI_ENTREPOT)]:
        creer(identifiant, role)
        r = poser(client, connecter(client, identifiant))
        assert r.status_code == 201, r.text
        session = entrer(client, r.json()["appareil"], "2580")
        assert session.status_code == 200
        assert session.json()["utilisateur"]["identifiant"] == identifiant
        jeton = session.json()["jeton_acces"]
        assert client.get("/api/auth/moi", headers={"Authorization": f"Bearer {jeton}"}).status_code == 200


def test_pin_refuse_sans_mot_de_passe_ni_code_solide(client):
    creer("logi", Role.LOGISTIQUE)
    h = connecter(client, "logi")
    assert poser(client, h, mot_de_passe="faux").json()["detail"]["code"] == "MOT_DE_PASSE_INCORRECT"
    for faible in ("0000", "1234", "12345", "12a4", ""):
        assert poser(client, h, pin=faible).status_code == 422
    assert client.post("/api/auth/pin", json={"pin": "2580", "mot_de_passe": MOT_DE_PASSE}).status_code == 401


def test_le_pin_ne_vaut_que_sur_son_appareil(client):
    creer("logi", Role.LOGISTIQUE)
    poser(client, connecter(client, "logi"))
    r = entrer(client, "un-secret-invente-qui-nexiste-pas", "2580")
    assert (r.status_code, r.json()["detail"]["code"]) == (401, "PIN_INDISPONIBLE")


def test_cinq_codes_faux_suppriment_le_pin(client):
    creer("logi", Role.LOGISTIQUE)
    appareil = poser(client, connecter(client, "logi")).json()["appareil"]
    for restants in (4, 3, 2, 1):
        r = entrer(client, appareil, "1111")
        assert r.json()["detail"]["code"] == "PIN_INCORRECT" and str(restants) in r.json()["detail"]["message"]
    assert entrer(client, appareil, "1111").json()["detail"]["code"] == "PIN_BLOQUE"
    # Même le bon code ne passe plus, mais le mot de passe marche toujours.
    assert entrer(client, appareil, "2580").json()["detail"]["code"] == "PIN_INDISPONIBLE"
    connecter(client, "logi")


def test_un_bon_code_remet_le_compteur_a_zero(client):
    creer("logi", Role.LOGISTIQUE)
    appareil = poser(client, connecter(client, "logi")).json()["appareil"]
    for _ in range(4):
        entrer(client, appareil, "1111")
    assert entrer(client, appareil, "2580").status_code == 200
    assert "4" in entrer(client, appareil, "1111").json()["detail"]["message"]


def test_changer_le_pin_remplace_celui_de_l_appareil(client):
    creer("logi", Role.LOGISTIQUE)
    h = connecter(client, "logi")
    ancien = poser(client, h).json()["appareil"]
    nouveau = poser(client, h, pin="7410", appareil=ancien).json()["appareil"]
    assert entrer(client, ancien, "2580").json()["detail"]["code"] == "PIN_INDISPONIBLE"
    assert entrer(client, nouveau, "7410").status_code == 200


def test_oublier_et_evenements_du_compte_effacent_le_pin(client):
    creer("chef", Role.ADMIN)
    cible = creer("logi", Role.LOGISTIQUE)
    admin = connecter(client, "chef")

    appareil = poser(client, connecter(client, "logi")).json()["appareil"]
    assert client.post("/api/auth/pin/oublier", json={"appareil": appareil}).status_code == 204
    assert entrer(client, appareil, "2580").json()["detail"]["code"] == "PIN_INDISPONIBLE"

    # Changement de mot de passe : les PIN de tous les appareils tombent.
    h = connecter(client, "logi")
    appareil = poser(client, h).json()["appareil"]
    r = client.post("/api/auth/changer-mot-de-passe", headers=h, json={"ancien": MOT_DE_PASSE, "nouveau": "Autre-MotDePasse-9"})
    assert r.status_code == 200, r.text
    assert entrer(client, appareil, "2580").json()["detail"]["code"] == "PIN_INDISPONIBLE"

    # Réinitialisation par l'administrateur, puis désactivation.
    h = connecter(client, "logi", "Autre-MotDePasse-9")
    appareil = poser(client, h, mot_de_passe="Autre-MotDePasse-9").json()["appareil"]
    assert client.post(f"/api/utilisateurs/{cible}/reinitialiser-mot-de-passe", headers=admin).status_code == 200
    assert entrer(client, appareil, "2580").json()["detail"]["code"] == "PIN_INDISPONIBLE"


def test_compte_desactive_ou_mot_de_passe_temporaire(client):
    creer("chef", Role.ADMIN)
    cible = creer("logi", Role.LOGISTIQUE)
    appareil = poser(client, connecter(client, "logi")).json()["appareil"]
    assert client.patch(f"/api/utilisateurs/{cible}", headers=connecter(client, "chef"), json={"actif": False}).status_code == 200
    assert entrer(client, appareil, "2580").json()["detail"]["code"] == "PIN_INDISPONIBLE"

    creer("nouveau", Role.SUIVI_ENTREPOT, doit_changer=True)
    r = poser(client, connecter(client, "nouveau"))
    assert r.json()["detail"]["code"] in ("MOT_DE_PASSE_TEMPORAIRE", "MOT_DE_PASSE_A_CHANGER")
