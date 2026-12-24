import io

import pytest
from openpyxl import Workbook
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Decodeur, Role
from tests.conftest import connecter, creer


@pytest.fixture
def logistique(client):
    creer("logi", Role.LOGISTIQUE)
    return connecter(client, "logi")


def entrepot(client, entetes, nom="Entrepôt Boké"):
    r = client.post("/api/entrepots", headers=entetes, json={"nom": nom, "localite": "boké"})
    assert r.status_code == 201, r.text
    return r.json()


def entrer(client, entetes, entrepot_id, quantite, commentaire=None):
    r = client.post(
        f"/api/entrepots/{entrepot_id}/entrees", headers=entetes, json={"quantite": quantite, "commentaire": commentaire}
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_acces_reserve_a_la_logistique_et_a_l_admin(client, admin):
    creer("scan", Role.SUIVI_ENTREPOT)
    scan = connecter(client, "scan")
    # Les entrepôts sont lus par tous ; seule la logistique les crée et les modifie.
    assert client.get("/api/entrepots", headers=scan).status_code == 200
    assert client.post("/api/entrepots", headers=scan, json={"nom": "Dépôt"}).status_code == 403
    for chemin in ("/api/entrepots", "/api/points-de-vente", "/api/decodeurs"):
        assert client.get(chemin, headers=scan).status_code == (200 if chemin == "/api/entrepots" else 403)
        assert client.get(chemin, headers=admin).status_code == 200
        assert client.get(chemin).status_code == 401


# --- Entrepôts ---------------------------------------------------------------


def test_entrepot_creation_et_nom_unique(client, logistique):
    e = entrepot(client, logistique)
    assert (e["nom"], e["localite"], e["en_stock"]) == ("Entrepôt Boké", "BOKÉ", 0)
    r = client.post("/api/entrepots", headers=logistique, json={"nom": "entrepôt boké"})
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "NOM_DEJA_UTILISE"


def test_entrepot_non_vide_ne_peut_pas_etre_desactive(client, logistique):
    e = entrepot(client, logistique)
    entrer(client, logistique, e["id"], 1)
    r = client.patch(f"/api/entrepots/{e['id']}", headers=logistique, json={"actif": False})
    assert r.json()["detail"]["code"] == "ENTREPOT_NON_VIDE"

    vide = entrepot(client, logistique, "Entrepôt Kamsar")
    assert client.patch(f"/api/entrepots/{vide['id']}", headers=logistique, json={"actif": False}).status_code == 200
    r = client.post(f"/api/entrepots/{vide['id']}/entrees", headers=logistique, json={"quantite": 5})
    assert r.json()["detail"]["code"] == "ENTREPOT_INACTIF"


# --- Stock de l'entrepôt, tenu en quantité ------------------------------------


def test_entree_en_quantite(client, logistique):
    e = entrepot(client, logistique)
    assert (e["en_stock"], e["reserves"]) == (0, 0)
    assert entrer(client, logistique, e["id"], 120, "BL 4512")["en_stock"] == 120
    assert entrer(client, logistique, e["id"], 30)["en_stock"] == 150
    # Aucun décodeur n'est créé : seul le nombre est connu.
    with SessionLocal() as db:
        assert db.scalars(select(Decodeur)).all() == []
    assert [x["en_stock"] for x in client.get("/api/entrepots", headers=logistique).json()] == [150]

    historique = client.get(f"/api/entrepots/{e['id']}/mouvements", headers=logistique).json()
    assert [(m["type"], m["quantite"], m["commentaire"], m["acteur"]) for m in historique] == [
        ("ENTREE", 30, None, "Logi"),
        ("ENTREE", 120, "BL 4512", "Logi"),
    ]


def test_quantite_controlee(client, logistique):
    e = entrepot(client, logistique)
    for quantite in (0, -5, 100_001, "dix", 2.5):
        r = client.post(f"/api/entrepots/{e['id']}/entrees", headers=logistique, json={"quantite": quantite})
        assert r.status_code == 422, quantite
    assert client.post("/api/entrepots/9999/entrees", headers=logistique, json={"quantite": 1}).status_code == 404
    assert client.get("/api/entrepots/9999/mouvements", headers=logistique).status_code == 404


def test_retrait_avec_motif(client, logistique):
    e = entrepot(client, logistique)
    entrer(client, logistique, e["id"], 10)
    url = f"/api/entrepots/{e['id']}/retraits"
    assert client.post(url, headers=logistique, json={"quantite": 2, "motif": " "}).status_code == 422
    assert client.post(url, headers=logistique, json={"quantite": 2}).status_code == 422
    r = client.post(url, headers=logistique, json={"quantite": 11, "motif": "Erreur de saisie"})
    assert r.json()["detail"]["code"] == "STOCK_INSUFFISANT"
    r = client.post(url, headers=logistique, json={"quantite": 4, "motif": "Erreur de saisie"})
    assert r.status_code == 200 and r.json()["en_stock"] == 6
    dernier = client.get(f"/api/entrepots/{e['id']}/mouvements", headers=logistique).json()[0]
    assert (dernier["type"], dernier["quantite"], dernier["commentaire"]) == ("RETRAIT", -4, "Erreur de saisie")


def test_deux_entrepots_independants(client, logistique):
    a = entrepot(client, logistique, "Entrepôt A")
    b = entrepot(client, logistique, "Entrepôt B")
    entrer(client, logistique, a["id"], 7)
    entrer(client, logistique, b["id"], 3)
    stocks = {x["nom"]: x["en_stock"] for x in client.get("/api/entrepots", headers=logistique).json()}
    assert stocks == {"Entrepôt A": 7, "Entrepôt B": 3}


# --- Points de vente ---------------------------------------------------------


def test_pdv_creation_modification_et_numero_unique(client, logistique):
    r = client.post(
        "/api/points-de-vente", headers=logistique, json={"numero": " 44974 ", "nom": "224 distribution", "localite": "boke"}
    )
    assert r.status_code == 201
    pdv = r.json()
    assert (pdv["numero"], pdv["localite"], pdv["stock"]) == ("44974", "BOKE", 0)

    r = client.post("/api/points-de-vente", headers=logistique, json={"numero": "44974", "nom": "Autre"})
    assert r.status_code == 409 and "224 distribution" in r.json()["detail"]["message"]
    assert client.post("/api/points-de-vente", headers=logistique, json={"numero": "4A", "nom": "Autre"}).status_code == 422

    # Sans numéro : accepté (cas YANS), plusieurs fois.
    for nom in ("YANS", "SANS NUMERO"):
        assert client.post("/api/points-de-vente", headers=logistique, json={"nom": nom}).status_code == 201

    r = client.patch(f"/api/points-de-vente/{pdv['id']}", headers=logistique, json={"nom": "224 Distribution", "actif": False})
    assert (r.json()["nom"], r.json()["actif"]) == ("224 Distribution", False)


def _xlsx(lignes):
    classeur = Workbook()
    feuille = classeur.active
    for ligne in lignes:
        feuille.append(ligne)
    tampon = io.BytesIO()
    classeur.save(tampon)
    return tampon.getvalue()


LISTE = [
    ["N0", "NO", "DA", "LOCALITE", "G", "PAR"],
    [1, 44974, "224 distibution", "BOKE", 15, 15],
    [2, 72007, "ABDOUL DIST", "KAMSAR ", 0, 0],
    [3, 83557, "DIALLOI SERVICE", "AUTRE", 1, 1],
    [4, 83557, "DIKISSIN DITRIBUTION", "BOFFA", 2, 2],
    [5, None, "YANS", "KOBA", 0, 0],
    [None, None, None, None, 18, 18],
]


def importer(client, entetes, contenu, nom="liste.xlsx", simulation=True):
    r = client.post(
        "/api/points-de-vente/import",
        headers=entetes,
        files={"fichier": (nom, contenu)},
        data={"simulation": str(simulation).lower()},
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_import_pdv_apercu_puis_enregistrement(client, logistique):
    contenu = _xlsx(LISTE)
    apercu = importer(client, logistique, contenu)
    assert apercu["simulation"] is True
    assert apercu["lignes_lues"] == 5
    assert [p["numero"] for p in apercu["nouveaux"]] == ["44974", "72007"]
    assert apercu["nouveaux"][1]["localite"] == "KAMSAR"
    # Le numéro en double écarte les deux lignes ; la ligne sans numéro est signalée ; le total est ignoré.
    assert [(a["ligne"], a["numero"]) for a in apercu["anomalies"]] == [(4, "83557"), (5, "83557"), (6, None)]
    assert client.get("/api/points-de-vente", headers=logistique).json() == []

    bilan = importer(client, logistique, contenu, simulation=False)
    assert len(bilan["nouveaux"]) == 2
    assert {p["numero"] for p in client.get("/api/points-de-vente", headers=logistique).json()} == {"44974", "72007"}


def test_reimport_met_a_jour_sans_doublon(client, logistique):
    importer(client, logistique, _xlsx(LISTE), simulation=False)
    corrige = [LISTE[0], [1, 44974, "224 DISTRIBUTION", "BOKE"], [2, 72007, "ABDOUL DIST", "KAMSAR"], [3, 81428, "ALPHA BEL AIR", "BOFFA"]]
    bilan = importer(client, logistique, _xlsx(corrige), simulation=False)
    assert [p["numero"] for p in bilan["nouveaux"]] == ["81428"]
    assert [(m["numero"], m["avant"]["nom"], m["apres"]["nom"]) for m in bilan["modifies"]] == [
        ("44974", "224 distibution", "224 DISTRIBUTION")
    ]
    assert bilan["inchanges"] == 1
    assert len(client.get("/api/points-de-vente", headers=logistique).json()) == 3


def test_import_pdv_csv_et_fichiers_refuses(client, logistique):
    csv = "NO;DA;LOCALITE\n44974;224 distribution;BOKE\n72007;ABDOUL DIST;KAMSAR\n".encode("utf-8-sig")
    assert len(importer(client, logistique, csv, nom="liste.csv")["nouveaux"]) == 2

    def refus(contenu, nom):
        r = client.post("/api/points-de-vente/import", headers=logistique, files={"fichier": (nom, contenu)})
        return r.status_code, r.json()["detail"]["code"]

    assert refus(b"A;B\n1;2\n", "liste.csv") == (400, "COLONNES_INTROUVABLES")
    assert refus(b"%PDF", "liste.pdf") == (415, "FORMAT_NON_PRIS_EN_CHARGE")
    assert refus(b"pas un excel", "liste.xlsx") == (400, "FICHIER_ILLISIBLE")
