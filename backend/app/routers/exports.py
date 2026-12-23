"""Exports Excel. Les numéros sont écrits comme du texte : Excel ne peut donc pas les tronquer."""

import io
import re
from datetime import date, datetime, timedelta

from fastapi import APIRouter
from fastapi.responses import Response
from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy import case, func, select
from sqlalchemy.orm import aliased

from app.deps import Db, Gestionnaire
from app.fichiers import sans_accents
from app.models import Decodeur, Entrepot, EtatDecodeur, ImportRapport, PointDeVente, Recrutement
from app.routers.decodeurs import requete_decodeurs
from app.routers import objectifs as objectifs_
from app.routers.tableau import activite_par_pdv

router = APIRouter(prefix="/api/exports", tags=["exports"])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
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
def stock_pdv(db: Db, _: Gestionnaire) -> Response:
    chez_pdv, vendu = EtatDecodeur.CHEZ_PDV.value, EtatDecodeur.VENDU.value
    lignes = db.execute(
        select(
            PointDeVente,
            func.coalesce(func.sum(case((Decodeur.etat == chez_pdv, 1), else_=0)), 0),
            func.coalesce(func.sum(case((Decodeur.etat == vendu, 1), else_=0)), 0),
        )
        .outerjoin(Decodeur, Decodeur.pdv_id == PointDeVente.id)
        .group_by(PointDeVente.id)
        .order_by(func.lower(PointDeVente.nom))
    )
    return _classeur(
        "stock_points_de_vente",
        "Stock par point de vente",
        ["Numéro", "Point de vente", "Localité", "Actif", "Stock", "Vendus"],
        [[p.numero, p.nom, p.localite, "Oui" if p.actif else "Non", int(s), int(v)] for p, s, v in lignes],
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
) -> Response:
    requete = requete_decodeurs(entrepot_id, pdv_id, etat, recherche, transferes, du, au)
    lignes = db.execute(requete.order_by(Decodeur.id).limit(200_000))
    return _classeur(
        "decodeurs",
        "Décodeurs",
        ["Numéro", "N° de carte", "État", "Entrepôt", "N° point de vente", "Point de vente", "Commande n°", "Transféré le"],
        [
            [d.numero, d.numero_carte, LIBELLE_ETAT.get(d.etat, d.etat), entrepot, p.numero if p else None, p.nom if p else None, commande, le]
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
) -> Response:
    """Fichier texte : un numéro de décodeur par ligne, rien d'autre."""
    requete = requete_decodeurs(entrepot_id, pdv_id, etat, recherche, transferes, du, au)
    numeros = [d.numero for d, *_ in db.execute(requete.order_by(Decodeur.id).limit(200_000))]
    return Response(
        "".join(f"{n}\r\n" for n in numeros),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="decodeurs_{date.today().isoformat()}.txt"'},
    )


@router.get("/objectifs/{campagne_id}")
def objectifs(campagne_id: int, db: Db, _: Gestionnaire) -> Response:
    campagne = objectifs_._campagne(db, campagne_id)
    lignes = objectifs_._lignes(db, campagne)
    return _classeur(
        "objectifs_" + (re.sub(r"[^a-z0-9]+", "-", sans_accents(campagne.nom).lower()).strip("-") or "campagne"),
        campagne.nom,
        ["N° point de vente", "Point de vente", "Localité", "Objectif", "Réalisé", "Reste à faire", "Atteint (%)"],
        [
            [
                l.numero,
                l.nom,
                l.localite,
                l.objectif,
                l.realise,
                max(l.objectif - l.realise, 0),
                round(100 * l.realise / l.objectif) if l.objectif else None,
            ]
            for l in lignes
        ],
    )


@router.get("/ecarts")
def ecarts(db: Db, _: Gestionnaire, traites: bool = False) -> Response:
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
def activite(db: Db, _: Gestionnaire, debut: date | None = None, fin: date | None = None) -> Response:
    fin = fin or date.today()
    debut = debut or fin - timedelta(days=30)
    return _classeur(
        f"activite_{debut.isoformat()}",
        "Activité par point de vente",
        ["N° point de vente", "Point de vente", "Recrutements", "Réabonnements", "Montant TTC (GNF)"],
        [
            [a.numdist, a.nom, a.recrutements, a.reabonnements, a.montant_ttc]
            for a in activite_par_pdv(db, debut, fin)
        ],
    )
