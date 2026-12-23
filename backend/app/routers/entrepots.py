"""Entrepôts. Leur stock est tenu en quantité : on saisit un nombre de décodeurs, pas leurs numéros.

Un décodeur n'est identifié qu'au scan d'une commande ; il reste compté dans l'entrepôt, comme réservé,
jusqu'à la validation qui l'envoie chez le point de vente.
"""

from fastapi import APIRouter
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.deps import Db, Gestionnaire, erreur, journaliser
from app.models import Decodeur, Entrepot, EtatDecodeur, MouvementEntrepot, Utilisateur
from app.types_decodeur import LIBELLE, TYPES
from app.schemas import (
    EntreeStock,
    EntrepotCreation,
    EntrepotLu,
    EntrepotModification,
    MouvementEntrepotLu,
    RetraitStock,
)

router = APIRouter(prefix="/api/entrepots", tags=["entrepôts"])

RESERVE = EtatDecodeur.RESERVE.value


def compteurs_par_type(db: Session) -> dict[int, dict[str, tuple[int, int]]]:
    """Par entrepôt et par type de décodeur : (disponibles, réservés pour une commande)."""
    presents = {
        (e, t): int(q)
        for e, t, q in db.execute(
            select(MouvementEntrepot.entrepot_id, MouvementEntrepot.type_decodeur, func.sum(MouvementEntrepot.quantite)).group_by(
                MouvementEntrepot.entrepot_id, MouvementEntrepot.type_decodeur
            )
        )
    }
    reserves = {
        (e, t): int(n)
        for e, t, n in db.execute(
            select(Decodeur.entrepot_id, Decodeur.type, func.count())
            .where(Decodeur.etat == RESERVE, Decodeur.entrepot_id.is_not(None))
            .group_by(Decodeur.entrepot_id, Decodeur.type)
        )
    }
    resultat: dict[int, dict[str, tuple[int, int]]] = {}
    for entrepot_id in {e for e, _ in presents.keys() | reserves.keys()}:
        resultat[entrepot_id] = {
            t: (presents.get((entrepot_id, t), 0) - reserves.get((entrepot_id, t), 0), reserves.get((entrepot_id, t), 0))
            for t in TYPES
        }
    return resultat


def compteurs(db: Session) -> dict[int, tuple[int, int]]:
    """Par entrepôt, tous types confondus : (décodeurs disponibles, décodeurs réservés pour une commande)."""
    return {
        e: (sum(d for d, _ in par_type.values()), sum(r for _, r in par_type.values()))
        for e, par_type in compteurs_par_type(db).items()
    }


def disponibles(db: Session, entrepot_id: int, type_decodeur: str | None = None) -> int:
    par_type = compteurs_par_type(db).get(entrepot_id, {})
    if type_decodeur is not None:
        return par_type.get(type_decodeur, (0, 0))[0]
    return sum(d for d, _ in par_type.values())


def _lu(entrepot: Entrepot, stocks: dict[int, dict[str, tuple[int, int]]]) -> EntrepotLu:
    par_type = stocks.get(entrepot.id, {})
    return EntrepotLu(
        id=entrepot.id,
        nom=entrepot.nom,
        localite=entrepot.localite,
        actif=entrepot.actif,
        en_stock=sum(d for d, _ in par_type.values()),
        reserves=sum(r for _, r in par_type.values()),
        par_type={t: {"en_stock": par_type.get(t, (0, 0))[0], "reserves": par_type.get(t, (0, 0))[1]} for t in TYPES},
    )


def _trouver(db: Session, entrepot_id: int) -> Entrepot:
    entrepot = db.get(Entrepot, entrepot_id, with_for_update=True)
    if entrepot is None:
        raise erreur(404, "ENTREPOT_INTROUVABLE", "Cet entrepôt n'existe pas.")
    return entrepot


def _nom_libre(db: Session, nom: str, sauf_id: int | None = None) -> None:
    requete = select(Entrepot.id).where(func.lower(Entrepot.nom) == nom.lower())
    if sauf_id is not None:
        requete = requete.where(Entrepot.id != sauf_id)
    if db.scalar(requete) is not None:
        raise erreur(409, "NOM_DEJA_UTILISE", f"Un entrepôt s'appelle déjà « {nom} ».")


@router.get("")
def lister(db: Db, _: Gestionnaire) -> list[EntrepotLu]:
    stocks = compteurs_par_type(db)
    entrepots = db.scalars(select(Entrepot).order_by(Entrepot.actif.desc(), Entrepot.nom))
    return [_lu(e, stocks) for e in entrepots]


@router.get("/{entrepot_id}")
def lire(entrepot_id: int, db: Db, _: Gestionnaire) -> EntrepotLu:
    entrepot = db.get(Entrepot, entrepot_id)
    if entrepot is None:
        raise erreur(404, "ENTREPOT_INTROUVABLE", "Cet entrepôt n'existe pas.")
    return _lu(entrepot, compteurs_par_type(db))


@router.post("", status_code=201)
def creer(donnees: EntrepotCreation, db: Db, acteur: Gestionnaire) -> EntrepotLu:
    _nom_libre(db, donnees.nom)
    entrepot = Entrepot(nom=donnees.nom, localite=donnees.localite)
    db.add(entrepot)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise erreur(409, "NOM_DEJA_UTILISE", f"Un entrepôt s'appelle déjà « {donnees.nom} ».")
    journaliser(db, acteur, "ENTREPOT_CREE", entrepot, {"nom": entrepot.nom})
    db.commit()
    return _lu(entrepot, {})


@router.patch("/{entrepot_id}")
def modifier(entrepot_id: int, donnees: EntrepotModification, db: Db, acteur: Gestionnaire) -> EntrepotLu:
    entrepot = _trouver(db, entrepot_id)
    champs = donnees.model_dump(exclude_unset=True)
    stocks = compteurs_par_type(db)

    if champs.get("nom") is not None and champs["nom"] != entrepot.nom:
        _nom_libre(db, champs["nom"], entrepot.id)
        entrepot.nom = champs["nom"]
    if "localite" in champs:
        entrepot.localite = champs["localite"]
    if champs.get("actif") is not None and champs["actif"] != entrepot.actif:
        if not champs["actif"] and sum(d + r for d, r in stocks.get(entrepot.id, {}).values()) > 0:
            raise erreur(
                409,
                "ENTREPOT_NON_VIDE",
                "Cet entrepôt contient encore des décodeurs : il ne peut pas être désactivé.",
            )
        entrepot.actif = champs["actif"]

    journaliser(db, acteur, "ENTREPOT_MODIFIE", entrepot, {k: v for k, v in champs.items()})
    db.commit()
    return _lu(entrepot, stocks)


@router.post("/{entrepot_id}/entrees")
def entrer_en_stock(entrepot_id: int, donnees: EntreeStock, db: Db, acteur: Gestionnaire) -> EntrepotLu:
    """Livraison reçue : ajoute une quantité de décodeurs au stock de l'entrepôt."""
    entrepot = _trouver(db, entrepot_id)
    if not entrepot.actif:
        raise erreur(409, "ENTREPOT_INACTIF", "Cet entrepôt est désactivé.")
    quantites = {t: q for t, q in donnees.par_type().items() if q > 0}
    if not quantites:
        raise erreur(422, "QUANTITE_MANQUANTE", "Saisissez la quantité d'au moins un type de décodeur.")
    for type_decodeur, quantite in quantites.items():
        db.add(
            MouvementEntrepot(
                entrepot_id=entrepot.id,
                type="ENTREE",
                type_decodeur=type_decodeur,
                quantite=quantite,
                acteur_id=acteur.id,
                commentaire=donnees.commentaire,
            )
        )
    journaliser(db, acteur, "STOCK_ENTREE", entrepot, {"decodeurs": sum(quantites.values()), "par_type": quantites})
    db.commit()
    return _lu(entrepot, compteurs_par_type(db))


@router.post("/{entrepot_id}/retraits")
def retirer_du_stock(entrepot_id: int, donnees: RetraitStock, db: Db, acteur: Gestionnaire) -> EntrepotLu:
    """Corrige le stock à la baisse. Les décodeurs réservés pour une commande ne peuvent pas être retirés."""
    entrepot = _trouver(db, entrepot_id)
    libres = disponibles(db, entrepot.id, donnees.type)
    if donnees.quantite > libres:
        raise erreur(
            409,
            "STOCK_INSUFFISANT",
            f"Cet entrepôt n'a que {libres} décodeur(s) {LIBELLE[donnees.type]} disponible(s) : "
            f"impossible d'en retirer {donnees.quantite}.",
        )
    db.add(
        MouvementEntrepot(
            entrepot_id=entrepot.id,
            type="RETRAIT",
            type_decodeur=donnees.type,
            quantite=-donnees.quantite,
            acteur_id=acteur.id,
            commentaire=donnees.motif,
        )
    )
    journaliser(db, acteur, "STOCK_RETRAIT", entrepot, {"decodeurs": donnees.quantite, "type": donnees.type, "motif": donnees.motif})
    db.commit()
    return _lu(entrepot, compteurs_par_type(db))


@router.get("/{entrepot_id}/mouvements")
def mouvements(entrepot_id: int, db: Db, _: Gestionnaire) -> list[MouvementEntrepotLu]:
    """Les 300 derniers mouvements de l'entrepôt, du plus récent au plus ancien."""
    if db.get(Entrepot, entrepot_id) is None:
        raise erreur(404, "ENTREPOT_INTROUVABLE", "Cet entrepôt n'existe pas.")
    lignes = db.execute(
        select(MouvementEntrepot, Utilisateur.nom)
        .outerjoin(Utilisateur, Utilisateur.id == MouvementEntrepot.acteur_id)
        .where(MouvementEntrepot.entrepot_id == entrepot_id)
        .order_by(MouvementEntrepot.id.desc())
        .limit(300)
    )
    return [
        MouvementEntrepotLu(
            id=m.id,
            cree_le=m.cree_le,
            type=m.type,
            type_decodeur=m.type_decodeur,
            quantite=m.quantite,
            commande_id=m.commande_id,
            acteur=acteur,
            commentaire=m.commentaire,
        )
        for m, acteur in lignes
    ]
