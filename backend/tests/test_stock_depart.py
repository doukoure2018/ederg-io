import io
from datetime import date
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from app.database import SessionLocal
from app.models import PointDeVente, Role
from tests.conftest import connecter, creer
from tests.test_rapports import rapport, recrue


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


def importer(client, h, contenu, simulation, situation="2026-12-20"):
    return client.post(
        "/api/points-de-vente/stock-depart",
        headers=h,
        files={"fichier": ("stock.xlsx", contenu, "application/octet-stream")},
        data={"date_situation": situation, "simulation": str(simulation).lower()},
    )


def envoyer_rapport(client, h, jour, *recrues):
    lignes = [l for r in recrues for l in recrue(*r, jour=jour)]
    r = client.post(
        "/api/rapports/import",
        headers=h,
        files={"fichier": (f"rapport_{jour[:2]}.csv", rapport(lignes, jour=jour), "text/csv")},
        data={"simulation": "false"},
    )
    assert r.status_code == 200, r.text
    return r.json()


def stocks(client, h):
    return {p["numero"]: p for p in client.get("/api/points-de-vente", headers=h).json()}


@pytest.fixture
def h(client):
    creer("logi", Role.LOGISTIQUE)
    return connecter(client, "logi")


FICHIER = classeur(
    [
        (1, 111, "ALPHA DIST", "KAMSAR", 2, 9, 9),
        (2, 222, "BETA DIST", "BOKE", 0, 0, 0),
        (3, 333, "GAMMA DIST", "BOFFA", 7, 1, 1),
        (4, 444, "INCONNU DIST", "BOKE", 3, 3, 3),
        (5, 555, "DOUBLE UN", "BOKE", 1, 1, 1),
        (6, 555, "DOUBLE DEUX", "BOKE", 2, 2, 2),
        (7, None, "YANS", "KOBA", 0, 0, None),
    ]
)


def test_apercu_puis_import_colonne_g(client, h):
    pdv("111", "ALPHA DIST"), pdv("222", "BETA DIST"), pdv("333", "GAMMA DIST"), pdv("555", "DOUBLE")

    apercu = importer(client, h, FICHIER, True).json()
    assert apercu["simulation"] and apercu["colonne"] == "G" and apercu["date_situation"] == "2026-12-20"
    assert (apercu["lignes_lues"], apercu["retenus"], apercu["total"]) == (7, 3, 9)
    assert [(m["numero"], m["avant"], m["apres"]) for m in apercu["modifies"]] == [("111", 0, 2), ("333", 0, 7)]
    motifs = {(a["ligne"], a["numero"]): a["motif"] for a in apercu["anomalies"]}
    assert "absent du système" in motifs[(5, "444")]
    assert "en double" in motifs[(6, "555")] and "en double" in motifs[(7, "555")]
    assert "Numéro manquant" in motifs[(8, None)]
    assert stocks(client, h)["111"]["stock"] == 0  # la simulation n'écrit rien

    assert importer(client, h, FICHIER, False).status_code == 200
    apres = stocks(client, h)
    assert (apres["111"]["stock"], apres["111"]["sans_numero"], apres["111"]["stock_depart_le"]) == (2, 2, "2026-12-20")
    assert (apres["333"]["stock"], apres["222"]["stock"], apres["222"]["stock_depart_le"]) == (7, 0, "2026-12-20")
    assert apres["555"]["stock_depart_le"] is None  # ligne écartée : point de vente non touché

    tableau = client.get("/api/tableau-de-bord", headers=h).json()
    assert tableau["stock"]["chez_pdv"] == 9
    # ALPHA (2) est sous le seuil de 3 ; BETA n'a jamais rien détenu et n'est pas signalé.
    assert [a["numero"] for a in tableau["pdvs_stock_bas"]] == ["111"]


def test_les_ventes_de_cartes_inconnues_consomment_le_stock_de_depart(client, h):
    pdv("111", "ALPHA DIST"), pdv("222", "BETA DIST"), pdv("333", "GAMMA DIST")
    importer(client, h, FICHIER, False)

    # Avant la date de la situation : ce décodeur n'était déjà plus dans le stock compté. Le stock de
    # départ n'est pas touché et ce n'est pas un écart.
    avant = envoyer_rapport(client, h, "19/12/2026", ("111", "ALPHA DIST", "9001", "24410000000001"))
    assert (avant["ecarts"], avant["avant_stock_depart"], avant["sur_stock_depart"], avant["rapproches"]) == ({}, 1, 0, 1)
    assert stocks(client, h)["111"]["stock"] == 2
    detail = client.get(f"/api/rapports/{avant['import_id']}", headers=h).json()
    assert (detail["nb_ecarts"], detail["nb_avant_stock_depart"]) == (0, 1)
    assert client.get(f"/api/rapports/{avant['import_id']}/recrutements", headers=h).json()[0]["avant_stock_depart"] is True

    # ALPHA a 2 décodeurs de départ et en vend 3 : deux sont imputés au stock, le troisième est un écart.
    bilan = envoyer_rapport(
        client,
        h,
        "21/12/2026",
        ("111", "ALPHA DIST", "9002", "24410000000002"),
        ("111", "ALPHA DIST", "9003", "24410000000003"),
        ("111", "ALPHA DIST", "9004", "24410000000004"),
        ("333", "GAMMA DIST", "9005", "24410000000005"),
        ("222", "BETA DIST", "9006", "24410000000006"),
    )
    assert bilan["ecarts"] == {"CARTE_INCONNUE": 2}  # le 3e d'ALPHA et celui de BETA, qui n'avait rien
    apres = stocks(client, h)
    assert (apres["111"]["stock"], apres["111"]["vendus"]) == (0, 2)
    assert (apres["333"]["stock"], apres["333"]["vendus"]) == (6, 1)
    recrutements = client.get(f"/api/rapports/{bilan['import_id']}/recrutements", headers=h).json()
    assert sorted((r["numabo"], r["sur_stock_depart"], r["ecart"]) for r in recrutements) == [
        ("9002", True, None),
        ("9003", True, None),
        ("9004", False, "CARTE_INCONNUE"),
        ("9005", True, None),
        ("9006", False, "CARTE_INCONNUE"),
    ]

    # Annuler le rapport rend les décodeurs au stock de départ.
    assert client.post(f"/api/rapports/{bilan['import_id']}/annuler", headers=h).status_code in (200, 204)
    apres = stocks(client, h)
    assert (apres["111"]["stock"], apres["333"]["stock"], apres["111"]["vendus"]) == (2, 7, 0)


def test_nouvelle_situation_et_correction_a_la_main(client, h):
    alpha = pdv("111", "ALPHA DIST")
    pdv("222", "BETA DIST"), pdv("333", "GAMMA DIST")
    importer(client, h, FICHIER, False)
    envoyer_rapport(client, h, "21/12/2026", ("333", "GAMMA DIST", "9005", "24410000000005"))
    assert stocks(client, h)["333"]["stock"] == 6

    # Une situation relevée plus tard repart de ses propres chiffres : les ventes d'avant ne comptent plus.
    nouvelle = classeur([(1, 333, "GAMMA DIST", "BOFFA", 10, 0, 0)])
    apercu = importer(client, h, nouvelle, True, situation="2026-12-22").json()
    assert [(m["avant"], m["apres"]) for m in apercu["modifies"]] == [(7, 10)]
    importer(client, h, nouvelle, False, situation="2026-12-22")
    apres = stocks(client, h)
    assert (apres["333"]["stock"], apres["333"]["stock_depart_le"]) == (10, "2026-12-22")
    assert apres["111"]["stock_depart_le"] == "2026-12-20"  # absent du nouveau fichier : inchangé

    r = client.patch(f"/api/points-de-vente/{alpha}", headers=h, json={"stock_depart": 5})
    assert r.status_code == 200 and (r.json()["stock"], r.json()["stock_depart"]) == (5, 5)
    assert client.patch(f"/api/points-de-vente/{alpha}", headers=h, json={"stock_depart": -1}).status_code == 422
    # Un point de vente qui détient du stock de départ ne peut pas être désactivé.
    assert client.patch(f"/api/points-de-vente/{alpha}", headers=h, json={"actif": False}).json()["detail"]["code"] == "PDV_NON_VIDE"

    feuille = load_workbook(io.BytesIO(client.get("/api/exports/stock-pdv", headers=h).content)).active
    lignes = {l[0]: l for l in feuille.iter_rows(min_row=2, values_only=True)}
    # Stock, dont satellite, dont TNT, dont nus, dont sans numéro, vendus, stock de départ.
    assert lignes["111"][4:11] == (5, 5, 0, 0, 5, 0, 5) and lignes["333"][4:11] == (10, 10, 0, 0, 10, 0, 10)


def test_refus(client, h):
    pdv("111", "ALPHA DIST")
    demain = date.fromordinal(date.today().toordinal() + 1).isoformat()
    assert importer(client, h, FICHIER, True, situation=demain).json()["detail"]["code"] == "DATE_INVALIDE"
    sans_g = classeur([(1, 111, "ALPHA DIST", "KAMSAR")], entete=("NO", "NO", "DA", "LOCALITE"))
    assert importer(client, h, sans_g, True).json()["detail"]["code"] == "COLONNES_INTROUVABLES"
    illisible = classeur([(1, 111, "ALPHA DIST", "KAMSAR", "douze", 0, 0)])
    bilan = importer(client, h, illisible, True).json()
    assert bilan["retenus"] == 0 and "illisible" in bilan["anomalies"][0]["motif"]
    assert importer(client, h, illisible, False).json()["detail"]["code"] == "AUCUNE_LIGNE"

    creer("magasin", Role.SUIVI_ENTREPOT)
    assert importer(client, connecter(client, "magasin"), FICHIER, False).status_code == 403


def test_vrai_fichier_acte_2(client, h):
    """Le fichier fourni par EDERG : 163 lignes, colonne G = 901 décodeurs au total."""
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
    assert (bilan["retenus"], bilan["total"], len(bilan["anomalies"])) == (158, 901, 5)
