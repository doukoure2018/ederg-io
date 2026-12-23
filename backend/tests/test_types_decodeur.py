"""Stock par type de décodeur : satellite, TNT, nu, de l'entrepôt au rapport Canal+."""

from datetime import date, timedelta

from app.models import Role
from tests.conftest import connecter, creer
from tests.test_rapports import importer, ligne, logistique, rapport, recrue  # noqa: F401

JOUR = (date.today() - timedelta(days=1)).strftime("%d/%m/%Y")
S1, S2, T1, T2, N1 = "24520000000001", "24520000000002", "61310000000001", "61310000000002", "24520000000009"


def lieux(client, h):
    entrepot = client.post("/api/entrepots", headers=h, json={"nom": "Dépôt"}).json()
    pdv = client.post("/api/points-de-vente", headers=h, json={"numero": "100", "nom": "PDV CENT"}).json()
    return entrepot, pdv


def test_entrees_et_retraits_par_type(client, logistique):
    entrepot, _ = lieux(client, logistique)
    url = f"/api/entrepots/{entrepot['id']}"
    assert client.post(f"{url}/entrees", headers=logistique, json={}).json()["detail"]["code"] == "QUANTITE_MANQUANTE"
    r = client.post(f"{url}/entrees", headers=logistique, json={"quantite": 10, "quantite_tnt": 4, "quantite_nu": 2})
    assert r.status_code == 200, r.text
    assert r.json()["en_stock"] == 16
    assert {t: v["en_stock"] for t, v in r.json()["par_type"].items()} == {"SAT": 10, "TNT": 4, "NU": 2}
    # Sans type, une entrée ou un retrait porte sur le satellite, comme avant.
    assert client.post(f"{url}/entrees", headers=logistique, json={"quantite": 1}).json()["par_type"]["SAT"]["en_stock"] == 11

    trop = client.post(f"{url}/retraits", headers=logistique, json={"quantite": 5, "type": "TNT", "motif": "casse"})
    assert trop.status_code == 409 and "4 décodeur(s) TNT" in trop.json()["detail"]["message"]
    r = client.post(f"{url}/retraits", headers=logistique, json={"quantite": 1, "type": "NU", "motif": "casse"})
    assert {t: v["en_stock"] for t, v in r.json()["par_type"].items()} == {"SAT": 11, "TNT": 4, "NU": 1}
    mouvements = client.get(f"{url}/mouvements", headers=logistique).json()
    assert [(m["type"], m["type_decodeur"], m["quantite"]) for m in mouvements][:2] == [("RETRAIT", "NU", -1), ("ENTREE", "SAT", 1)]


def parcours(client, logistique):
    entrepot, pdv = lieux(client, logistique)
    client.post(f"/api/entrepots/{entrepot['id']}/entrees", headers=logistique, json={"quantite": 5, "quantite_tnt": 1, "quantite_nu": 3})
    corps = {"pdv_id": pdv["id"], "entrepot_id": entrepot["id"]}
    assert client.post("/api/commandes", headers=logistique, json=corps).json()["detail"]["code"] == "QUANTITE_MANQUANTE"
    c = client.post("/api/commandes", headers=logistique, json={**corps, "quantite": 2, "quantite_tnt": 2, "quantite_nu": 1})
    assert c.status_code == 201, c.text
    c = c.json()
    assert c["quantite"] == 5
    assert {t: v["demandes"] for t, v in c["par_type"].items()} == {"SAT": 2, "TNT": 2, "NU": 1}
    scans = f"/api/commandes/{c['id']}/scans"

    def scanner(numero, type_=None):
        return client.post(scans, headers=logistique, json={"numero": numero, **({"type": type_} if type_ else {})})

    assert scanner(S1).status_code == 200
    # Un numéro en 613 est rangé en TNT tout seul, même si on annonce autre chose.
    r = scanner(T1, "NU")
    assert r.status_code == 200 and {d["numero"]: d["type"] for d in r.json()["decodeurs"]} == {S1: "SAT", T1: "TNT"}
    # L'entrepôt n'a qu'un TNT : le second est refusé.
    assert scanner(T2).json()["detail"]["code"] == "STOCK_INSUFFISANT"
    assert scanner(S2).status_code == 200
    # Les deux satellites sont scannés : un troisième numéro en 245 est refusé, sauf annoncé comme nu.
    refus = scanner(N1)
    assert refus.status_code == 409 and "satellite" in refus.json()["detail"]["message"]
    r = scanner(N1, "NU")
    assert r.status_code == 200
    assert {t: v["scannes"] for t, v in r.json()["par_type"].items()} == {"SAT": 2, "TNT": 1, "NU": 1}
    # L'entrepôt compte les réservés type par type.
    stock = client.get(f"/api/entrepots/{entrepot['id']}", headers=logistique).json()["par_type"]
    assert stock == {"SAT": {"en_stock": 3, "reserves": 2}, "TNT": {"en_stock": 0, "reserves": 1}, "NU": {"en_stock": 2, "reserves": 1}}
    assert client.post(f"/api/commandes/{c['id']}/envoyer", headers=logistique).json()["detail"]["code"] == "COMMANDE_INCOMPLETE"

    # Une livraison de TNT arrive : la commande peut se terminer.
    client.post(f"/api/entrepots/{entrepot['id']}/entrees", headers=logistique, json={"quantite_tnt": 3})
    assert scanner(T2).status_code == 200
    assert client.post(f"/api/commandes/{c['id']}/envoyer", headers=logistique).status_code == 200
    assert client.post(f"/api/commandes/{c['id']}/valider", headers=logistique).status_code == 200
    stock = client.get(f"/api/entrepots/{entrepot['id']}", headers=logistique).json()
    assert {t: v["en_stock"] for t, v in stock["par_type"].items()} == {"SAT": 3, "TNT": 2, "NU": 2} and stock["reserves"] == 0
    sorties = [m for m in client.get(f"/api/entrepots/{entrepot['id']}/mouvements", headers=logistique).json() if m["type"] == "SORTIE"]
    assert sorted((m["type_decodeur"], m["quantite"]) for m in sorties) == [("NU", -1), ("SAT", -2), ("TNT", -2)]
    fiche = next(p for p in client.get("/api/points-de-vente", headers=logistique).json() if p["id"] == pdv["id"])
    assert (fiche["stock"], fiche["stock_tnt"], fiche["stock_nu"]) == (5, 2, 1)
    transferes = client.get("/api/decodeurs", headers=logistique, params={"transferes": True}).json()["elements"]
    assert {d["numero"]: d["type"] for d in transferes} == {S1: "SAT", S2: "SAT", T1: "TNT", T2: "TNT", N1: "NU"}
    return entrepot, pdv


def test_commande_par_type_du_scan_a_la_validation(client, logistique):
    parcours(client, logistique)


def test_le_rapport_sort_chaque_decodeur_du_bon_stock(client, logistique):
    _, pdv = parcours(client, logistique)
    client.post("/api/points-de-vente", headers=logistique, json={"numero": "200", "nom": "PDV SANS TNT"})
    ku = [
        *recrue("100", "PDV CENT", "9001", S1, jour=JOUR),
        # Échange : le décodeur nu remis au point de vente sort de son stock.
        ligne("100", "PDV CENT", "7001", "PAYECH", "SAVDEGZ", "SAV Decodeur GlobalZ", N1, "20000", jour=JOUR),
        # Échange d'un décodeur que personne ne connaît, chez un point de vente qui n'a jamais reçu de nu.
        ligne("200", "PDV SANS TNT", "7002", "PAYECH", "SAVDEGZ", "SAV Decodeur GlobalZ", "24520000000777", "20000", jour=JOUR),
    ]
    tnt = [
        ligne("100", "PDV CENT", "8001", "CREAT", "AVTTNTC2", "EASY TERMINAL HD", T1, jour=JOUR),
        # TNT inconnu chez un point de vente qui détient du TNT : un des siens aurait dû sortir, c'est un écart.
        ligne("100", "PDV CENT", "8002", "CREAT", "AVTTNTC2", "EASY TERMINAL HD", "61310000000999", jour=JOUR),
        # TNT inconnu chez un point de vente sans TNT : seulement compté, pas d'écart.
        ligne("200", "PDV SANS TNT", "8003", "CREAT", "AVTTNTC2", "EASY TERMINAL HD", "61310000000888", jour=JOUR),
    ]
    bilan = importer(client, logistique, rapport(ku, tnt, jour=JOUR))
    # Les échanges ne sont pas des recrutements.
    assert (bilan["recrutements"], bilan["recrutements_tnt"], bilan["ecarts"]) == (1, 3, {"CARTE_INCONNUE": 1})
    fiche = next(p for p in client.get("/api/points-de-vente", headers=logistique).json() if p["id"] == pdv["id"])
    # Il reste S2 (satellite) et T2 (TNT) ; le nu est sorti.
    assert (fiche["stock"], fiche["stock_tnt"], fiche["stock_nu"], fiche["vendus"]) == (2, 1, 0, 3)
    lignes = client.get(f"/api/rapports/{bilan['import_id']}/recrutements", headers=logistique).json()
    assert sorted((r["numcarte"], r["tnt"], r["echange"], r["ecart"]) for r in lignes) == [
        (S1, False, False, None),
        (N1, False, True, None),
        ("24520000000777", False, True, None),
        (T1, True, False, None),
        ("61310000000888", True, False, None),
        ("61310000000999", True, False, "CARTE_INCONNUE"),
    ]
    # Annuler le rapport remet les trois décodeurs chez le point de vente.
    client.post(f"/api/rapports/{bilan['import_id']}/annuler", headers=logistique)
    fiche = next(p for p in client.get("/api/points-de-vente", headers=logistique).json() if p["id"] == pdv["id"])
    assert (fiche["stock"], fiche["stock_tnt"], fiche["stock_nu"]) == (5, 2, 1)


def test_filtre_par_type_tableau_de_bord_et_alertes(client, logistique):
    entrepot, pdv = parcours(client, logistique)
    tnt = client.get("/api/decodeurs", headers=logistique, params={"transferes": True, "type": "TNT"}).json()
    assert tnt["total"] == 2 and {d["numero"] for d in tnt["elements"]} == {T1, T2}
    assert client.get("/api/exports/decodeurs.txt", headers=logistique, params={"type": "NU"}).text.split() == [N1]

    tableau = client.get("/api/tableau-de-bord", headers=logistique).json()
    assert tableau["stock"]["en_entrepot_par_type"] == {"SAT": 3, "TNT": 2, "NU": 2}
    assert tableau["stock"]["chez_pdv_par_type"] == {"SAT": 2, "TNT": 2, "NU": 1}
    assert tableau["stock"]["en_entrepot"] == 7 and tableau["stock"]["chez_pdv"] == 5

    # 100 satellites arrivent : le total n'est plus bas, mais le TNT et le nu le restent.
    client.post(f"/api/entrepots/{entrepot['id']}/entrees", headers=logistique, json={"quantite": 100})
    alerte = client.get("/api/tableau-de-bord", headers=logistique).json()["entrepots_stock_bas"]
    assert [(a["nom"], a["types_bas"]) for a in alerte] == [("Dépôt", ["TNT", "NU"])]


def test_un_entrepot_tout_satellite_n_a_pas_d_alerte_tnt(client, logistique):
    entrepot, _ = lieux(client, logistique)
    client.post(f"/api/entrepots/{entrepot['id']}/entrees", headers=logistique, json={"quantite": 100})
    assert client.get("/api/tableau-de-bord", headers=logistique).json()["entrepots_stock_bas"] == []
