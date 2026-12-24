"""Exports Excel. Les numéros sont écrits comme du texte : Excel ne peut donc pas les tronquer."""

import io
import re
from datetime import date, datetime, timedelta

from fastapi import APIRouter
from fastapi.responses import Response
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy import case, func, select
from sqlalchemy.orm import aliased

from app.deps import Db, Gestionnaire, Lecteur, Pilote
from app.fichiers import sans_accents
from app.schemas import TypeDecodeur
from app.models import Decodeur, Entrepot, EtatDecodeur, ImportRapport, PointDeVente, Recrutement
from app.routers.decodeurs import requete_decodeurs
from app.routers.mensuel import COLONNES, objectifs_par_pdv, premier_du_mois, rapport_mensuel
from app.routers.tableau import activite_par_pdv
from app.stock_pdv import StockPdv, stocks_pdv

router = APIRouter(prefix="/api/exports", tags=["exports"])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
LIBELLE_TYPE = {"SAT": "Satellite", "TNT": "TNT", "NU": "Nu"}
LIBELLE_ETAT = {
    "RESERVE": "Réservé en entrepôt",
    "CHEZ_PDV": "Chez un point de vente",
    "VENDU": "Vendu",
    "RETIRE": "Retiré",
}
LIBELLE_ECART = {
    "CARTE_INCONNUE": "Décodeur jamais enregistré",
    "PDV_DIFFERENT": "Vendu par un autre point de vente",
    "PDV_INCONNU": "Point de vente absent de la liste",
    "ENCORE_EN_ENTREPOT": "Vendu mais encore en entrepôt",
    "DEJA_VENDU": "Déjà vendu auparavant",
    "RETIRE": "Vendu mais retiré du stock",
}


def _texte(valeur):
    """Une cellule qui commencerait par = + - @ serait lue comme une formule par Excel : on la neutralise."""
    if isinstance(valeur, str) and valeur[:1] in ("=", "+", "-", "@"):
        return "'" + valeur
    if isinstance(valeur, datetime):
        return valeur.replace(tzinfo=None)
    return valeur


def _classeur(nom: str, titre: str, entetes: list[str], lignes: list[list]) -> Response:
    classeur = Workbook()
    feuille = classeur.active
    feuille.title = titre[:31]
    feuille.append(entetes)
    for cellule in feuille[1]:
        cellule.font = Font(bold=True)
    for ligne in lignes:
        feuille.append([_texte(v) for v in ligne])
    feuille.freeze_panes = "A2"
    for index, entete in enumerate(entetes):
        largeur = max([len(entete), *(len(str(l[index])) for l in lignes[:200] if l[index] is not None)], default=10)
        feuille.column_dimensions[feuille.cell(row=1, column=index + 1).column_letter].width = min(largeur + 2, 50)
    tampon = io.BytesIO()
    classeur.save(tampon)
    return Response(
        tampon.getvalue(),
        media_type=XLSX,
        headers={"Content-Disposition": f'attachment; filename="{nom}_{date.today().isoformat()}.xlsx"'},
    )


@router.get("/stock-pdv")
def stock_pdv(db: Db, _: Pilote) -> Response:
    stocks = stocks_pdv(db)
    pdvs = db.scalars(select(PointDeVente).order_by(func.lower(PointDeVente.nom)))
    return _classeur(
        "stock_points_de_vente",
        "Stock par point de vente",
        ["Numéro", "Point de vente", "Localité", "Actif", "Stock", "dont satellite", "dont TNT", "dont nus", "dont sans numéro", "Vendus", "Stock de départ", "Situation du"],
        [
            [
                p.numero,
                p.nom,
                p.localite,
                "Oui" if p.actif else "Non",
                stocks.get(p.id, StockPdv()).stock,
                stocks.get(p.id, StockPdv()).stock - stocks.get(p.id, StockPdv()).tnt - stocks.get(p.id, StockPdv()).nu,
                stocks.get(p.id, StockPdv()).tnt,
                stocks.get(p.id, StockPdv()).nu,
                stocks.get(p.id, StockPdv()).sans_numero,
                stocks.get(p.id, StockPdv()).vendus,
                p.stock_depart,
                p.stock_depart_le,
            ]
            for p in pdvs
        ],
    )


@router.get("/decodeurs")
def decodeurs(
    db: Db,
    _: Gestionnaire,
    etat: EtatDecodeur | None = None,
    entrepot_id: int | None = None,
    pdv_id: int | None = None,
    recherche: str | None = None,
    transferes: bool = False,
    du: date | None = None,
    au: date | None = None,
    parametres: bool | None = None,
    type: TypeDecodeur | None = None,
) -> Response:
    requete = requete_decodeurs(entrepot_id, pdv_id, etat, recherche, transferes, du, au, parametres, type)
    lignes = db.execute(requete.order_by(Decodeur.id).limit(200_000))
    return _classeur(
        "decodeurs",
        "Décodeurs",
        ["Numéro", "N° de carte", "Type", "État", "Entrepôt", "N° point de vente", "Point de vente", "Commande n°", "Transféré le", "Paramétré le"],
        [
            [d.numero, d.numero_carte, LIBELLE_TYPE.get(d.type, d.type), LIBELLE_ETAT.get(d.etat, d.etat), entrepot, p.numero if p else None, p.nom if p else None, commande, le, d.parametre_le]
            for d, entrepot, p, commande, le in lignes
        ],
    )


@router.get("/decodeurs.txt")
def decodeurs_txt(
    db: Db,
    _: Gestionnaire,
    etat: EtatDecodeur | None = None,
    entrepot_id: int | None = None,
    pdv_id: int | None = None,
    recherche: str | None = None,
    transferes: bool = False,
    du: date | None = None,
    au: date | None = None,
    parametres: bool | None = None,
    type: TypeDecodeur | None = None,
) -> Response:
    """Fichier texte : un numéro de décodeur par ligne, rien d'autre."""
    requete = requete_decodeurs(entrepot_id, pdv_id, etat, recherche, transferes, du, au, parametres, type)
    numeros = [d.numero for d, *_ in db.execute(requete.order_by(Decodeur.id).limit(200_000))]
    # Nom du fichier : point de vente choisi, nombre de décodeurs, date. Sans point de vente : « decodeurs ».
    pdv = db.get(PointDeVente, pdv_id) if pdv_id is not None else None
    nom = re.sub(r"[^A-Za-z0-9]+", "-", sans_accents(pdv.nom)).strip("-") if pdv else ""
    return Response(
        "".join(f"{n}\r\n" for n in numeros),
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{nom or "decodeurs"}-{len(numeros)}-{date.today().isoformat()}.txt"'
        },
    )


@router.get("/ecarts")
def ecarts(db: Db, _: Lecteur, traites: bool = False) -> Response:
    detenteur = aliased(PointDeVente)
    filtre = Recrutement.traite_le.is_not(None) if traites else Recrutement.traite_le.is_(None)
    lignes = db.execute(
        select(Recrutement, ImportRapport.date_debut, detenteur.nom)
        .join(ImportRapport, ImportRapport.id == Recrutement.import_id)
        .outerjoin(Decodeur, Decodeur.id == Recrutement.decodeur_id)
        .outerjoin(detenteur, detenteur.id == Decodeur.pdv_id)
        .where(ImportRapport.statut == "ACTIF", Recrutement.ecart.is_not(None), filtre)
        .order_by(ImportRapport.date_debut.desc(), Recrutement.numdist, Recrutement.id)
    )
    return _classeur(
        "ecarts_traites" if traites else "ecarts_a_traiter",
        "Écarts",
        ["Rapport du", "N° point de vente", "Point de vente", "N° abonné", "N° de carte", "Décodeur", "Écart", "Détenu par", "Explication"],
        [
            [jour, r.numdist, r.nomdist, r.numabo, r.numcarte, r.article, LIBELLE_ECART.get(r.ecart, r.ecart), nom, r.note]
            for r, jour, nom in lignes
        ],
    )


@router.get("/activite")
def activite(db: Db, _: Lecteur, debut: date | None = None, fin: date | None = None) -> Response:
    fin = fin or date.today()
    debut = debut or fin - timedelta(days=30)
    return _classeur(
        f"activite_{debut.isoformat()}",
        "Activité par point de vente",
        ["N° point de vente", "Point de vente", "Recrutements", "Recrutements TNT", "Réabonnements", "Réabonnements TNT",
         "Modifications", "Prestations", "Échanges", "Montant TTC (GNF)"],
        [
            [a.numdist, a.nom, a.recrutements, a.recrutements_tnt, a.reabonnements, a.reabonnements_tnt,
             a.modifications, a.prestations, a.echanges, a.montant_ttc]
            for a in activite_par_pdv(db, debut, fin)
        ],
    )


@router.get("/objectifs-pdv")
def objectifs_pdv(mois: str, db: Db, _: Lecteur) -> Response:
    """Les objectifs du mois par point de vente, comme dans le classeur « calcul objectif »."""
    o = objectifs_par_pdv(db, premier_du_mois(mois))
    return _classeur(
        f"objectifs_pdv_{mois}",
        "Objectifs par point de vente",
        ["N° point de vente", "Point de vente", "Localité",
         *(f"{mesure} {volet} {colonne}" for volet in ("sat", "TNT") for mesure in ("Recrut.", "Réabo.")
           for colonne in ("mois passé", "objectif calculé", "objectif retenu", "réalisé")),
         "Motif de l'ajustement", "Ajusté par", "À revoir"],
        [
            [l.numdist, l.nom, l.localite,
             *(valeur for v in (l.satellite, l.tnt) for valeur in (
                 v.reference_recrut, v.calcule_recrut, v.objectif_recrut, v.realise_recrut,
                 v.reference_reabo, v.calcule_reabo, v.objectif_reabo, v.realise_reabo)),
             l.ajustement.motif if l.ajustement else None,
             l.ajustement.par if l.ajustement else None,
             ", ".join(sorted({LIBELLE_SIGNAL[s.code] for v in (l.satellite, l.tnt) for s in v.signaux})) or None]
            for l in o.points_de_vente
        ],
    )


LIBELLE_SIGNAL = {
    "TROP_BAS": "Objectif trop bas",
    "SANS_OBJECTIF": "Sans objectif mais actif",
    "TROP_HAUT": "Objectif trop haut",
    "REFERENCE_INHABITUELLE": "Mois de référence inhabituel",
}

ENTETES_MENSUEL = ["ech dec", "recrut sat", "reabo sat", "recrut tnt", "reabo tnt", "recrut vad", "recrut vad tnt", "reabo vad"]


@router.get("/suivi-mensuel")
def suivi_mensuel(mois: str, db: Db, _: Lecteur) -> Response:
    """Le tableau mensuel tel qu'il est tenu à la main : objectif, une ligne par jour, réalisé, reste, pourcentage."""
    rapport = rapport_mensuel(db, premier_du_mois(mois))
    valeurs = lambda chiffres: [getattr(chiffres, c) for c in COLONNES]  # noqa: E731
    classeur = Workbook()
    feuille = classeur.active
    feuille.title = f"Suivi {mois}"
    feuille.append(["DÉSIGNATION", *ENTETES_MENSUEL])
    feuille.append(["OBJECTIF", *valeurs(rapport.objectifs)])
    for jour in rapport.jours:
        libelle = f"LE {jour.jour.strftime('%d %m %Y')}"
        feuille.append([libelle, *valeurs(jour.chiffres)] if jour.chiffres else [libelle, "rapport non importé"])
    feuille.append([])
    feuille.append(["RÉALISÉ", *valeurs(rapport.realise)])
    feuille.append(["RESTE À RÉALISER", *valeurs(rapport.reste)])
    feuille.append(["% DE L'OBJECTIF", *(f"{rapport.pourcentage[c]} %" if c in rapport.pourcentage else None for c in COLONNES)])

    gras = Font(bold=True)
    for cellule in feuille[1]:
        cellule.font = gras
        cellule.fill = PatternFill("solid", fgColor="E2EFDA")
        cellule.alignment = Alignment(wrap_text=True, vertical="center")
    for cellule in feuille[2]:
        cellule.font = gras
        cellule.fill = PatternFill("solid", fgColor="BDD7EE")
    for decalage, couleur in ((2, "FFF2CC"), (1, None), (0, None)):
        for cellule in feuille[feuille.max_row - decalage]:
            cellule.font = gras
            if couleur:
                cellule.fill = PatternFill("solid", fgColor=couleur)
    feuille.freeze_panes = "B3"
    feuille.column_dimensions["A"].width = 22
    for lettre in "BCDEFGHI":
        feuille.column_dimensions[lettre].width = 13
    tampon = io.BytesIO()
    classeur.save(tampon)
    return Response(
        tampon.getvalue(),
        media_type=XLSX,
        headers={"Content-Disposition": f'attachment; filename="suivi_mensuel_{mois}.xlsx"'},
    )
