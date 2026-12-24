import pytest
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Decodeur, Entrepot, ImportRapport, MouvementEntrepot, MouvementStock, PointDeVente, RapportLigne, Recrutement, Role
from tests.conftest import connecter, creer

ENTETE = (
    "DISTPRINC;NUMDIST;NOMDIST;CSALESMAN;LSALESMAN;CUSER;LUSER;CCIVIL;NOM;PRENOM;NUMABO;NUMABONT;DATE;CMOUVMT;"
    "MONTANT_TTC;MONTANT_HT;DEVISE;TX_TVA;GROUPE;CSOCIETE;CARTICLE;LARTICLE;DEBABO;FINABO;DUREE;VALIDFULL;NUMCARTE;"
    "NUMDECO;NUMSCRATCH;MONTANT_AUTRES_TAXES;IDTRANSACTION_MOBILE;ID_MYNETWORK;METHOD_MYNETWORK;PARABOLE;OPERATOR_ID"
)
VIDE = ";" * 34


def ligne(numdist, nom, numabo, mouvement, carticle, larticle, carte, montant="80000", jour="21/12/2026", heure="11:30"):
    return (
        f"45865;{numdist};{nom};;;122-1;AGENT;MR;Anonymous;Anonymous;{numabo};1;{jour} {heure};{mouvement};{montant};"
        f"67797;GNF;18%;KU;75;{carticle};{larticle};{jour};20/01/2027;30J;{jour};{carte};;;0;41369;34893;WD_NEW;OUI;"
    )


def recrue(numdist, nom, numabo, carte, jour="21/12/2026"):
    return [
        ligne(numdist, nom, numabo, "CREAT", "ACDD", "ACCESS", carte, jour=jour),
        ligne(numdist, nom, numabo, "CREAT", "ACDD", "Tarif July      2026", carte, "3540", jour=jour),
        ligne(numdist, nom, numabo, "CREAT", "AVZ4AC", "Terminal Z4 pour ACCESS", carte, "20000", jour=jour),
    ]


def rapport(lignes_ku, lignes_tnt=(), jour="21/12/2026"):
    """Même forme que le vrai fichier : titre, deux groupes, chacun avec son en-tête."""
    blocs = [f"Rapport d'Activité Distributeur Détaillé du {jour} au {jour}{VIDE}", VIDE]
    blocs += [f"Groupe 1 - KU RECEPTION PAR SATELL{VIDE}", VIDE, ENTETE, *lignes_ku, VIDE]
    if lignes_tnt:
        blocs += [f"Groupe 7 - RECEPTION PAR TNT{VIDE}", VIDE, ENTETE, *lignes_tnt]
    return ("\r\n".join(blocs) + "\r\n").encode("utf-8-sig")


A, B, C, D, E = "24410000000001", "24410000000002", "24410000000003", "24410000000004", "24410000000005"


@pytest.fixture
def logistique(client):
    creer("logi", Role.LOGISTIQUE)
    return connecter(client, "logi")


@pytest.fixture
def stock(logistique):
    """PDV 100 détient A et B, PDV 200 détient C, D est scanné mais encore en entrepôt. E est inconnu."""
    with SessionLocal() as db:
        p100 = PointDeVente(numero="100", nom="PDV CENT")
        p200 = PointDeVente(numero="200", nom="PDV DEUX CENTS")
        depot = Entrepot(nom="Entrepôt de test")
        db.add_all([p100, p200, depot])
        db.flush()
        db.add(MouvementEntrepot(entrepot_id=depot.id, type="ENTREE", quantite=2))
        db.add_all(
            [
                Decodeur(numero=A, etat="CHEZ_PDV", pdv_id=p100.id),
                Decodeur(numero="SN-B".replace("-", ""), numero_carte=B, etat="CHEZ_PDV", pdv_id=p100.id),
                Decodeur(numero=C, etat="CHEZ_PDV", pdv_id=p200.id),
                Decodeur(numero=D, etat="RESERVE", entrepot_id=depot.id),
            ]
        )
        db.commit()


def importer(client, entetes, contenu, simulation=False, remplacer=False, nom="rapport.csv", attendu=200):
    r = client.post(
        "/api/rapports/import",
        headers=entetes,
        files={"fichier": (nom, contenu)},
        data={"simulation": str(simulation).lower(), "remplacer": str(remplacer).lower()},
    )
    assert r.status_code == attendu, r.text
    return r.json()


def etats():
    with SessionLocal() as db:
        return {d.numero_carte or d.numero: d.etat for d in db.scalars(select(Decodeur))}


def stocks(client, entetes):
    return {p["numero"]: (p["stock"], p["vendus"]) for p in client.get("/api/points-de-vente", headers=entetes).json()}


JOUR = rapport(
    [
        *recrue("100", "PDV CENT", "9001", A),                      # rapproché
        *recrue("100", "PDV CENT", "9002", B),                      # rapproché par le numéro de carte
        *recrue("100", "PDV CENT", "9003", C),                      # détenu par le PDV 200
        *recrue("200", "PDV DEUX CENTS", "9004", D),                # encore en entrepôt
        *recrue("999", "PDV FANTOME", "9005", E),                   # carte et PDV inconnus
        ligne("100", "PDV CENT", "7001", "REAAP", "EVDD", "EVASION", "24410000009999", "160000"),
        ligne("100", "PDV CENT", "7001", "REAAP", "EVDD", "Tarif July      2026", "24410000009999", "3540"),
    ],
    [ligne("200", "PDV DEUX CENTS", "7002", "REAAV", "TNTDD", "EASYTV", "61310000000001", "25000")],
)


def test_apercu_calcule_tout_sans_rien_ecrire(client, logistique, stock):
    bilan = importer(client, logistique, JOUR, simulation=True)
    assert (bilan["simulation"], bilan["import_id"]) == (True, None)
    assert (bilan["date_debut"], bilan["date_fin"], bilan["distributeur"]) == ("2026-12-21", "2026-12-21", "45865")
    assert bilan["lignes"] == 18
    assert bilan["mouvements"] == {"CREAT": 15, "REAAP": 2, "REAAV": 1}
    assert (bilan["recrutements"], bilan["rapproches"]) == (5, 2)
    assert bilan["ecarts"] == {"PDV_DIFFERENT": 1, "ENCORE_EN_ENTREPOT": 1, "CARTE_INCONNUE": 1}
    assert bilan["pdvs_inconnus"] == [{"numero": "999", "nom": "PDV FANTOME", "lignes": 3, "recrutements": 1}]
    assert bilan["remplace"] is None

    assert set(etats().values()) == {"CHEZ_PDV", "RESERVE"}
    with SessionLocal() as db:
        assert db.scalars(select(ImportRapport)).all() == []
        assert db.scalars(select(MouvementStock)).all() == []


def test_import_met_le_stock_a_jour(client, logistique, stock):
    assert stocks(client, logistique) == {"100": (2, 0), "200": (1, 0)}
    bilan = importer(client, logistique, JOUR)
    assert bilan["import_id"] is not None

    # A et B vendus par leur détenteur ; C vendu aussi (il a quitté le réseau) mais signalé ; D intact.
    assert etats() == {A: "VENDU", B: "VENDU", C: "VENDU", D: "RESERVE"}
    assert stocks(client, logistique) == {"100": (0, 2), "200": (0, 1)}

    with SessionLocal() as db:
        assert len(db.scalars(select(RapportLigne)).all()) == 18
        groupes = {l.groupe for l in db.scalars(select(RapportLigne))}
        assert groupes == {"Groupe 1 - KU RECEPTION PAR SATELL", "Groupe 7 - RECEPTION PAR TNT"}
        ventes = db.scalars(select(MouvementStock).where(MouvementStock.type == "VENTE")).all()
        assert len(ventes) == 3 and "21/12/2026" in ventes[0].commentaire
        brute = db.scalars(select(RapportLigne).where(RapportLigne.numabo == "9001")).first()
        assert brute.donnees["PARABOLE"] == "OUI" and brute.date_mouvement.hour == 11

    recrutements = client.get(f"/api/rapports/{bilan['import_id']}/recrutements", headers=logistique).json()
    par_carte = {r["numcarte"]: r for r in recrutements}
    assert par_carte[A]["ecart"] is None and par_carte[A]["article"] == "Terminal Z4 pour ACCESS"
    assert par_carte[C]["ecart"] == "PDV_DIFFERENT"
    assert (par_carte[C]["pdv"]["nom"], par_carte[C]["detenteur"]) == ("PDV CENT", "PDV DEUX CENTS")
    assert par_carte[E]["pdv"] is None and par_carte[E]["decodeur_id"] is None

    liste = client.get("/api/rapports", headers=logistique).json()
    assert [(i["nb_lignes"], i["nb_recrutements"], i["nb_rapproches"], i["nb_ecarts"], i["importe_par"]) for i in liste] == [
        (18, 5, 2, 3, "Logi")
    ]


def test_reimport_ne_double_rien(client, logistique, stock):
    importer(client, logistique, JOUR)
    refus = importer(client, logistique, JOUR, attendu=409)
    assert refus["detail"]["code"] == "DEJA_IMPORTE"

    apercu = importer(client, logistique, JOUR, simulation=True)
    assert apercu["remplace"]["identique"] is True
    assert (apercu["recrutements"], apercu["rapproches"]) == (5, 2)  # mêmes chiffres : l'ancien est défait d'abord

    importer(client, logistique, JOUR, remplacer=True)
    assert etats() == {A: "VENDU", B: "VENDU", C: "VENDU", D: "RESERVE"}
    with SessionLocal() as db:
        assert len(db.scalars(select(RapportLigne)).all()) == 18
        assert len(db.scalars(select(Recrutement)).all()) == 5
        assert sorted(i.statut for i in db.scalars(select(ImportRapport))) == ["ACTIF", "REMPLACE"]
    assert len(client.get("/api/rapports", headers=logistique).json()) == 1
    assert len(client.get("/api/rapports", headers=logistique, params={"tous": True}).json()) == 2


def test_reimport_apres_correction_resorbe_les_ecarts(client, logistique, stock):
    importer(client, logistique, JOUR)
    # On crée le point de vente manquant et on enregistre le décodeur E chez lui.
    with SessionLocal() as db:
        fantome = PointDeVente(numero="999", nom="PDV FANTOME")
        db.add(fantome)
        db.flush()
        db.add(Decodeur(numero=E, etat="CHEZ_PDV", pdv_id=fantome.id))
        db.commit()
    bilan = importer(client, logistique, JOUR, remplacer=True)
    assert bilan["rapproches"] == 3
    assert bilan["ecarts"] == {"PDV_DIFFERENT": 1, "ENCORE_EN_ENTREPOT": 1}
    assert bilan["pdvs_inconnus"] == []


def test_annulation_remet_les_decodeurs_en_stock(client, logistique, stock):
    bilan = importer(client, logistique, JOUR)
    r = client.post(f"/api/rapports/{bilan['import_id']}/annuler", headers=logistique)
    assert r.status_code == 200 and r.json()["statut"] == "ANNULE"
    assert etats() == {A: "CHEZ_PDV", B: "CHEZ_PDV", C: "CHEZ_PDV", D: "RESERVE"}
    assert stocks(client, logistique) == {"100": (2, 0), "200": (1, 0)}
    assert client.get("/api/ecarts", headers=logistique).json() == []
    assert client.post(f"/api/rapports/{bilan['import_id']}/annuler", headers=logistique).status_code == 409
    # La période est de nouveau libre.
    importer(client, logistique, JOUR)


def test_deux_jours_et_carte_deja_vendue(client, logistique, stock):
    importer(client, logistique, JOUR)
    lendemain = rapport([*recrue("100", "PDV CENT", "9100", A, jour="22/12/2026")], jour="22/12/2026")
    bilan = importer(client, logistique, lendemain)
    assert bilan["ecarts"] == {"DEJA_VENDU": 1}
    assert len(client.get("/api/rapports", headers=logistique).json()) == 2
    # Annuler le second jour ne touche pas la vente du premier.
    client.post(f"/api/rapports/{bilan['import_id']}/annuler", headers=logistique)
    assert etats()[A] == "VENDU"


def test_ecarts_a_traiter_puis_traites(client, logistique, stock):
    importer(client, logistique, JOUR)
    ouverts = client.get("/api/ecarts", headers=logistique).json()
    assert {e["ecart"] for e in ouverts} == {"PDV_DIFFERENT", "ENCORE_EN_ENTREPOT", "CARTE_INCONNUE"}

    cible = next(e for e in ouverts if e["ecart"] == "CARTE_INCONNUE")
    assert client.post(f"/api/ecarts/{cible['id']}/traiter", headers=logistique, json={"note": "x"}).status_code == 422
    r = client.post(f"/api/ecarts/{cible['id']}/traiter", headers=logistique, json={"note": "Stock d'avant l'outil"})
    assert r.status_code == 200 and r.json()["traite_par"] == "Logi"
    assert len(client.get("/api/ecarts", headers=logistique).json()) == 2
    traites = client.get("/api/ecarts", headers=logistique, params={"traites": True}).json()
    assert [e["note"] for e in traites] == ["Stock d'avant l'outil"]

    # Le réimport conserve l'explication tant que l'écart est le même.
    importer(client, logistique, JOUR, remplacer=True)
    traites = client.get("/api/ecarts", headers=logistique, params={"traites": True}).json()
    assert [e["note"] for e in traites] == ["Stock d'avant l'outil"]

    client.post(f"/api/ecarts/{traites[0]['id']}/rouvrir", headers=logistique)
    assert len(client.get("/api/ecarts", headers=logistique).json()) == 3


def test_fichiers_refuses(client, logistique):
    tronque = rapport(recrue("100", "PDV CENT", "9001", "2,44101E+13"))
    r = importer(client, logistique, tronque, simulation=True, attendu=400)
    assert r["detail"]["code"] == "NUMEROS_TRONQUES" and "Excel" in r["detail"]["message"]

    assert importer(client, logistique, b"NO;DA\n1;X\n", simulation=True, attendu=400)["detail"]["code"] == "RAPPORT_NON_RECONNU"
    sans_colonne = rapport([]).replace(b";NUMCARTE;", b";AUTRE;")
    assert importer(client, logistique, sans_colonne, simulation=True, attendu=400)["detail"]["code"] == "COLONNES_MANQUANTES"
    assert importer(client, logistique, rapport([]), simulation=True, attendu=400)["detail"]["code"] == "RAPPORT_VIDE"


def test_periodes_qui_se_chevauchent(client, logistique, stock):
    importer(client, logistique, JOUR)
    semaine = JOUR.replace("du 21/12/2026 au 21/12/2026".encode(), "du 20/12/2026 au 26/12/2026".encode())
    # Les lignes de cette semaine sont toutes du 21, déjà importé : il ne reste rien de nouveau.
    r = importer(client, logistique, semaine, simulation=True, attendu=409)
    assert r["detail"]["code"] == "DEJA_IMPORTE"


def test_acces_reserve(client, logistique):
    creer("scan", Role.SUIVI_ENTREPOT)
    scan = connecter(client, "scan")
    assert client.get("/api/rapports", headers=scan).status_code == 403
    assert client.get("/api/ecarts", headers=scan).status_code == 200  # les écarts sont lus par tous
    assert client.post("/api/ecarts/1/traiter", headers=scan, json={"note": "vu"}).status_code == 403
    assert client.post("/api/rapports/import", headers=scan, files={"fichier": ("r.csv", JOUR)}).status_code == 403
