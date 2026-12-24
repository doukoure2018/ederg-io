"""Profil « responsable commercial », rapports de plusieurs jours, objectifs par point de vente."""

import io
from datetime import date, timedelta

from openpyxl import load_workbook

from app.models import Role
from tests.conftest import connecter, creer
from tests.test_rapports import A, B, ENTETE, VIDE, importer, ligne, logistique, rapport, recrue  # noqa: F401

AUJOURD_HUI = date.today()
MOIS = AUJOURD_HUI.strftime("%Y-%m")
# Le mois de référence : celui d'avant. Sa première semaine sert de rapport hebdomadaire.
FIN_REFERENCE = AUJOURD_HUI.replace(day=1) - timedelta(days=1)
LUNDI = FIN_REFERENCE.replace(day=1)
MOIS_REFERENCE = LUNDI.strftime("%Y-%m")


def j(numero: int) -> str:
    """Le jour n° `numero` du mois de référence, au format du rapport."""
    return LUNDI.replace(day=numero).strftime("%d/%m/%Y")


def hebdomadaire(lignes, du=1, au=7):
    blocs = [f"Rapport d'Activité Distributeur Détaillé du {j(du)} au {j(au)}{VIDE}", VIDE]
    blocs += [f"Groupe 1 - KU RECEPTION PAR SATELL{VIDE}", VIDE, ENTETE, *lignes, VIDE]
    return ("\r\n".join(blocs) + "\r\n").encode("utf-8-sig")


def reabo(numdist, nom, numabo, jour, heure="10:00"):
    return ligne(numdist, nom, numabo, "REAAP", "EVDD", "EVASION", "24410000009999", jour=jour, heure=heure)


def semaine():
    """PDV 100 : 3 recrutements, 1 réabonnement. PDV 200 : 1 et 3. PDV 999 (hors liste) : 1 réabonnement."""
    return hebdomadaire(
        [
            *recrue("100", "PDV CENT", "9001", "24410000000101", jour=j(1)),
            *recrue("100", "PDV CENT", "9002", "24410000000102", jour=j(2)),
            *recrue("100", "PDV CENT", "9003", "24410000000103", jour=j(2)),
            *recrue("200", "PDV DEUX", "9004", "24410000000104", jour=j(3)),
            reabo("100", "PDV CENT", "7001", j(1)),
            reabo("200", "PDV DEUX", "7002", j(3)),
            reabo("200", "PDV DEUX", "7003", j(3)),
            reabo("200", "PDV DEUX", "7004", j(7)),
            reabo("999", "HORS LISTE", "7005", j(7)),
        ]
    )


def pdvs(client, entetes):
    for numero, nom in (("100", "PDV CENT"), ("200", "PDV DEUX")):
        assert client.post("/api/points-de-vente", headers=entetes, json={"numero": numero, "nom": nom}).status_code == 201


def commercial(client):
    creer("commercial", Role.COMMERCIAL)
    return connecter(client, "commercial")


def test_droits_du_responsable_commercial(client, logistique):
    com = commercial(client)
    pdvs(client, com)  # il crée des points de vente
    for chemin in (
        "/api/tableau-de-bord", "/api/ecarts", "/api/performances", f"/api/suivi-mensuel/{MOIS}", "/api/entrepots",
        "/api/points-de-vente", "/api/rapports", "/api/exports/stock-pdv",
    ):
        assert client.get(chemin, headers=com).status_code == 200, chemin
    # Commandes, décodeurs transférés et stock : la logistique seulement.
    assert client.get("/api/decodeurs", headers=com).status_code == 200  # lecture, pour la fiche d'un point de vente
    for chemin in ("/api/commandes", "/api/exports/decodeurs", "/api/utilisateurs"):
        assert client.get(chemin, headers=com).status_code == 403, chemin
    assert client.post("/api/entrepots", headers=com, json={"nom": "Dépôt"}).status_code == 403
    assert client.post("/api/decodeurs/1/retirer", headers=com, json={"motif": "essai"}).status_code == 403
    assert client.put("/api/parametres/seuils", headers=com, json={"seuil_pdv": 1, "seuil_entrepot": 1}).status_code == 403
    pdv = client.get("/api/points-de-vente", headers=com).json()[0]
    r = client.patch(f"/api/points-de-vente/{pdv['id']}", headers=com, json={"stock_depart": 5})
    assert r.status_code == 403
    assert client.patch(f"/api/points-de-vente/{pdv['id']}", headers=com, json={"localite": "BOKE"}).status_code == 200


def test_le_commercial_importe_mais_ne_remplace_pas(client, logistique):
    com = commercial(client)
    pdvs(client, logistique)
    fichier = rapport(recrue("100", "PDV CENT", "9001", A))
    assert importer(client, com, fichier, simulation=True)["remplacement_autorise"] is False
    assert importer(client, com, fichier)["import_id"]
    # Le même rapport, par l'un ou l'autre : refusé, en disant qui l'a déjà importé.
    for entetes in (com, logistique):
        refus = importer(client, entetes, fichier, attendu=409)["detail"]
        assert refus["code"] == "DEJA_IMPORTE" and "par Commercial" in refus["message"]
    assert importer(client, com, fichier, simulation=True, attendu=409)["detail"]["code"] == "DEJA_IMPORTE"
    assert importer(client, com, fichier, remplacer=True, attendu=409)["detail"]["code"] == "DEJA_IMPORTE"
    # La logistique voit l'aperçu, peut remplacer et annuler ; le commercial n'annule pas.
    apercu = importer(client, logistique, fichier, simulation=True)
    assert apercu["remplace"]["importe_par"] == "Commercial" and apercu["remplace"]["identique"] is True
    nouveau = importer(client, logistique, fichier, remplacer=True)["import_id"]
    assert client.post(f"/api/rapports/{nouveau}/annuler", headers=com).status_code == 403
    assert client.post(f"/api/rapports/{nouveau}/annuler", headers=logistique).status_code == 200


def test_rapport_hebdomadaire_reparti_jour_par_jour(client, logistique):
    pdvs(client, logistique)
    bilan = importer(client, logistique, semaine())
    assert (bilan["date_debut"], bilan["date_fin"], bilan["recrutements"]) == (LUNDI.isoformat(), LUNDI.replace(day=7).isoformat(), 4)

    suivi = client.get(f"/api/suivi-mensuel/{MOIS_REFERENCE}", headers=logistique).json()
    jours = {date.fromisoformat(x["jour"]).day: x for x in suivi["jours"]}
    assert suivi["jours_importes"] == 7
    assert [jours[n]["chiffres"]["recrut_sat"] for n in range(1, 8)] == [1, 2, 1, 0, 0, 0, 0]
    assert [jours[n]["chiffres"]["reabo_sat"] for n in range(1, 8)] == [1, 0, 2, 0, 0, 0, 2]
    assert jours[8]["chiffres"] is None and jours[4]["import_id"] == bilan["import_id"]
    assert (suivi["realise"]["recrut_sat"], suivi["realise"]["reabo_sat"]) == (4, 5)

    # Les performances suivent la date de l'opération : deux jours seulement de la semaine.
    perf = client.get("/api/performances", headers=logistique, params={"du": LUNDI.replace(day=2), "au": LUNDI.replace(day=3)}).json()
    assert (perf["recrutements"], perf["reabonnements"], len(perf["jours_couverts"])) == (3, 2, 2)

    # Un jour de cette semaine ne peut pas être importé une seconde fois.
    seul = rapport(recrue("100", "PDV CENT", "9009", B, jour=j(3)), jour=j(3))
    assert importer(client, logistique, seul, attendu=409)["detail"]["code"] == "DEJA_IMPORTE"

    # Un rapport à cheval (du 5 au 11) est accepté : ses jours déjà couverts (5, 6, 7) sont laissés de côté.
    cheval = hebdomadaire(
        [reabo("100", "PDV CENT", "7001", j(7)), *recrue("100", "PDV CENT", "9001", "24410000000101", jour=j(6)),
         reabo("100", "PDV CENT", "7100", j(8)), reabo("200", "PDV DEUX", "7101", j(11))],
        5, 11,
    )
    apercu = importer(client, logistique, cheval, simulation=True)
    assert apercu["jours_ecartes"] == [LUNDI.replace(day=n).isoformat() for n in (5, 6, 7)]
    assert (apercu["date_debut"], apercu["date_fin"], apercu["lignes"], apercu["lignes_ecartees"], apercu["recrutements"]) == (
        LUNDI.replace(day=8).isoformat(), LUNDI.replace(day=11).isoformat(), 2, 4, 0,
    )
    nouveau = importer(client, logistique, cheval)["import_id"]
    suivi = client.get(f"/api/suivi-mensuel/{MOIS_REFERENCE}", headers=logistique).json()
    # Rien n'est compté deux fois : la première semaine garde ses chiffres, la suite s'ajoute.
    assert (suivi["jours_importes"], suivi["realise"]["recrut_sat"], suivi["realise"]["reabo_sat"]) == (11, 4, 7)
    # Le même fichier une seconde fois : la logistique peut le remplacer, il reste réduit aux mêmes jours.
    encore = importer(client, logistique, cheval, simulation=True)
    assert encore["remplace"]["id"] == nouveau and encore["jours_ecartes"] == apercu["jours_ecartes"]
    importer(client, logistique, cheval, remplacer=True)
    assert client.get(f"/api/suivi-mensuel/{MOIS_REFERENCE}", headers=logistique).json()["realise"]["reabo_sat"] == 7

    # Un jour isolé au milieu d'une semaine : seuls les jours qui l'entourent sont importés.
    importer(client, logistique, rapport([reabo("100", "PDV CENT", "7200", j(14))], jour=j(14)))
    milieu = importer(client, logistique, hebdomadaire([reabo("100", "PDV CENT", "7201", j(13)), reabo("100", "PDV CENT", "7200", j(14)), reabo("100", "PDV CENT", "7202", j(15))], 12, 16))
    assert (milieu["jours_ecartes"], milieu["lignes"]) == ([LUNDI.replace(day=14).isoformat()], 2)
    assert client.get(f"/api/suivi-mensuel/{MOIS_REFERENCE}", headers=logistique).json()["realise"]["reabo_sat"] == 10


def test_objectifs_par_point_de_vente(client, logistique):
    com = commercial(client)
    pdvs(client, logistique)
    client.post("/api/points-de-vente", headers=logistique, json={"numero": "300", "nom": "PDV SANS ACTIVITE"})
    tnt = ligne("200", "PDV DEUX", "8001", "REAAP", "TNTDD", "EASYTV", "61310000000002", jour=j(2))
    contenu = semaine().decode("utf-8-sig") + "\r\n".join([f"Groupe 7 - RECEPTION PAR TNT{VIDE}", VIDE, ENTETE, tnt]) + "\r\n"
    importer(client, com, contenu.encode("utf-8-sig"))
    url = f"/api/suivi-mensuel/{MOIS}/points-de-vente"

    # Tant que le commercial n'a rien saisi : la base est là, pas les objectifs.
    avant = client.get(url, headers=logistique).json()
    sat = avant["satellite"]
    assert (sat["objectif_recrut"], sat["objectif_reabo"]) == (None, None)
    assert (avant["mois_reference"], avant["reference_jours_importes"], avant["reference_jours"]) == (
        LUNDI.isoformat(), 7, FIN_REFERENCE.day,
    )
    assert (sat["total_reference_recrut"], sat["total_reference_reabo"], avant["tnt"]["total_reference_reabo"]) == (4, 5, 1)
    assert all(p["satellite"]["objectif_recrut"] is None for p in avant["points_de_vente"])

    # Objectif du mois saisi, pas celui du mois passé : on divise par le réalisé du réseau (4 et 5).
    client.put(f"/api/suivi-mensuel/{MOIS}/objectifs", headers=com, json={"recrut_sat": 40, "reabo_sat": 100, "reabo_tnt": 7})
    apres = client.get(url, headers=logistique).json()
    assert (apres["satellite"]["diviseur_reabo"], apres["satellite"]["diviseur_reabo_est_objectif"]) == (5, False)
    par = {p["numdist"]: p for p in apres["points_de_vente"]}
    assert (par["100"]["satellite"]["reference_recrut"], par["100"]["satellite"]["objectif_recrut"], par["100"]["satellite"]["objectif_reabo"]) == (3, 30, 20)
    assert (par["200"]["satellite"]["objectif_recrut"], par["200"]["satellite"]["objectif_reabo"]) == (10, 60)
    # Le TNT est réparti à part, sur son propre objectif.
    assert (par["200"]["tnt"]["reference_reabo"], par["200"]["tnt"]["objectif_reabo"], par["100"]["tnt"]["objectif_reabo"]) == (1, 7, 0)
    assert (par["300"]["satellite"]["objectif_reabo"], par["300"]["pdv_id"] is not None) == (0, True)
    assert (par["999"]["satellite"]["objectif_reabo"], par["999"]["pdv_id"]) == (20, None)

    # Règle du classeur : dès que l'objectif du mois passé est saisi, c'est lui le diviseur.
    # 3 recrutements ÷ 8 × 40 = 15 ; 1 réabonnement ÷ 10 × 100 = 10. La somme ne fait plus l'objectif global.
    client.put(f"/api/suivi-mensuel/{MOIS_REFERENCE}/objectifs", headers=com, json={"recrut_sat": 8, "reabo_sat": 10})
    classeur = client.get(url, headers=logistique).json()
    assert (classeur["satellite"]["diviseur_recrut"], classeur["satellite"]["diviseur_reabo_est_objectif"]) == (8, True)
    par = {p["numdist"]: p for p in classeur["points_de_vente"]}
    assert (par["100"]["satellite"]["objectif_recrut"], par["100"]["satellite"]["objectif_reabo"]) == (15, 10)
    assert (par["200"]["satellite"]["objectif_recrut"], par["200"]["satellite"]["objectif_reabo"]) == (5, 30)
    assert classeur["tnt"]["diviseur_reabo_est_objectif"] is False and par["200"]["tnt"]["objectif_reabo"] == 7

    r = client.get("/api/exports/objectifs-pdv", headers=com, params={"mois": MOIS})
    assert r.status_code == 200
    lignes = [list(l) for l in load_workbook(io.BytesIO(r.content)).active.iter_rows(values_only=True)]
    assert lignes[0][3:6] == ["Recrut. sat mois passé", "Recrut. sat objectif calculé", "Recrut. sat objectif retenu"]
    assert next(l for l in lignes if l[0] == "100")[3:6] == [3, 15, 15]
    assert next(l for l in lignes if l[0] == "200")[15:18] == [1, 7, 7]


def test_objectif_ajuste_et_signalements(client, logistique):
    com = commercial(client)
    pdvs(client, logistique)
    importer(client, com, semaine())
    client.put(f"/api/suivi-mensuel/{MOIS}/objectifs", headers=com, json={"recrut_sat": 40, "reabo_sat": 100})
    url = f"/api/suivi-mensuel/{MOIS}/points-de-vente"
    ajuster = f"{url}/100/objectif"

    # Seul le commercial ajuste ; un motif est demandé, et au moins une valeur.
    assert client.put(ajuster, headers=logistique, json={"recrut_sat": 50, "motif": "mois creux"}).status_code == 403
    assert client.put(ajuster, headers=com, json={"recrut_sat": 50}).status_code == 422
    assert client.put(ajuster, headers=com, json={"motif": "mois creux"}).json()["detail"]["code"] == "AJUSTEMENT_VIDE"
    assert client.put(f"{url}/INCONNU/objectif", headers=com, json={"recrut_sat": 5, "motif": "essai"}).status_code == 404

    r = client.put(ajuster, headers=com, json={"recrut_sat": 50, "motif": "mois creux"})
    assert r.status_code == 200
    sat = next(p for p in r.json()["points_de_vente"] if p["numdist"] == "100")
    assert (sat["satellite"]["calcule_recrut"], sat["satellite"]["objectif_recrut"], sat["satellite"]["ajuste_recrut"]) == (30, 50, True)
    # Les réabonnements, laissés vides, gardent l'objectif calculé.
    assert (sat["satellite"]["objectif_reabo"], sat["satellite"]["ajuste_reabo"], sat["ajustement"]["motif"]) == (20, False, "mois creux")

    # Revenir au calcul.
    assert client.delete(ajuster, headers=logistique).status_code == 403
    apres = next(p for p in client.delete(ajuster, headers=com).json()["points_de_vente"] if p["numdist"] == "100")
    assert (apres["satellite"]["objectif_recrut"], apres["ajustement"]) == (30, None)


def test_signalements():
    from app.routers.mensuel import _signaux

    codes = lambda *a: [s.code for s in _signaux(*a)]  # noqa: E731
    # mesure, objectif, réalisé, avancement du réseau, référence, habituel, ajusté
    assert codes("recrut", 2, 60, 0.5, 1, None, False) == ["TROP_BAS"]
    assert codes("recrut", 10, 12, 0.5, 5, None, False) == []
    assert codes("reabo", 0, 21, 0.7, 0, None, False) == ["SANS_OBJECTIF"]
    assert codes("reabo", 0, 4, 0.7, 0, None, False) == []
    assert codes("reabo", 143, 18, 0.7, 127, None, False) == ["TROP_HAUT"]
    assert codes("reabo", 143, 60, 0.7, 127, None, False) == []
    # Trop tôt dans le mois pour juger un retard ; pas d'objectif, pas de signal.
    assert codes("reabo", 143, 0, 0.1, 127, None, False) == []
    assert codes("recrut", None, 60, 0.0, 1, None, False) == []
    # Mois de référence trois fois sous l'habitude ; plus signalé une fois l'objectif ajusté.
    assert codes("recrut", 2, 0, 0.0, 1, 20.0, False) == ["REFERENCE_INHABITUELLE"]
    assert codes("recrut", 30, 0, 0.0, 1, 20.0, True) == []
    assert codes("recrut", 2, 0, 0.0, 1, 2.0, False) == []


def test_rapport_d_historique_sans_effet_sur_le_stock(client, logistique):
    pdvs(client, logistique)
    # Sans stock suivi, l'historique n'est pas proposé : le rapport est sans effet de toute façon.
    assert importer(client, logistique, semaine(), simulation=True)["anterieur_au_suivi"] is False
    entrepot = client.post("/api/entrepots", headers=logistique, json={"nom": "Dépôt"}).json()
    client.post(f"/api/entrepots/{entrepot['id']}/entrees", headers=logistique, json={"quantite": 5})

    apercu = importer(client, logistique, semaine(), simulation=True)
    assert apercu["anterieur_au_suivi"] is True and apercu["ecarts"] == {"CARTE_INCONNUE": 4}
    r = client.post(
        "/api/rapports/import", headers=logistique, files={"fichier": ("semaine.csv", semaine())},
        data={"simulation": "false", "historique": "true"},
    )
    assert r.status_code == 200, r.text
    bilan = r.json()
    assert (bilan["historique"], bilan["ecarts"], bilan["recrutements"]) == (True, {}, 4)
    assert client.get("/api/ecarts", headers=logistique).json() == []
    assert client.get("/api/rapports", headers=logistique).json()[0]["historique"] is True
    # Les chiffres, eux, sont bien comptés.
    assert client.get(f"/api/suivi-mensuel/{MOIS_REFERENCE}", headers=logistique).json()["realise"]["recrut_sat"] == 4

    # Un rapport d'après le début du suivi ne peut pas être passé en historique.
    demain = (AUJOURD_HUI + timedelta(days=1)).strftime("%d/%m/%Y")
    r = client.post(
        "/api/rapports/import", headers=logistique,
        files={"fichier": ("r.csv", rapport(recrue("100", "PDV CENT", "9100", A, jour=demain), jour=demain))},
        data={"simulation": "true", "historique": "true"},
    )
    assert r.status_code == 422 and r.json()["detail"]["code"] == "HISTORIQUE_REFUSE"


def test_suivi_entrepot_limite_a_son_entrepot(client, logistique):
    creer("admin", Role.ADMIN)
    admin = connecter(client, "admin")
    pdvs(client, logistique)
    pdv = client.get("/api/points-de-vente", headers=logistique).json()[0]
    depots = []
    for nom in ("Dépôt Boké", "Dépôt Kamsar"):
        d = client.post("/api/entrepots", headers=logistique, json={"nom": nom}).json()
        client.post(f"/api/entrepots/{d['id']}/entrees", headers=logistique, json={"quantite": 5})
        depots.append(d["id"])
    commandes = [
        client.post("/api/commandes", headers=logistique, json={"pdv_id": pdv["id"], "entrepot_id": d, "quantite": 1}).json()["id"]
        for d in depots
    ]

    r = client.post("/api/utilisateurs", headers=admin, json={"identifiant": "magasin", "nom": "Magasin", "role": "SUIVI_ENTREPOT", "entrepot_id": depots[0]})
    assert r.status_code == 201 and r.json()["utilisateur"]["entrepot_id"] == depots[0]
    compte = r.json()["utilisateur"]["id"]
    client.post("/api/auth/connexion", json={"identifiant": "magasin", "mot_de_passe": r.json()["mot_de_passe_temporaire"]})
    from app.database import SessionLocal
    from app.models import Utilisateur
    from app.security import hacher_mot_de_passe
    from tests.conftest import MOT_DE_PASSE
    with SessionLocal() as db:
        u = db.get(Utilisateur, compte)
        u.mot_de_passe_hash, u.doit_changer_mot_de_passe = hacher_mot_de_passe(MOT_DE_PASSE), False
        db.commit()
    magasin = connecter(client, "magasin")

    # Il ne voit que les commandes de son entrepôt, et ne touche pas à celles des autres.
    assert [c["id"] for c in client.get("/api/commandes", headers=magasin).json()] == [commandes[0]]
    assert client.get(f"/api/commandes/{commandes[1]}", headers=magasin).json()["detail"]["code"] == "AUTRE_ENTREPOT"
    assert client.post(f"/api/commandes/{commandes[1]}/scans", headers=magasin, json={"numero": "24410000000077"}).status_code == 403
    assert client.post(f"/api/commandes/{commandes[1]}/envoyer", headers=magasin).status_code == 403
    # Sa commande : il la prépare, l'envoie, et la retrouve une fois validée.
    assert client.post(f"/api/commandes/{commandes[0]}/scans", headers=magasin, json={"numero": "24410000000078"}).status_code == 200
    assert client.post(f"/api/commandes/{commandes[0]}/envoyer", headers=magasin).status_code == 200
    assert client.post(f"/api/commandes/{commandes[0]}/valider", headers=logistique).status_code == 200
    assert client.get("/api/commandes", headers=magasin).json() == []
    faites = client.get("/api/commandes", headers=magasin, params={"ouvertes": "false"}).json()
    assert [(c["id"], c["statut"], c["prepare_par"]) for c in faites] == [(commandes[0], "VALIDEE", "Magasin")]

    # Sans entrepôt (ou avec un autre profil), aucune limite ; un entrepôt inconnu est refusé.
    assert client.patch(f"/api/utilisateurs/{compte}", headers=admin, json={"entrepot_id": 9999}).json()["detail"]["code"] == "ENTREPOT_INTROUVABLE"
    assert client.patch(f"/api/utilisateurs/{compte}", headers=admin, json={"entrepot_id": None}).json()["entrepot_id"] is None
    assert len(client.get("/api/commandes", headers=magasin, params={"ouvertes": "false"}).json()) == 2
    client.patch(f"/api/utilisateurs/{compte}", headers=admin, json={"entrepot_id": depots[1]})
    assert client.patch(f"/api/utilisateurs/{compte}", headers=admin, json={"role": "LOGISTIQUE"}).json()["entrepot_id"] is None


def test_meme_abonne_recrute_deux_jours_compte_deux_fois(client, logistique):
    """Comme dans le classeur « calcul objectif » : un recrutement = un abonné un jour donné."""
    pdvs(client, logistique)
    deux = hebdomadaire(
        [*recrue("100", "PDV CENT", "9500", "24410000000201", jour=j(2)), *recrue("100", "PDV CENT", "9500", "24410000000202", jour=j(5))]
    )
    apercu = importer(client, logistique, deux)
    assert apercu["recrutements"] == 2
    par = {p["numdist"]: p for p in client.get(f"/api/suivi-mensuel/{MOIS}/points-de-vente", headers=logistique).json()["points_de_vente"]}
    assert par["100"]["satellite"]["reference_recrut"] == 2
    assert client.get(f"/api/suivi-mensuel/{MOIS_REFERENCE}", headers=logistique).json()["realise"]["recrut_sat"] == 2
