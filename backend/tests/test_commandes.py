import pytest
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Decodeur, MouvementStock, Role
from tests.conftest import connecter, creer

N = [f"2441000000000{i}" for i in range(1, 7)]


@pytest.fixture
def logi(client):
    creer("logi", Role.LOGISTIQUE)
    return connecter(client, "logi")


@pytest.fixture
def scan(client):
    creer("scan", Role.SUIVI_ENTREPOT)
    return connecter(client, "scan")


@pytest.fixture
def lieux(client, logi):
    """Entrepôt A avec 4 décodeurs, entrepôt B avec 1, et un point de vente."""
    a = client.post("/api/entrepots", headers=logi, json={"nom": "Entrepôt A"}).json()
    b = client.post("/api/entrepots", headers=logi, json={"nom": "Entrepôt B"}).json()
    pdv = client.post("/api/points-de-vente", headers=logi, json={"numero": "100", "nom": "PDV CENT"}).json()
    assert client.post(f"/api/entrepots/{a['id']}/entrees", headers=logi, json={"quantite": 4}).status_code == 200
    assert client.post(f"/api/entrepots/{b['id']}/entrees", headers=logi, json={"quantite": 1}).status_code == 200
    return {"a": a["id"], "b": b["id"], "pdv": pdv["id"]}


def commander(client, logi, lieux, quantite=2):
    r = client.post(
        "/api/commandes",
        headers=logi,
        json={"pdv_id": lieux["pdv"], "entrepot_id": lieux["a"], "quantite": quantite, "commentaire": "Appel du DA"},
    )
    assert r.status_code == 201, r.text
    return r.json()


def scanner(client, entetes, commande_id, numero):
    return client.post(f"/api/commandes/{commande_id}/scans", headers=entetes, json={"numero": numero})


def etats():
    with SessionLocal() as db:
        return {d.numero: d.etat for d in db.scalars(select(Decodeur))}


def test_parcours_complet(client, logi, scan, lieux):
    commande = commander(client, logi, lieux)
    assert (commande["statut"], commande["quantite"], commande["scannes"]) == ("A_PREPARER", 2, 0)
    assert commande["pdv"]["nom"] == "PDV CENT" and commande["cree_par"] == "Logi"

    # Le gestionnaire d'entrepôt voit la commande et scanne.
    assert [c["id"] for c in client.get("/api/commandes", headers=scan).json()] == [commande["id"]]
    assert client.post(f"/api/commandes/{commande['id']}/envoyer", headers=scan).json()["detail"]["code"] == "COMMANDE_INCOMPLETE"
    assert scanner(client, scan, commande["id"], N[0]).status_code == 200
    r = scanner(client, scan, commande["id"], f" {N[1][:4]} {N[1][4:]} ")
    assert r.status_code == 200 and r.json()["scannes"] == 2
    assert [d["scanne_par"] for d in r.json()["decodeurs"]] == ["Scan", "Scan"]
    assert etats()[N[0]] == "RESERVE"
    entrepot = client.get(f"/api/entrepots/{lieux['a']}", headers=logi).json()
    assert (entrepot["en_stock"], entrepot["reserves"]) == (2, 2)

    r = client.post(f"/api/commandes/{commande['id']}/envoyer", headers=scan)
    assert (r.json()["statut"], r.json()["prepare_par"]) == ("PREPAREE", "Scan")
    # Une fois envoyée, plus de scan ; et seul la logistique valide.
    assert scanner(client, scan, commande["id"], N[2]).json()["detail"]["code"] == "STATUT_INCOMPATIBLE"
    assert client.post(f"/api/commandes/{commande['id']}/valider", headers=scan).status_code == 403

    r = client.post(f"/api/commandes/{commande['id']}/valider", headers=logi)
    assert (r.json()["statut"], r.json()["cloture_par"]) == ("VALIDEE", "Logi")
    assert etats() == {N[0]: "CHEZ_PDV", N[1]: "CHEZ_PDV"}

    pdv = client.get("/api/points-de-vente", headers=logi).json()[0]
    assert (pdv["stock"], pdv["vendus"]) == (2, 0)
    entrepot = client.get(f"/api/entrepots/{lieux['a']}", headers=logi).json()
    assert (entrepot["en_stock"], entrepot["reserves"]) == (2, 0)
    with SessionLocal() as db:
        transferts = db.scalars(select(MouvementStock).where(MouvementStock.type == "TRANSFERT")).all()
        assert len(transferts) == 2 and transferts[0].commentaire == f"Commande n° {commande['id']}"
    sortie = client.get(f"/api/entrepots/{lieux['a']}/mouvements", headers=logi).json()[0]
    assert (sortie["type"], sortie["quantite"], sortie["commande_id"]) == ("SORTIE", -2, commande["id"])
    assert client.get("/api/commandes", headers=logi).json() == []
    assert len(client.get("/api/commandes", headers=logi, params={"ouvertes": False}).json()) == 1
    assert client.post(f"/api/commandes/{commande['id']}/valider", headers=logi).status_code == 409


def test_scans_refuses(client, logi, scan, lieux):
    c1 = commander(client, logi, lieux, quantite=1)
    c2 = commander(client, logi, lieux, quantite=2)

    def code(reponse):
        return reponse.status_code, reponse.json()["detail"]["code"]

    assert code(scanner(client, scan, c2["id"], "2,44101E+13")) == (400, "NUMERO_INVALIDE")
    # Un numéro jamais vu est accepté : c'est le scan qui l'enregistre.
    assert scanner(client, scan, c2["id"], N[0]).status_code == 200
    assert code(scanner(client, scan, c2["id"], N[0])) == (409, "DEJA_SCANNE")
    r = scanner(client, scan, c1["id"], N[0])
    assert code(r) == (409, "DECODEUR_RESERVE") and f"n° {c2['id']}" in r.json()["detail"]["message"]

    assert scanner(client, scan, c1["id"], N[1]).status_code == 200
    assert code(scanner(client, scan, c1["id"], N[2])) == (409, "COMMANDE_COMPLETE")
    # Un décodeur encore en entrepôt ne se retire pas à l'unité.
    with SessionLocal() as db:
        reserve = db.scalar(select(Decodeur.id).where(Decodeur.numero == N[0]))
    r = client.post(f"/api/decodeurs/{reserve}/retirer", headers=logi, json={"motif": "test"})
    assert r.json()["detail"]["code"] == "RETRAIT_IMPOSSIBLE"


def test_un_decodeur_deja_livre_ou_vendu_ne_se_rescanne_pas(client, logi, scan, lieux):
    from tests.test_rapports import importer, rapport, recrue

    c = commander(client, logi, lieux, quantite=2)
    for numero in N[:2]:
        scanner(client, scan, c["id"], numero)
    client.post(f"/api/commandes/{c['id']}/envoyer", headers=scan)
    client.post(f"/api/commandes/{c['id']}/valider", headers=logi)
    importer(client, logi, rapport(recrue("100", "PDV CENT", "9001", N[1])))

    suivante = commander(client, logi, lieux, quantite=2)
    r = scanner(client, scan, suivante["id"], N[0])
    assert r.json()["detail"]["code"] == "DECODEUR_INDISPONIBLE" and "PDV CENT" in r.json()["detail"]["message"]
    r = scanner(client, scan, suivante["id"], N[1])
    assert r.json()["detail"]["code"] == "DECODEUR_INDISPONIBLE" and "vendu" in r.json()["detail"]["message"]


def test_on_ne_scanne_pas_plus_que_le_stock(client, logi, scan, lieux):
    """L'entrepôt B n'a qu'un décodeur : le deuxième scan est refusé, même sur deux commandes."""
    corps = {"pdv_id": lieux["pdv"], "entrepot_id": lieux["b"], "quantite": 2}
    c1 = client.post("/api/commandes", headers=logi, json=corps).json()
    c2 = client.post("/api/commandes", headers=logi, json=corps).json()
    assert scanner(client, scan, c1["id"], N[0]).status_code == 200
    for commande in (c1, c2):
        r = scanner(client, scan, commande["id"], N[1])
        assert (r.status_code, r.json()["detail"]["code"]) == (409, "STOCK_INSUFFISANT")
        assert "Entrepôt B" in r.json()["detail"]["message"]
    entrepot = client.get(f"/api/entrepots/{lieux['b']}", headers=logi).json()
    assert (entrepot["en_stock"], entrepot["reserves"]) == (0, 1)
    # Les décodeurs réservés ne peuvent pas être retirés du stock.
    r = client.post(f"/api/entrepots/{lieux['b']}/retraits", headers=logi, json={"quantite": 1, "motif": "Perdu"})
    assert r.json()["detail"]["code"] == "STOCK_INSUFFISANT"
    # Une nouvelle livraison débloque le scan.
    client.post(f"/api/entrepots/{lieux['b']}/entrees", headers=logi, json={"quantite": 1})
    assert scanner(client, scan, c1["id"], N[1]).status_code == 200


def test_retirer_un_scan(client, logi, scan, lieux):
    commande = commander(client, logi, lieux)
    detail = scanner(client, scan, commande["id"], N[0]).json()
    r = client.delete(f"/api/commandes/{commande['id']}/scans/{detail['decodeurs'][0]['id']}", headers=scan)
    assert r.status_code == 200 and r.json()["scannes"] == 0
    # Le numéro est oublié et le décodeur redevient disponible.
    assert etats() == {}
    entrepot = client.get(f"/api/entrepots/{lieux['a']}", headers=logi).json()
    assert (entrepot["en_stock"], entrepot["reserves"]) == (4, 0)
    assert client.delete(f"/api/commandes/{commande['id']}/scans/9999", headers=scan).status_code == 404


def test_rejet_et_annulation_liberent_les_decodeurs(client, logi, scan, lieux):
    prete = commander(client, logi, lieux, quantite=1)
    scanner(client, scan, prete["id"], N[0])
    client.post(f"/api/commandes/{prete['id']}/envoyer", headers=scan)
    en_cours = commander(client, logi, lieux, quantite=2)
    scanner(client, scan, en_cours["id"], N[1])
    entrepot = client.get(f"/api/entrepots/{lieux['a']}", headers=logi).json()
    assert (entrepot["en_stock"], entrepot["reserves"]) == (2, 2)

    assert client.post(f"/api/commandes/{prete['id']}/annuler", headers=scan, json={"motif": "non"}).status_code == 403
    assert client.post(f"/api/commandes/{prete['id']}/annuler", headers=logi, json={"motif": " "}).status_code == 422
    r = client.post(f"/api/commandes/{prete['id']}/annuler", headers=logi, json={"motif": "Mauvais point de vente"})
    assert (r.json()["statut"], r.json()["motif"]) == ("REJETEE", "Mauvais point de vente")
    r = client.post(f"/api/commandes/{en_cours['id']}/annuler", headers=logi, json={"motif": "Le DA a renoncé"})
    assert r.json()["statut"] == "ANNULEE"

    assert etats() == {}
    entrepot = client.get(f"/api/entrepots/{lieux['a']}", headers=logi).json()
    assert (entrepot["en_stock"], entrepot["reserves"]) == (4, 0)
    # Les décodeurs libérés peuvent servir à une autre commande.
    suivante = commander(client, logi, lieux, quantite=1)
    assert scanner(client, scan, suivante["id"], N[0]).status_code == 200


def test_creation_controlee(client, logi, scan, lieux):
    corps = {"pdv_id": lieux["pdv"], "entrepot_id": lieux["a"], "quantite": 2}
    assert client.post("/api/commandes", headers=scan, json=corps).status_code == 403
    assert client.post("/api/commandes", headers=logi, json={**corps, "quantite": 0}).status_code == 422
    assert client.post("/api/commandes", headers=logi, json={**corps, "pdv_id": 9999}).json()["detail"]["code"] == "PDV_INDISPONIBLE"
    client.patch(f"/api/points-de-vente/{lieux['pdv']}", headers=logi, json={"actif": False})
    assert client.post("/api/commandes", headers=logi, json=corps).json()["detail"]["code"] == "PDV_INDISPONIBLE"
    assert client.get("/api/commandes/9999", headers=scan).status_code == 404
    assert client.get("/api/commandes").status_code == 401


def test_de_l_entrepot_a_la_vente(client, logi, scan, lieux):
    """Le cycle entier : entrée en quantité, commande, scan, transfert, puis le rapport Canal+ qui constate la vente."""
    from tests.test_rapports import importer, rapport, recrue

    commande = commander(client, logi, lieux, quantite=1)
    scanner(client, scan, commande["id"], N[0])
    client.post(f"/api/commandes/{commande['id']}/envoyer", headers=scan)
    client.post(f"/api/commandes/{commande['id']}/valider", headers=logi)

    bilan = importer(client, logi, rapport(recrue("100", "PDV CENT", "9001", N[0])))
    assert (bilan["recrutements"], bilan["rapproches"], bilan["ecarts"]) == (1, 1, {})
    pdv = client.get("/api/points-de-vente", headers=logi).json()[0]
    assert (pdv["stock"], pdv["vendus"]) == (0, 1)

    with SessionLocal() as db:
        vendu = db.scalar(select(Decodeur.id).where(Decodeur.numero == N[0]))
    historique = client.get(f"/api/decodeurs/{vendu}/mouvements", headers=logi).json()
    assert [m["type"] for m in historique] == ["VENTE", "TRANSFERT"]


def test_retrait_d_un_decodeur_chez_un_point_de_vente(client, logi, scan, lieux):
    c = commander(client, logi, lieux, quantite=1)
    scanner(client, scan, c["id"], N[0])
    client.post(f"/api/commandes/{c['id']}/envoyer", headers=scan)
    client.post(f"/api/commandes/{c['id']}/valider", headers=logi)
    with SessionLocal() as db:
        livre = db.scalar(select(Decodeur.id).where(Decodeur.numero == N[0]))
    r = client.post(f"/api/decodeurs/{livre}/retirer", headers=logi, json={"motif": "Cassé chez le DA"})
    assert r.status_code == 200 and r.json()["etat"] == "RETIRE"
    pdv = client.get("/api/points-de-vente", headers=logi).json()[0]
    assert (pdv["stock"], pdv["vendus"]) == (0, 0)
    # Un décodeur retiré ne revient pas par un scan.
    suivante = commander(client, logi, lieux, quantite=1)
    assert scanner(client, scan, suivante["id"], N[0]).json()["detail"]["code"] == "DECODEUR_INDISPONIBLE"


def test_liste_et_export_des_decodeurs_transferes(client, logi, scan, lieux):
    from datetime import date, timedelta

    autre = client.post("/api/points-de-vente", headers=logi, json={"numero": "200", "nom": "PDV DEUX CENTS"}).json()
    livree = commander(client, logi, lieux, quantite=2)
    for numero in N[:2]:
        scanner(client, scan, livree["id"], numero)
    client.post(f"/api/commandes/{livree['id']}/envoyer", headers=scan)
    client.post(f"/api/commandes/{livree['id']}/valider", headers=logi)
    seconde = client.post(
        "/api/commandes", headers=logi, json={"pdv_id": autre["id"], "entrepot_id": lieux["a"], "quantite": 1}
    ).json()
    scanner(client, scan, seconde["id"], N[2])
    client.post(f"/api/commandes/{seconde['id']}/envoyer", headers=scan)
    client.post(f"/api/commandes/{seconde['id']}/valider", headers=logi)
    # Scanné mais pas encore validé : ne fait pas partie des décodeurs transférés.
    en_cours = commander(client, logi, lieux, quantite=1)
    scanner(client, scan, en_cours["id"], N[3])

    def liste(**params):
        r = client.get("/api/decodeurs", headers=logi, params={"transferes": True, **params})
        assert r.status_code == 200, r.text
        return r.json()

    page = liste()
    assert page["total"] == 3
    assert {(d["numero"], d["pdv"]["nom"], d["commande_id"]) for d in page["elements"]} == {
        (N[0], "PDV CENT", livree["id"]),
        (N[1], "PDV CENT", livree["id"]),
        (N[2], "PDV DEUX CENTS", seconde["id"]),
    }
    assert all(d["transfere_le"] for d in page["elements"])
    assert liste(pdv_id=autre["id"])["total"] == 1
    assert liste(recherche=N[1][-4:])["total"] == 1
    aujourd_hui = date.today()
    assert liste(du=aujourd_hui.isoformat(), au=aujourd_hui.isoformat())["total"] == 3
    assert liste(du=(aujourd_hui + timedelta(days=1)).isoformat())["total"] == 0
    assert liste(au=(aujourd_hui - timedelta(days=1)).isoformat())["total"] == 0
    assert client.get("/api/decodeurs", headers=logi).json()["total"] == 4

    r = client.get("/api/exports/decodeurs.txt", headers=logi, params={"transferes": True})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    assert ".txt" in r.headers["content-disposition"]
    assert r.text == f"{N[0]}\r\n{N[1]}\r\n{N[2]}\r\n"
    r = client.get("/api/exports/decodeurs.txt", headers=logi, params={"transferes": True, "pdv_id": autre["id"]})
    assert r.text == f"{N[2]}\r\n"
    # Le fichier porte le nom du point de vente, le nombre de décodeurs et la date.
    assert f'filename="PDV-DEUX-CENTS-1-{aujourd_hui.isoformat()}.txt"' in r.headers["content-disposition"]
    r = client.get("/api/exports/decodeurs.txt", headers=logi, params={"transferes": True})
    assert f'filename="decodeurs-3-{aujourd_hui.isoformat()}.txt"' in r.headers["content-disposition"]
    assert client.get("/api/exports/decodeurs.txt", headers=scan).status_code == 403
    assert client.get("/api/exports/decodeurs.txt").status_code == 401


def test_confirmer_le_parametrage_classe_les_decodeurs_a_part(client, logi, scan, lieux):
    def livrer(numeros):
        c = commander(client, logi, lieux, quantite=len(numeros))
        for numero in numeros:
            scanner(client, scan, c["id"], numero)
        client.post(f"/api/commandes/{c['id']}/envoyer", headers=scan)
        assert client.post(f"/api/commandes/{c['id']}/valider", headers=logi).status_code == 200

    def total(**params):
        return client.get("/api/decodeurs", headers=logi, params={"transferes": True, **params}).json()["total"]

    def txt(**params):
        return client.get("/api/exports/decodeurs.txt", headers=logi, params={"transferes": True, **params}).text

    livrer(N[:2])
    assert (total(parametres=False), total(parametres=True)) == (2, 0)

    # Une commande validée entre l'export et la confirmation : rien n'est classé.
    livrer(N[2:3])
    r = client.post("/api/decodeurs/parametrage", headers=logi, params={"attendus": 2})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "LISTE_MODIFIEE"
    assert total(parametres=False) == 3

    assert client.post("/api/decodeurs/parametrage", headers=scan, params={"attendus": 3}).status_code == 403
    r = client.post("/api/decodeurs/parametrage", headers=logi, params={"attendus": 3})
    assert r.status_code == 200 and r.json() == {"nombre": 3}
    assert (total(parametres=False), total(parametres=True), total()) == (0, 3, 3)
    page = client.get("/api/decodeurs", headers=logi, params={"transferes": True, "parametres": True}).json()
    assert all(d["parametre_le"] for d in page["elements"])
    assert txt(parametres=False) == "" and txt(parametres=True) == f"{N[0]}\r\n{N[1]}\r\n{N[2]}\r\n"

    # Les suivants forment une nouvelle liste, sans ceux qui sont déjà classés.
    livrer(N[3:4])
    assert txt(parametres=False) == f"{N[3]}\r\n"
    assert client.post("/api/decodeurs/parametrage", headers=logi, params={"attendus": 1}).json() == {"nombre": 1}


def test_remettre_un_decodeur_a_parametrer(client, logi, scan, lieux):
    c = commander(client, logi, lieux, quantite=2)
    for numero in N[:2]:
        scanner(client, scan, c["id"], numero)
    client.post(f"/api/commandes/{c['id']}/envoyer", headers=scan)
    client.post(f"/api/commandes/{c['id']}/valider", headers=logi)
    client.post("/api/decodeurs/parametrage", headers=logi, params={"attendus": 2})
    classes = client.get("/api/decodeurs", headers=logi, params={"transferes": True, "parametres": True}).json()["elements"]
    cible = next(d for d in classes if d["numero"] == N[0])

    assert client.post(f"/api/decodeurs/{cible['id']}/a-parametrer", headers=scan).status_code == 403
    r = client.post(f"/api/decodeurs/{cible['id']}/a-parametrer", headers=logi)
    assert r.status_code == 200 and r.json()["parametre_le"] is None and r.json()["commande_id"] == c["id"]
    assert client.post(f"/api/decodeurs/{cible['id']}/a-parametrer", headers=logi).json()["detail"]["code"] == "DEJA_A_PARAMETRER"
    r = client.get("/api/exports/decodeurs.txt", headers=logi, params={"transferes": True, "parametres": False})
    assert r.text == f"{N[0]}\r\n"
    assert client.post("/api/decodeurs/999999/a-parametrer", headers=logi).status_code == 404


def test_lecture_des_numeros_sur_une_photo(client, scan):
    import io
    import shutil

    from PIL import Image, ImageDraw, ImageFont

    def envoyer(contenu, nom="photo.png"):
        return client.post("/api/commandes/lecture-photo", headers=scan, files={"fichier": (nom, contenu, "image/png")})

    assert client.post("/api/commandes/lecture-photo", files={"fichier": ("p.png", b"x", "image/png")}).status_code == 401
    if shutil.which("tesseract") is None:
        # Sans Tesseract (poste de développement, CI) : refus propre, jamais d'erreur 500.
        assert envoyer(b"pas une image").json()["detail"]["code"] == "LECTURE_INDISPONIBLE"
        pytest.skip("Tesseract absent : la lecture elle-même est vérifiée dans l'image Docker")
    assert envoyer(b"pas une image").json()["detail"]["code"] == "PHOTO_ILLISIBLE"

    # Un message comme ceux que les points de vente envoient : du texte autour, cinq numéros au milieu.
    numeros = ["24520093045357", "24520093045963", "24520093050106", "24520093048488", "24520093045256"]
    image = Image.new("RGB", (1000, 900), "#d9dde3")
    dessin = ImageDraw.Draw(image)
    police = ImageFont.load_default(size=64)
    dessin.text((60, 30), "Kits reserves = 9", fill="#222", font=police)
    for i, numero in enumerate(numeros):
        dessin.text((60, 140 + 100 * i), numero, fill="#111", font=police)
    dessin.text((60, 660), "Wora dist 622 00 11 22", fill="#222", font=police)
    tampon = io.BytesIO()
    image.save(tampon, "PNG")
    r = envoyer(tampon.getvalue())
    assert r.status_code == 200, r.text
    assert [n["numero"] for n in r.json()] == numeros


def test_corriger_le_numero_d_un_decodeur(client, logi, scan, lieux):
    c = commander(client, logi, lieux, quantite=2)
    for numero in N[:2]:
        scanner(client, scan, c["id"], numero)
    client.post(f"/api/commandes/{c['id']}/envoyer", headers=scan)
    client.post(f"/api/commandes/{c['id']}/valider", headers=logi)
    client.post("/api/decodeurs/parametrage", headers=logi, params={"attendus": 2})
    liste = client.get("/api/decodeurs", headers=logi, params={"transferes": True}).json()["elements"]
    cible = next(d for d in liste if d["numero"] == N[0])
    url = f"/api/decodeurs/{cible['id']}"

    assert client.patch(url, headers=scan, json={"numero": N[4]}).status_code == 403
    assert client.patch(url, headers=logi, json={"numero": "12"}).json()["detail"]["code"] == "NUMERO_INVALIDE"
    assert client.patch(url, headers=logi, json={"numero": N[0]}).json()["detail"]["code"] == "NUMERO_INCHANGE"
    assert client.patch(url, headers=logi, json={"numero": N[1]}).json()["detail"]["code"] == "NUMERO_DEJA_UTILISE"

    r = client.patch(url, headers=logi, json={"numero": f" {N[4][:7]} {N[4][7:]} "})
    assert r.status_code == 200, r.text
    # Le bon numéro repasse par la liste à paramétrer ; point de vente et commande ne changent pas.
    assert (r.json()["numero"], r.json()["parametre_le"], r.json()["commande_id"]) == (N[4], None, c["id"])
    assert r.json()["pdv"] == cible["pdv"]
    txt = client.get("/api/exports/decodeurs.txt", headers=logi, params={"transferes": True, "parametres": False}).text
    assert txt == f"{N[4]}\r\n"
    historique = client.get(f"{url}/mouvements", headers=logi).json()
    assert historique[0]["type"] == "CORRECTION" and N[0] in historique[0]["commentaire"]
    # L'ancien numéro est libre : il peut être scanné de nouveau.
    autre = commander(client, logi, lieux, quantite=1)
    assert scanner(client, scan, autre["id"], N[0]).json()["scannes"] == 1
