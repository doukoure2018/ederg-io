import io
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from app.database import SessionLocal
from app.models import PointDeVente, Role
from tests.conftest import connecter, creer
from tests.test_rapports import recrue, rapport


def classeur(lignes, entete=("NO", "NO", "DA", " ", "G", "PAR", "SUP")) -> bytes:
    """Même forme que le fichier « ACTE 2 » : un rang, le numéro, le nom, la localité, puis trois chiffres."""
    wb = Workbook()
    ws = wb.active
    ws.append(list(entete))
    for l in lignes:
        ws.append(list(l))
    ws.append([None, None, None, None, "=SUM(E2:E99)", None, None])
    tampon = io.BytesIO()
    wb.save(tampon)
    return tampon.getvalue()


def pdv(numero, nom):
    with SessionLocal() as db:
        p = PointDeVente(numero=numero, nom=nom, localite="KAMSAR")
        db.add(p)
        db.commit()
        return p.id


def importer(client, h, contenu, simulation, nom="ACTE 2", debut="2026-12-01", fin="2026-12-31"):
    return client.post(
        "/api/objectifs/import",
        headers=h,
        files={"fichier": ("objectifs.xlsx", contenu, "application/octet-stream")},
        data={"nom": nom, "date_debut": debut, "date_fin": fin, "simulation": str(simulation).lower()},
    )


@pytest.fixture
def h(client):
    creer("logi", Role.LOGISTIQUE)
    return connecter(client, "logi")


FICHIER = classeur(
    [
        (1, 111, "ALPHA DIST", "KAMSAR", 15, 14, 14),
        (2, 222, "BETA DIST", "BOKE", 0, 0, 0),
        (3, 333, "GAMMA DIST", "BOFFA", 7, 9, 9),
        (4, 444, "INCONNU DIST", "BOKE", 3, 3, 3),
        (5, 555, "DOUBLE UN", "BOKE", 1, 1, 1),
        (6, 555, "DOUBLE DEUX", "BOKE", 2, 2, 2),
        (7, None, "YANS", "KOBA", 0, 0, None),
    ]
)


def test_apercu_puis_import_colonne_g(client, h):
    pdv("111", "ALPHA DIST"), pdv("222", "BETA DIST"), pdv("333", "GAMMA DIST"), pdv("555", "DOUBLE")

    apercu = importer(client, h, FICHIER, True).json()
    assert apercu["simulation"] and apercu["campagne_id"] is None and not apercu["remplace"]
    assert apercu["colonne"] == "G"
    assert (apercu["lignes_lues"], apercu["retenus"], apercu["objectif_total"]) == (7, 3, 22)
    motifs = {(a["ligne"], a["numero"]): a["motif"] for a in apercu["anomalies"]}
    assert "absent du système" in motifs[(5, "444")]
    assert "en double" in motifs[(6, "555")] and "en double" in motifs[(7, "555")]
    assert "Numéro manquant" in motifs[(8, None)]
    assert client.get("/api/objectifs", headers=h).json() == []  # la simulation n'écrit rien

    bilan = importer(client, h, FICHIER, False).json()
    campagne = client.get(f"/api/objectifs/{bilan['campagne_id']}", headers=h).json()
    assert (campagne["nom"], campagne["date_debut"], campagne["date_fin"]) == ("ACTE 2", "2026-12-01", "2026-12-31")
    assert (campagne["nb_pdv"], campagne["objectif"], campagne["realise"]) == (2, 22, 0)
    assert [(l["numero"], l["objectif"]) for l in campagne["lignes"]] == [("111", 15), ("333", 7), ("222", 0)]
    assert campagne["rapports_jusquau"] is None


def test_realise_compte_les_recrutements_de_la_periode(client, h):
    pdv("111", "ALPHA DIST"), pdv("222", "BETA DIST"), pdv("333", "GAMMA DIST")
    campagne_id = importer(client, h, FICHIER, False, debut="2026-12-20", fin="2026-12-31").json()["campagne_id"]

    def envoyer(jour, *recrues):
        lignes = [l for r in recrues for l in recrue(*r, jour=jour)]
        r = client.post(
            "/api/rapports/import",
            headers=h,
            files={"fichier": (f"rapport_{jour[:2]}.csv", rapport(lignes, jour=jour), "text/csv")},
            data={"simulation": "false"},
        )
        assert r.status_code == 200, r.text
        return r.json()["import_id"]

    # Avant la période : ne compte pas. Aucun de ces décodeurs n'est dans le stock : ils comptent quand même.
    envoyer("19/12/2026", ("111", "ALPHA DIST", "9001", "24410000000001"))
    envoyer("20/12/2026", ("111", "ALPHA DIST", "9002", "24410000000002"), ("222", "BETA DIST", "9003", "24410000000003"))
    dernier = envoyer(
        "21/12/2026",
        ("111", "ALPHA DIST", "9004", "24410000000004"),
        ("111", "ALPHA DIST", "9005", "24410000000005"),
        ("999", "HORS LISTE", "9006", "24410000000006"),
    )

    campagne = client.get(f"/api/objectifs/{campagne_id}", headers=h).json()
    assert {l["numero"]: l["realise"] for l in campagne["lignes"]} == {"111": 3, "333": 0, "222": 1}
    assert (campagne["realise"], campagne["rapports_jusquau"]) == (4, "2026-12-21")
    assert client.get("/api/objectifs", headers=h).json()[0]["realise"] == 4

    # Un rapport annulé ne compte plus.
    assert client.post(f"/api/rapports/{dernier}/annuler", headers=h).status_code in (200, 204)
    campagne = client.get(f"/api/objectifs/{campagne_id}", headers=h).json()
    assert (campagne["realise"], campagne["rapports_jusquau"]) == (2, "2026-12-20")

    feuille = load_workbook(io.BytesIO(client.get(f"/api/exports/objectifs/{campagne_id}", headers=h).content)).active
    lignes = list(feuille.iter_rows(values_only=True))
    assert lignes[0] == ("N° point de vente", "Point de vente", "Localité", "Objectif", "Réalisé", "Reste à faire", "Atteint (%)")
    assert lignes[1] == ("111", "ALPHA DIST", "KAMSAR", 15, 1, 14, 7)
    assert lignes[3] == ("222", "BETA DIST", "KAMSAR", 0, 1, 0, None)


def test_reimport_du_meme_nom_remplace(client, h):
    pdv("111", "ALPHA DIST"), pdv("222", "BETA DIST"), pdv("333", "GAMMA DIST")
    premier = importer(client, h, FICHIER, False).json()["campagne_id"]
    nouveau = classeur([(1, 111, "ALPHA DIST", "KAMSAR", 20, 0, 0), (2, 222, "BETA DIST", "BOKE", 0, 0, 0)])

    apercu = importer(client, h, nouveau, True, nom="acte  2", fin="2027-01-15").json()
    assert apercu["remplace"] and apercu["campagne_id"] == premier
    assert apercu["modifies"] == [{"numero": "111", "nom": "ALPHA DIST", "avant": 15, "apres": 20}]
    assert [p["numero"] for p in apercu["retires"]] == ["333"]

    assert importer(client, h, nouveau, False, nom="acte  2", fin="2027-01-15").json()["campagne_id"] == premier
    campagnes = client.get("/api/objectifs", headers=h).json()
    assert len(campagnes) == 1
    assert (campagnes[0]["objectif"], campagnes[0]["date_fin"], campagnes[0]["nb_pdv"]) == (20, "2027-01-15", 1)

    assert client.delete(f"/api/objectifs/{premier}", headers=h).status_code == 204
    assert client.get("/api/objectifs", headers=h).json() == []
    assert client.get(f"/api/objectifs/{premier}", headers=h).json()["detail"]["code"] == "CAMPAGNE_INTROUVABLE"


def test_refus(client, h):
    pdv("111", "ALPHA DIST")
    assert importer(client, h, FICHIER, True, debut="2026-12-31", fin="2026-12-01").json()["detail"]["code"] == "PERIODE_INVALIDE"
    assert importer(client, h, FICHIER, True, nom=" ").json()["detail"]["code"] == "NOM_INVALIDE"
    sans_g = classeur([(1, 111, "ALPHA DIST", "KAMSAR")], entete=("NO", "NO", "DA", "LOCALITE"))
    assert importer(client, h, sans_g, True).json()["detail"]["code"] == "COLONNES_INTROUVABLES"
    illisible = classeur([(1, 111, "ALPHA DIST", "KAMSAR", "douze", 0, 0)])
    bilan = importer(client, h, illisible, True).json()
    assert bilan["retenus"] == 0 and "illisible" in bilan["anomalies"][0]["motif"]
    assert importer(client, h, illisible, False).json()["detail"]["code"] == "AUCUN_OBJECTIF"

    creer("magasin", Role.SUIVI_ENTREPOT)
    magasinier = connecter(client, "magasin")
    assert client.get("/api/objectifs", headers=magasinier).status_code == 403
    assert importer(client, magasinier, FICHIER, False).status_code == 403


def test_vrai_fichier_acte_2(client, h):
    """Le fichier fourni par EDERG : 163 lignes, colonne G = 901 au total."""
    chemin = Path.home() / "IdeaProjects/distcanalnew/docs/EDERG/PDV EDERV ACTE 2.xlsx"
    if not chemin.exists():
        pytest.skip("fichier réel absent de cette machine")
    feuille = load_workbook(chemin, data_only=True).worksheets[0]
    with SessionLocal() as db:
        vus = set()
        for ligne in feuille.iter_rows(min_row=2, values_only=True):
            numero = str(ligne[1] or "").strip()
            if numero and ligne[2] and numero not in vus:
                vus.add(numero)
                db.add(PointDeVente(numero=numero, nom=str(ligne[2]).strip()))
        db.commit()
    bilan = importer(client, h, chemin.read_bytes(), True).json()
    assert bilan["colonne"] == "G" and bilan["lignes_lues"] == 163
    # Écartés : YANS sans numéro et les numéros 83557 et 81415, chacun porté par deux lignes. Tous à zéro.
    assert (bilan["retenus"], bilan["objectif_total"], len(bilan["anomalies"])) == (158, 901, 5)
