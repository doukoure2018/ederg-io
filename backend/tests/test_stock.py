import io

import pytest
from openpyxl import Workbook
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Decodeur, MouvementStock, Role
from tests.conftest import connecter, creer


@pytest.fixture
def logistique(client):
    creer("logi", Role.LOGISTIQUE)
    return connecter(client, "logi")


def entrepot(client, entetes, nom="Entrepôt Boké"):
    r = client.post("/api/entrepots", headers=entetes, json={"nom": nom, "localite": "boké"})
    assert r.status_code == 201, r.text
    return r.json()


def entrer(client, entetes, entrepot_id, numeros, simulation=False):
    lignes = [n if isinstance(n, dict) else {"numero": n} for n in numeros]
    r = client.post(
        f"/api/entrepots/{entrepot_id}/entrees", headers=entetes, json={"lignes": lignes, "simulation": simulation}
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_acces_reserve_a_la_logistique_et_a_l_admin(client, admin):
    creer("scan", Role.SUIVI_ENTREPOT)
    scan = connecter(client, "scan")
    for chemin in ("/api/entrepots", "/api/points-de-vente", "/api/decodeurs"):
        assert client.get(chemin, headers=scan).status_code == 403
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
    entrer(client, logistique, e["id"], ["24410099694449"])
    r = client.patch(f"/api/entrepots/{e['id']}", headers=logistique, json={"actif": False})
    assert r.json()["detail"]["code"] == "ENTREPOT_NON_VIDE"

    vide = entrepot(client, logistique, "Entrepôt Kamsar")
    assert client.patch(f"/api/entrepots/{vide['id']}", headers=logistique, json={"actif": False}).status_code == 200
    r = client.post(f"/api/entrepots/{vide['id']}/entrees", headers=logistique, json={"lignes": [{"numero": "24410099694450"}]})
    assert r.json()["detail"]["code"] == "ENTREPOT_INACTIF"


# --- Entrée en stock ---------------------------------------------------------


def test_simulation_n_ecrit_rien(client, logistique):
    e = entrepot(client, logistique)
    bilan = entrer(client, logistique, e["id"], ["24410099694449", "24520093038891"], simulation=True)
    assert (bilan["simulation"], bilan["acceptes"], bilan["rejets"]) == (True, 2, [])
    assert client.get("/api/decodeurs", headers=logistique).json()["total"] == 0


def test_entree_enregistre_les_valides_et_explique_les_rejets(client, logistique):
    e = entrepot(client, logistique)
    entrer(client, logistique, e["id"], ["24410099694449"])

    bilan = entrer(
        client,
        logistique,
        e["id"],
        [
            " 2452 0093 038891 ",   # espaces tolérés
            "24520093038891",        # doublon de la ligne 1
            "2,44101E+13",           # tronqué par Excel
            "24410099694449",        # déjà en stock
            "12-34",                 # invalide
            "24530050797895.0",      # nombre Excel avec décimale nulle
        ],
    )
    assert bilan["acceptes"] == 2
    motifs = {r["ligne"]: r["motif"] for r in bilan["rejets"]}
    assert set(motifs) == {2, 3, 4, 5}
    assert "double" in motifs[2]
    assert "notation scientifique" in motifs[3]
    assert "Entrepôt Boké" in motifs[4]
    assert "invalide" in motifs[5]

    page = client.get("/api/decodeurs", headers=logistique, params={"entrepot_id": e["id"]}).json()
    assert page["total"] == 3
    assert {d["numero"] for d in page["elements"]} == {"24410099694449", "24520093038891", "24530050797895"}
    assert {d["etat"] for d in page["elements"]} == {"EN_ENTREPOT"}
    assert client.get(f"/api/entrepots/{e['id']}", headers=logistique).json()["en_stock"] == 3

    with SessionLocal() as db:
        assert len(db.scalars(select(MouvementStock).where(MouvementStock.type == "ENTREE")).all()) == 3


def test_numero_de_carte_facultatif_et_unique(client, logistique):
    e = entrepot(client, logistique)
    bilan = entrer(client, logistique, e["id"], [{"numero": "SN0000001", "numero_carte": "24410099694449"}])
    assert bilan["acceptes"] == 1
    # Le même numéro de carte ne peut pas servir à un autre décodeur, ni revenir comme numéro principal.
    bilan = entrer(
        client,
        logistique,
        e["id"],
        [{"numero": "SN0000002", "numero_carte": "24410099694449"}, "24410099694449"],
    )
    assert bilan["acceptes"] == 0 and len(bilan["rejets"]) == 2
    # La recherche trouve le décodeur par l'un ou l'autre numéro.
    for motif in ("sn0000001", "9969 4449"):
        page = client.get("/api/decodeurs", headers=logistique, params={"recherche": motif}).json()
        assert [d["numero"] for d in page["elements"]] == ["SN0000001"]


def test_un_decodeur_ne_peut_pas_etre_dans_deux_entrepots(client, logistique):
    a = entrepot(client, logistique)
    b = entrepot(client, logistique, "Entrepôt Kamsar")
    entrer(client, logistique, a["id"], ["24410099694449"])
    bilan = entrer(client, logistique, b["id"], ["24410099694449"])
    assert bilan["acceptes"] == 0
    assert "Entrepôt Boké" in bilan["rejets"][0]["motif"]


def test_pagination(client, logistique):
    e = entrepot(client, logistique)
    entrer(client, logistique, e["id"], [f"2441009969{i:04d}" for i in range(7)])
    page1 = client.get("/api/decodeurs", headers=logistique, params={"taille": 5}).json()
    page2 = client.get("/api/decodeurs", headers=logistique, params={"taille": 5, "page": 2}).json()
    assert (page1["total"], len(page1["elements"]), len(page2["elements"])) == (7, 5, 2)
    assert not {d["id"] for d in page1["elements"]} & {d["id"] for d in page2["elements"]}


def test_retrait_avec_motif_puis_ressaisie(client, logistique):
    e = entrepot(client, logistique)
    entrer(client, logistique, e["id"], ["24410099694449"])
    d = client.get("/api/decodeurs", headers=logistique).json()["elements"][0]

    assert client.post(f"/api/decodeurs/{d['id']}/retirer", headers=logistique, json={"motif": " "}).status_code == 422
    r = client.post(f"/api/decodeurs/{d['id']}/retirer", headers=logistique, json={"motif": "Saisi par erreur"})
    assert r.status_code == 200 and r.json()["etat"] == "RETIRE"
    assert client.get(f"/api/entrepots/{e['id']}", headers=logistique).json()["en_stock"] == 0
    # Un second retrait est refusé.
    r = client.post(f"/api/decodeurs/{d['id']}/retirer", headers=logistique, json={"motif": "Encore"})
    assert r.json()["detail"]["code"] == "RETRAIT_IMPOSSIBLE"

    # Ressaisi, il revient en stock sans créer de doublon, et garde son historique.
    assert entrer(client, logistique, e["id"], ["24410099694449"])["acceptes"] == 1
    with SessionLocal() as db:
        assert len(db.scalars(select(Decodeur)).all()) == 1
    historique = client.get(f"/api/decodeurs/{d['id']}/mouvements", headers=logistique).json()
    assert [m["type"] for m in historique] == ["ENTREE", "RETRAIT", "ENTREE"]
    assert historique[1]["commentaire"] == "Saisi par erreur"
    assert historique[0]["acteur"] == "Logi"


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
