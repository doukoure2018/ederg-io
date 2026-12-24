import io
from datetime import date, timedelta

from openpyxl import load_workbook

from app.models import Role
from tests.conftest import connecter, creer
from tests.test_rapports import A, B, C, importer, ligne, logistique, rapport, recrue  # noqa: F401

HIER = date.today() - timedelta(days=1)
JOUR = HIER.strftime("%d/%m/%Y")
MOIS = HIER.strftime("%Y-%m")


def jeu(client, entetes):
    """Un rapport d'hier : un point de vente VAD (860) et un autre (100)."""
    vad = client.post("/api/points-de-vente", headers=entetes, json={"numero": "860", "nom": "VAD TEST"}).json()
    client.post("/api/points-de-vente", headers=entetes, json={"numero": "100", "nom": "PDV CENT"})
    assert client.patch(f"/api/points-de-vente/{vad['id']}", headers=entetes, json={"vad": True}).json()["vad"] is True
    ku = [
        *recrue("860", "VAD TEST", "9001", A, jour=JOUR),
        *recrue("860", "VAD TEST", "9002", B, jour=JOUR),
        *recrue("100", "PDV CENT", "9003", C, jour=JOUR),
        ligne("100", "PDV CENT", "7001", "REAAP", "EVDD", "EVASION", "24410000009999", jour=JOUR, heure="10:00"),
        ligne("100", "PDV CENT", "7001", "REAAV", "EVDD", "EVASION", "24410000009999", jour=JOUR, heure="10:05"),
        ligne("100", "PDV CENT", "7003", "PAYECH", "SAVDEGZ", "SAV Decodeur", "24410000007777", jour=JOUR),
        ligne("860", "VAD TEST", "7004", "REAAP", "EVDD", "EVASION", "24410000006666", jour=JOUR, heure="09:00"),
        ligne("860", "VAD TEST", "7004", "REAAV", "EVDD", "EVASION", "24410000006666", jour=JOUR, heure="09:02"),
    ]
    tnt = [
        ligne("860", "VAD TEST", "8001", "CREAT", "AVTTNTC2", "EASY TERMINAL HD", "61310000000001", jour=JOUR),
        ligne("100", "PDV CENT", "8002", "REAAP", "TNTDD", "EASYTV", "61310000000002", jour=JOUR),
    ]
    return importer(client, entetes, rapport(ku, tnt, jour=JOUR))


def test_suivi_mensuel_jour_par_jour(client, logistique):
    bilan = jeu(client, logistique)
    # Le rapport journalier donne la part des points de vente VAD, à l'aperçu comme dans le détail.
    assert bilan["vad"] == {"recrut_sat": 2, "recrut_tnt": 1, "reabo": 2}
    assert client.get(f"/api/rapports/{bilan['import_id']}", headers=logistique).json()["vad"] == bilan["vad"]
    r = client.get(f"/api/suivi-mensuel/{MOIS}", headers=logistique)
    assert r.status_code == 200, r.text
    suivi = r.json()
    attendu = {
        "echanges": 1, "recrut_sat": 3, "reabo_sat": 4, "recrut_tnt": 1, "reabo_tnt": 1, "recrut_vad": 2, "recrut_vad_tnt": 1,
        "reabo_vad": 2,
    }
    jours = {j["jour"]: j for j in suivi["jours"]}
    assert jours[HIER.isoformat()]["chiffres"] == attendu
    assert suivi["realise"] == attendu and suivi["jours_importes"] == 1
    assert suivi["points_de_vente_vad"] == ["VAD TEST"]
    # Les autres jours du mois, jusqu'à aujourd'hui, sont listés sans chiffres : rapport non importé.
    assert suivi["jours"][0]["jour"] == HIER.replace(day=1).isoformat()
    assert all(j["chiffres"] is None for j in suivi["jours"] if j["jour"] != HIER.isoformat())
    assert suivi["objectifs_definis"] is False and suivi["pourcentage"] == {}


def test_objectifs_du_mois(client, logistique):
    jeu(client, logistique)
    # Les objectifs sont saisis par le responsable commercial ; la logistique les lit.
    assert client.put(f"/api/suivi-mensuel/{MOIS}/objectifs", headers=logistique, json={"recrut_sat": 10}).status_code == 403
    assert client.get(f"/api/suivi-mensuel/{MOIS}", headers=logistique).json()["objectifs_definis"] is False
    creer("commercial", Role.COMMERCIAL)
    lecteur, logistique = logistique, connecter(client, "commercial")
    url = f"/api/suivi-mensuel/{MOIS}/objectifs"
    r = client.put(url, headers=logistique, json={"recrut_sat": 10, "recrut_vad": 4})
    assert r.status_code == 200, r.text
    suivi = r.json()
    assert suivi["objectifs_definis"] is True and suivi["objectifs_par"]
    assert (suivi["objectifs"]["recrut_sat"], suivi["objectifs"]["recrut_vad"], suivi["objectifs"]["reabo_sat"]) == (10, 4, None)
    assert (suivi["reste"]["recrut_sat"], suivi["reste"]["recrut_vad"], suivi["reste"]["reabo_sat"]) == (7, 2, None)
    assert suivi["pourcentage"] == {"recrut_sat": 30, "recrut_vad": 50}
    # Corriger un objectif remplace l'ancien ; un objectif dépassé laisse un reste à zéro.
    # Les réabonnements VAD sont affichés mais ne portent jamais d'objectif.
    suivi = client.put(url, headers=logistique, json={"recrut_sat": 2, "reabo_vad": 50}).json()
    assert suivi["objectifs"]["reabo_vad"] is None and suivi["realise"]["reabo_vad"] == 2
    assert (suivi["reste"]["recrut_sat"], suivi["pourcentage"], suivi["objectifs"]["recrut_vad"]) == (0, {"recrut_sat": 150}, None)
    # Un autre mois n'a pas d'objectif.
    assert client.get("/api/suivi-mensuel/2020-01", headers=logistique).json()["objectifs_definis"] is False
    assert client.get(f"/api/suivi-mensuel/{MOIS}", headers=lecteur).json()["objectifs_par"] == "Commercial"
    assert client.put(url, headers=logistique, json={"recrut_sat": -1}).status_code == 422
    assert client.get("/api/suivi-mensuel/2026-13", headers=logistique).json()["detail"]["code"] == "MOIS_INVALIDE"


def test_suivi_mensuel_reserve_et_export(client, logistique):
    jeu(client, logistique)
    creer("commercial", Role.COMMERCIAL)
    r = client.put(f"/api/suivi-mensuel/{MOIS}/objectifs", headers=connecter(client, "commercial"), json={"recrut_sat": 10})
    assert r.status_code == 200, r.text
    creer("magasin", Role.SUIVI_ENTREPOT)
    magasin = connecter(client, "magasin")
    # Le suivi mensuel est lu par tous les profils ; seul le commercial fixe les objectifs.
    assert client.get(f"/api/suivi-mensuel/{MOIS}", headers=magasin).status_code == 200
    assert client.put(f"/api/suivi-mensuel/{MOIS}/objectifs", headers=magasin, json={}).status_code == 403

    r = client.get("/api/exports/suivi-mensuel", headers=logistique, params={"mois": MOIS})
    assert r.status_code == 200 and f"suivi_mensuel_{MOIS}.xlsx" in r.headers["content-disposition"]
    lignes = [list(l) for l in load_workbook(io.BytesIO(r.content)).active.iter_rows(values_only=True)]
    assert lignes[0][:3] == ["DÉSIGNATION", "ech dec", "recrut sat"]
    assert lignes[1][:3] == ["OBJECTIF", None, 10]
    hier = next(l for l in lignes if l[0] == f"LE {HIER.strftime('%d %m %Y')}")
    assert hier[1:] == [1, 3, 4, 1, 1, 2, 1, 2]
    assert lignes[-3][:3] == ["RÉALISÉ", 1, 3] and lignes[-2][:3] == ["RESTE À RÉALISER", None, 7]
    assert lignes[-1][2] == "30 %"
