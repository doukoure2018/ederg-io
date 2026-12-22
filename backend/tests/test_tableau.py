import io
from datetime import date, timedelta

from openpyxl import load_workbook

from app.models import Role
from tests.conftest import connecter, creer
from tests.test_rapports import A, B, C, D, E, importer, ligne, logistique, rapport, recrue, stock  # noqa: F401

HIER = (date.today() - timedelta(days=1)).strftime("%d/%m/%Y")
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
    assert t["stock"] == {"en_entrepot": 0, "reserves": 0, "chez_pdv": 0, "vendus": 0}
    assert t["a_faire"]["dernier_rapport"] is None and t["a_faire"]["jours_sans_rapport"] == 0
    assert t["pdvs_stock_bas"] == [] and t["activite"] == [] and t["meilleurs_pdvs"] == []
    assert t["seuils"] == {"seuil_pdv": 3, "seuil_entrepot": 20}


def test_tableau_apres_un_rapport(client, logistique, stock):
    importer(client, logistique, rapport_d_hier())
    t = tableau(client, logistique)

    assert t["stock"] == {"en_entrepot": 1, "reserves": 0, "chez_pdv": 2, "vendus": 1}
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
    client.post(f"/api/entrepots/{e['id']}/entrees", headers=logistique, json={"lignes": [{"numero": A}, {"numero": B}]})
    for numero in (A, B):
        c = client.post("/api/commandes", headers=logistique, json={"pdv_id": pdv["id"], "entrepot_id": e["id"], "quantite": 1}).json()
        client.post(f"/api/commandes/{c['id']}/scans", headers=logistique, json={"numero": numero})
        client.post(f"/api/commandes/{c['id']}/envoyer", headers=logistique)
        if numero == A:
            client.post(f"/api/commandes/{c['id']}/valider", headers=logistique)

    t = tableau(client, logistique)
    assert t["stock"] == {"en_entrepot": 0, "reserves": 1, "chez_pdv": 1, "vendus": 0}
    assert (t["a_faire"]["commandes_a_preparer"], t["a_faire"]["commandes_a_valider"]) == (0, 1)
    assert [(p["nom"], p["stock"], p["commande_en_cours"]) for p in t["pdvs_stock_bas"]] == [("PDV CENT", 1, True)]
    assert t["entrepots_stock_bas"] == [{"id": e["id"], "nom": "Entrepôt A", "en_stock": 0}]


def feuille(reponse):
    assert reponse.status_code == 200, reponse.text
    assert "spreadsheetml" in reponse.headers["content-type"]
    assert ".xlsx" in reponse.headers["content-disposition"]
    return [list(l) for l in load_workbook(io.BytesIO(reponse.content)).active.iter_rows(values_only=True)]


def test_exports(client, logistique, stock):
    importer(client, logistique, rapport_d_hier())

    lignes = feuille(client.get("/api/exports/stock-pdv", headers=logistique))
    assert lignes[0][:2] == ["Numéro", "Point de vente"]
    assert ["100", "PDV CENT", None, "Oui", 1, 1] in lignes

    lignes = feuille(client.get("/api/exports/decodeurs", headers=logistique))
    assert len(lignes) == 5
    # Les numéros sortent en texte : Excel ne les passera pas en notation scientifique.
    vendu = next(l for l in lignes if l[0] == A)
    assert isinstance(vendu[0], str) and vendu[2] == "Vendu" and vendu[5] == "PDV CENT"
    assert len(feuille(client.get("/api/exports/decodeurs", headers=logistique, params={"etat": "VENDU"}))) == 2

    lignes = feuille(client.get("/api/exports/ecarts", headers=logistique))
    assert [l[4] for l in lignes[1:]] == [E] and lignes[1][6] == "Décodeur jamais enregistré"
    assert len(feuille(client.get("/api/exports/ecarts", headers=logistique, params={"traites": True}))) == 1

    lignes = feuille(client.get("/api/exports/activite", headers=logistique))
    assert lignes[1][:4] == ["100", "PDV CENT", 2, 1]


def test_acces_reserve(client, logistique):
    creer("scan", Role.SUIVI_ENTREPOT)
    scan = connecter(client, "scan")
    for chemin in ("/api/tableau-de-bord", "/api/exports/stock-pdv", "/api/exports/decodeurs", "/api/exports/ecarts", "/api/exports/activite"):
        assert client.get(chemin, headers=scan).status_code == 403
        assert client.get(chemin).status_code == 401
    assert client.put("/api/parametres/seuils", headers=scan, json={"seuil_pdv": 1, "seuil_entrepot": 1}).status_code == 403
