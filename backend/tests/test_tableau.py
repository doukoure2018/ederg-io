import io
from datetime import date, timedelta

from openpyxl import load_workbook

from app.models import Role
from tests.conftest import connecter, creer
from tests.test_rapports import A, B, C, D, E, importer, ligne, logistique, rapport, recrue, stock  # noqa: F401

HIER = (date.today() - timedelta(days=1)).strftime("%d/%m/%Y")
HIER_ISO = (date.today() - timedelta(days=1)).isoformat()
AVANT_HIER = (date.today() - timedelta(days=3)).strftime("%d/%m/%Y")


def rapport_d_hier(jour=HIER):
    return rapport(
        [
            *recrue("100", "PDV CENT", "9001", A, jour=jour),
            *recrue("100", "PDV CENT", "9002", E, jour=jour),
            ligne("100", "PDV CENT", "7001", "REAAP", "EVDD", "EVASION", "24410000009999", "160000", jour=jour),
            ligne("100", "PDV CENT", "7001", "REAAP", "EVDD", "Tarif July      2026", "24410000009999", "3540", jour=jour),
            ligne("200", "PDV DEUX CENTS", "7002", "REAAV", "ACDD", "ACCESS", "24410000008888", jour=jour),
            ligne("999", "PDV FANTOME", "7003", "REAAP", "ACDD", "ACCESS", "24410000007777", jour=jour),
        ],
        jour=jour,
    )


def tableau(client, entetes, **params):
    r = client.get("/api/tableau-de-bord", headers=entetes, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_tableau_vide(client, logistique):
    t = tableau(client, logistique)
    assert {c: t["stock"][c] for c in ("en_entrepot", "reserves", "chez_pdv", "vendus")} == {"en_entrepot": 0, "reserves": 0, "chez_pdv": 0, "vendus": 0}
    assert t["a_faire"]["dernier_rapport"] is None and t["a_faire"]["jours_sans_rapport"] == 0
    assert t["pdvs_stock_bas"] == [] and t["activite"] == [] and t["meilleurs_pdvs"] == []
    assert t["seuils"] == {"seuil_pdv": 3, "seuil_entrepot": 20}


def test_tableau_apres_un_rapport(client, logistique, stock):
    importer(client, logistique, rapport_d_hier())
    t = tableau(client, logistique)

    assert {c: t["stock"][c] for c in ("en_entrepot", "reserves", "chez_pdv", "vendus")} == {"en_entrepot": 1, "reserves": 1, "chez_pdv": 2, "vendus": 1}
    assert t["a_faire"]["ecarts_a_traiter"] == 1
    assert t["a_faire"]["jours_sans_rapport"] == 0

    # Les deux points de vente servis sont sous le seuil de 3 ; le plus bas d'abord.
    assert [(p["nom"], p["stock"], p["ventes_periode"]) for p in t["pdvs_stock_bas"]] == [
        ("PDV CENT", 1, 1),
        ("PDV DEUX CENTS", 1, 0),
    ]
    jour = t["activite"][0]
    assert (jour["recrutements"], jour["reabonnements"], jour["ecarts"]) == (2, 3, 1)
    # Un réabonnement = un abonné, même s'il occupe deux lignes du rapport.
    assert [(p["numdist"], p["recrutements"], p["reabonnements"], p["pdv_id"] is not None) for p in t["meilleurs_pdvs"]] == [
        ("100", 2, 1, True),
        ("200", 0, 1, True),
        ("999", 0, 1, False),
    ]


def test_rapport_en_retard_et_periode(client, logistique, stock):
    importer(client, logistique, rapport_d_hier(AVANT_HIER))
    assert tableau(client, logistique)["a_faire"]["jours_sans_rapport"] == 2
    assert tableau(client, logistique, jours=1)["activite"] == []


def test_seuils_reglables(client, logistique, stock):
    importer(client, logistique, rapport_d_hier())
    r = client.put("/api/parametres/seuils", headers=logistique, json={"seuil_pdv": 0, "seuil_entrepot": 0})
    assert r.json() == {"seuil_pdv": 0, "seuil_entrepot": 0}
    t = tableau(client, logistique)
    assert t["pdvs_stock_bas"] == [] and t["seuils"]["seuil_pdv"] == 0
    assert client.put("/api/parametres/seuils", headers=logistique, json={"seuil_pdv": -1, "seuil_entrepot": 0}).status_code == 422


def test_commande_en_cours_signalee_et_entrepot_bas(client, logistique):
    e = client.post("/api/entrepots", headers=logistique, json={"nom": "Entrepôt A"}).json()
    pdv = client.post("/api/points-de-vente", headers=logistique, json={"numero": "100", "nom": "PDV CENT"}).json()
    client.post(f"/api/entrepots/{e['id']}/entrees", headers=logistique, json={"quantite": 2})
    for numero in (A, B):
        c = client.post("/api/commandes", headers=logistique, json={"pdv_id": pdv["id"], "entrepot_id": e["id"], "quantite": 1}).json()
        client.post(f"/api/commandes/{c['id']}/scans", headers=logistique, json={"numero": numero})
        client.post(f"/api/commandes/{c['id']}/envoyer", headers=logistique)
        if numero == A:
            client.post(f"/api/commandes/{c['id']}/valider", headers=logistique)

    t = tableau(client, logistique)
    assert {c: t["stock"][c] for c in ("en_entrepot", "reserves", "chez_pdv", "vendus")} == {"en_entrepot": 0, "reserves": 1, "chez_pdv": 1, "vendus": 0}
    assert (t["a_faire"]["commandes_a_preparer"], t["a_faire"]["commandes_a_valider"]) == (0, 1)
    assert [(p["nom"], p["stock"], p["commande_en_cours"]) for p in t["pdvs_stock_bas"]] == [("PDV CENT", 1, True)]
    assert [(a["id"], a["nom"], a["en_stock"], a["types_bas"]) for a in t["entrepots_stock_bas"]] == [(e["id"], "Entrepôt A", 0, ["SAT"])]


def feuille(reponse):
    assert reponse.status_code == 200, reponse.text
    assert "spreadsheetml" in reponse.headers["content-type"]
    assert ".xlsx" in reponse.headers["content-disposition"]
    return [list(l) for l in load_workbook(io.BytesIO(reponse.content)).active.iter_rows(values_only=True)]


def test_exports(client, logistique, stock):
    importer(client, logistique, rapport_d_hier())

    lignes = feuille(client.get("/api/exports/stock-pdv", headers=logistique))
    assert lignes[0][:2] == ["Numéro", "Point de vente"]
    # Stock, dont satellite, dont TNT, dont nus, dont sans numéro, vendus, stock de départ, situation du.
    assert ["100", "PDV CENT", None, "Oui", 1, 1, 0, 0, 0, 1, 0, None] in lignes

    lignes = feuille(client.get("/api/exports/decodeurs", headers=logistique))
    assert len(lignes) == 5
    # Les numéros sortent en texte : Excel ne les passera pas en notation scientifique.
    vendu = next(l for l in lignes if l[0] == A)
    assert isinstance(vendu[0], str) and vendu[2:4] == ["Satellite", "Vendu"] and vendu[6] == "PDV CENT"
    assert len(feuille(client.get("/api/exports/decodeurs", headers=logistique, params={"etat": "VENDU"}))) == 2

    lignes = feuille(client.get("/api/exports/ecarts", headers=logistique))
    assert [l[4] for l in lignes[1:]] == [E] and lignes[1][6] == "Décodeur jamais enregistré"
    assert len(feuille(client.get("/api/exports/ecarts", headers=logistique, params={"traites": True}))) == 1

    lignes = feuille(client.get("/api/exports/activite", headers=logistique))
    assert lignes[0][2:6] == ["Recrutements", "Recrutements TNT", "Réabonnements", "Réabonnements TNT"]
    assert lignes[1][:6] == ["100", "PDV CENT", 2, 0, 1, 0]


def test_acces_reserve(client, logistique):
    creer("scan", Role.SUIVI_ENTREPOT)
    scan = connecter(client, "scan")
    # Tableau de bord, écarts et activité : tous les profils. Le stock reste à la logistique.
    for chemin, statut in (
        ("/api/tableau-de-bord", 200), ("/api/exports/ecarts", 200), ("/api/exports/activite", 200),
        ("/api/performances", 200), ("/api/exports/stock-pdv", 403), ("/api/exports/decodeurs", 403),
    ):
        assert client.get(chemin, headers=scan).status_code == statut, chemin
        assert client.get(chemin).status_code == 401
    assert client.put("/api/parametres/seuils", headers=scan, json={"seuil_pdv": 1, "seuil_entrepot": 1}).status_code == 403


def test_performances_par_point_de_vente(client, logistique):
    client.post("/api/points-de-vente", headers=logistique, json={"numero": "100", "nom": "PDV CENT"})
    client.post("/api/points-de-vente", headers=logistique, json={"numero": "200", "nom": "PDV DEUX CENTS"})
    client.post("/api/points-de-vente", headers=logistique, json={"numero": "300", "nom": "PDV SANS ACTIVITE"})
    r = client.post(
        "/api/rapports/import",
        headers=logistique,
        files={"fichier": ("rapport.csv", rapport_d_hier(), "text/csv")},
        data={"simulation": "false"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["sur_stock_depart"] == 0

    p = client.get("/api/performances", headers=logistique).json()
    assert p["jours_couverts"] == [HIER_ISO] and (p["recrutements"], p["reabonnements"]) == (2, 3)
    assert [(l["nom"], l["recrutements"], l["reabonnements"]) for l in p["points_de_vente"]] == [
        ("PDV CENT", 2, 1),
        ("PDV DEUX CENTS", 0, 1),
        ("PDV FANTOME", 0, 1),
        ("PDV SANS ACTIVITE", 0, 0),
    ]
    fantome = p["points_de_vente"][2]
    assert fantome["pdv_id"] is None and fantome["stock"] is None
    # Hors période : tout le monde à zéro, aucun jour couvert.
    vide = client.get("/api/performances", headers=logistique, params={"du": "2020-01-01", "au": "2020-01-31"}).json()
    assert vide["jours_couverts"] == [] and vide["recrutements"] == 0 and len(vide["points_de_vente"]) == 3
    assert client.get("/api/performances", headers=logistique, params={"du": "2026-02-01", "au": "2026-01-01"}).status_code == 422


def test_recrutements_tnt_comptes_a_part(client, logistique):
    """CREAT du groupe KU = recrutement ; CREAT du tableau TNT = recrutement TNT, sans effet sur le stock."""
    from app.database import SessionLocal
    from app.models import PointDeVente

    with SessionLocal() as db:
        db.add(PointDeVente(numero="100", nom="PDV CENT", stock_depart=2, stock_depart_le=date.today() - timedelta(days=5)))
        db.add(PointDeVente(numero="200", nom="PDV DEUX CENTS"))
        db.commit()
    tnt = [
        ligne("100", "PDV CENT", "8001", "CREAT", "AVTTNTC2", "EASY TERMINAL HD", "61310000000001", jour=HIER),
        ligne("100", "PDV CENT", "8002", "REAAP", "TNTDD", "EASYTV", "61310000000002", jour=HIER),
        ligne("100", "PDV CENT", "8002", "REAAP", "TNTDD", "Redevance audiovisuelle OGP", "61310000000002", "3540", jour=HIER),
        ligne("200", "PDV DEUX CENTS", "8003", "CREAT", "AVTTNTC2", "EASY TERMINAL HD", "61310000000003", jour=HIER),
    ]
    ku = [
        *recrue("100", "PDV CENT", "9001", E, jour=HIER),
        ligne("100", "PDV CENT", "7001", "REAAV", "ACDD", "ACCESS", "24410000009999", jour=HIER),
    ]
    bilan = importer(client, logistique, rapport(ku, tnt, jour=HIER))
    # Un seul recrutement satellite, imputé au stock de départ ; les deux TNT ne sont ni des ventes de
    # ce stock ni des écarts, même chez le point de vente qui n'a aucun stock.
    assert (bilan["recrutements"], bilan["recrutements_tnt"], bilan["rapproches"], bilan["sur_stock_depart"]) == (1, 2, 1, 1)
    assert bilan["ecarts"] == {}
    pdv = {p["numero"]: p for p in client.get("/api/points-de-vente", headers=logistique).json()}
    assert (pdv["100"]["stock"], pdv["100"]["vendus"]) == (1, 1)

    lu = client.get(f"/api/rapports/{bilan['import_id']}", headers=logistique).json()
    assert (lu["nb_recrutements"], lu["nb_recrutements_tnt"], lu["nb_ecarts"]) == (1, 2, 0)
    recrutements = client.get(f"/api/rapports/{bilan['import_id']}/recrutements", headers=logistique).json()
    assert sorted((r["numabo"], r["tnt"], r["sur_stock_depart"], r["ecart"]) for r in recrutements) == [
        ("8001", True, False, None),
        ("8003", True, False, None),
        ("9001", False, True, None),
    ]

    p = client.get("/api/performances", headers=logistique).json()
    assert (p["recrutements"], p["recrutements_tnt"], p["reabonnements"], p["reabonnements_tnt"]) == (1, 2, 1, 1)
    assert [(l["nom"], l["recrutements"], l["recrutements_tnt"], l["reabonnements"], l["reabonnements_tnt"]) for l in p["points_de_vente"]] == [
        ("PDV CENT", 1, 1, 1, 1),
        ("PDV DEUX CENTS", 0, 1, 0, 0),
    ]
    assert [(j["jour"], j["nom"], j["recrutements"], j["recrutements_tnt"]) for j in p["par_jour"]] == [
        (HIER_ISO, "PDV CENT", 1, 1),
        (HIER_ISO, "PDV DEUX CENTS", 0, 1),
    ]
    t = tableau(client, logistique)
    assert (t["activite"][0]["recrutements"], t["activite"][0]["recrutements_tnt"]) == (1, 2)


def test_un_abonne_qui_reabonne_plusieurs_fois_compte_a_chaque_fois(client, logistique):
    client.post("/api/points-de-vente", headers=logistique, json={"numero": "100", "nom": "PDV CENT"})
    ku = [
        # Le même abonné réabonne à 10:00 (deux lignes : offre et taxe) puis de nouveau à 10:05.
        ligne("100", "PDV CENT", "7001", "REAAP", "EVDD", "EVASION", "24410000009999", jour=HIER, heure="10:00"),
        ligne("100", "PDV CENT", "7001", "REAAP", "EVDD", "Tarif July      2026", "24410000009999", "3540", jour=HIER, heure="10:00"),
        ligne("100", "PDV CENT", "7001", "REAAV", "EVDD", "EVASION", "24410000009999", jour=HIER, heure="10:05"),
        ligne("100", "PDV CENT", "7002", "REAAV", "ACDD", "ACCESS", "24410000008888", jour=HIER, heure="11:00"),
    ]
    tnt = [
        ligne("100", "PDV CENT", "8002", "REAAV", "TNTDD", "EASYTV", "61310000000002", jour=HIER, heure="20:41"),
        ligne("100", "PDV CENT", "8002", "REAAV", "TNTDD", "EASYTV", "61310000000002", jour=HIER, heure="23:02"),
    ]
    bilan = importer(client, logistique, rapport(ku, tnt, jour=HIER))
    attendu = {"satellite": {"echeance": 1, "avance": 2, "total": 3}, "tnt": {"echeance": 0, "avance": 2, "total": 2}}
    # L'aperçu et le détail du rapport donnent les mêmes nombres que les performances.
    assert bilan["reabonnements"] == attendu
    assert client.get(f"/api/rapports/{bilan['import_id']}", headers=logistique).json()["reabonnements"] == attendu
    p = client.get("/api/performances", headers=logistique).json()
    assert (p["reabonnements"], p["reabonnements_tnt"]) == (3, 2)
    assert (p["par_jour"][0]["reabonnements"], p["par_jour"][0]["reabonnements_tnt"]) == (3, 2)
    assert tableau(client, logistique)["activite"][0]["reabonnements"] == 5


def test_modifications_prestations_et_echanges_sont_comptes(client, logistique):
    client.post("/api/points-de-vente", headers=logistique, json={"numero": "100", "nom": "PDV CENT"})
    ku = [
        # Une modification écrite sur deux lignes, deux prestations à deux heures, un échange.
        ligne("100", "PDV CENT", "7001", "MODART", "EVDD", "EVASION", "24410000009999", jour=HIER, heure="10:00"),
        ligne("100", "PDV CENT", "7001", "MODART", "EVDD", "Tarif July      2026", "24410000009999", "3540", jour=HIER, heure="10:00"),
        ligne("100", "PDV CENT", "7002", "PREST", "DEPL", "Deplacement", "24410000008888", jour=HIER, heure="11:00"),
        ligne("100", "PDV CENT", "7002", "PREST", "DEPL", "Deplacement", "24410000008888", jour=HIER, heure="12:00"),
        ligne("100", "PDV CENT", "7003", "PAYECH", "ECH", "Echange", "24410000007777", jour=HIER, heure="13:00"),
    ]
    tnt = [ligne("100", "PDV CENT", "8002", "PREST", "DEPL", "Deplacement", "61310000000002", jour=HIER, heure="20:41")]
    bilan = importer(client, logistique, rapport(ku, tnt, jour=HIER))
    attendu = {
        "MODART": {"satellite": 1, "tnt": 0},
        "PAYECH": {"satellite": 1, "tnt": 0},
        "PREST": {"satellite": 2, "tnt": 1},
    }
    assert bilan["operations"] == attendu
    assert client.get(f"/api/rapports/{bilan['import_id']}", headers=logistique).json()["operations"] == attendu
    p = client.get("/api/performances", headers=logistique).json()
    assert (p["modifications"], p["prestations"], p["echanges"]) == (1, 3, 1)
    # Un point de vente sans recrutement ni réabonnement apparaît quand même dans le détail par jour.
    jour = p["par_jour"][0]
    assert (jour["numdist"], jour["modifications"], jour["prestations"], jour["echanges"]) == ("100", 1, 3, 1)
