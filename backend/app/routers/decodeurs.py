from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.deps import Db, Gestionnaire, erreur
from app.models import Commande, CommandeDecodeur, Decodeur, Entrepot, EtatDecodeur, MouvementStock, PointDeVente, Utilisateur
from app.schemas import DecodeurLu, LieuCourt, MouvementLu, PageDecodeurs, Retrait

router = APIRouter(prefix="/api/decodeurs", tags=["décodeurs"])


def _lu(
    decodeur: Decodeur,
    entrepot: str | None,
    pdv: str | None,
    commande_id: int | None = None,
    transfere_le: datetime | None = None,
) -> DecodeurLu:
    return DecodeurLu(
        id=decodeur.id,
        numero=decodeur.numero,
        numero_carte=decodeur.numero_carte,
        etat=decodeur.etat,
        entrepot=LieuCourt(id=decodeur.entrepot_id, nom=entrepot) if decodeur.entrepot_id and entrepot else None,
        pdv=LieuCourt(id=decodeur.pdv_id, nom=pdv) if decodeur.pdv_id and pdv else None,
        cree_le=decodeur.cree_le,
        modifie_le=decodeur.modifie_le,
        commande_id=commande_id,
        transfere_le=transfere_le,
    )


def requete_decodeurs(
    entrepot_id: int | None = None,
    pdv_id: int | None = None,
    etat: EtatDecodeur | None = None,
    recherche: str | None = None,
    transferes: bool = False,
    du: date | None = None,
    au: date | None = None,
):
    """Décodeurs avec leur lieu et la commande validée qui les a remis au point de vente.

    `transferes` écarte ceux qui sont encore en entrepôt ; `du` et `au` bornent la date du transfert.
    La même requête sert à la liste et aux exports, pour qu'un export contienne ce que l'écran montre.
    """
    filtres = []
    if entrepot_id is not None:
        filtres.append(Decodeur.entrepot_id == entrepot_id)
    if pdv_id is not None:
        filtres.append(Decodeur.pdv_id == pdv_id)
    if etat is not None:
        filtres.append(Decodeur.etat == etat.value)
    if transferes:
        filtres.append(Decodeur.etat != EtatDecodeur.RESERVE.value)
    if recherche and recherche.strip():
        motif = f"%{''.join(recherche.split()).upper()}%"
        filtres.append(Decodeur.numero.like(motif) | Decodeur.numero_carte.like(motif))
    if du is not None:
        filtres.append(Commande.cloture_le >= datetime.combine(du, time.min, tzinfo=timezone.utc))
    if au is not None:
        filtres.append(Commande.cloture_le < datetime.combine(au + timedelta(days=1), time.min, tzinfo=timezone.utc))
    return (
        select(Decodeur, Entrepot.nom, PointDeVente, Commande.id, Commande.cloture_le)
        .outerjoin(Entrepot, Entrepot.id == Decodeur.entrepot_id)
        .outerjoin(PointDeVente, PointDeVente.id == Decodeur.pdv_id)
        .outerjoin(CommandeDecodeur, CommandeDecodeur.decodeur_id == Decodeur.id)
        .outerjoin(Commande, (Commande.id == CommandeDecodeur.commande_id) & (Commande.statut == "VALIDEE"))
        .where(*filtres)
    )


@router.get("")
def lister(
    db: Db,
    _: Gestionnaire,
    entrepot_id: int | None = None,
    pdv_id: int | None = None,
    etat: EtatDecodeur | None = None,
    recherche: str | None = None,
    transferes: bool = False,
    du: date | None = None,
    au: date | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    taille: Annotated[int, Query(ge=1, le=200)] = 50,
) -> PageDecodeurs:
    requete = requete_decodeurs(entrepot_id, pdv_id, etat, recherche, transferes, du, au)
    total = db.scalar(select(func.count()).select_from(requete.subquery()))
    lignes = db.execute(requete.order_by(Decodeur.id.desc()).limit(taille).offset((page - 1) * taille))
    return PageDecodeurs(
        total=total,
        elements=[_lu(d, e, p.nom if p else None, commande, le) for d, e, p, commande, le in lignes],
    )


@router.get("/{decodeur_id}/mouvements")
def historique(decodeur_id: int, db: Db, _: Gestionnaire) -> list[MouvementLu]:
    if db.get(Decodeur, decodeur_id) is None:
        raise erreur(404, "DECODEUR_INTROUVABLE", "Ce décodeur n'existe pas.")
    lignes = db.execute(
        select(MouvementStock, Entrepot.nom, PointDeVente.nom, Utilisateur.nom)
        .outerjoin(Entrepot, Entrepot.id == MouvementStock.entrepot_id)
        .outerjoin(PointDeVente, PointDeVente.id == MouvementStock.pdv_id)
        .outerjoin(Utilisateur, Utilisateur.id == MouvementStock.acteur_id)
        .where(MouvementStock.decodeur_id == decodeur_id)
        .order_by(MouvementStock.id.desc())
    )
    return [
        MouvementLu(
            id=m.id, cree_le=m.cree_le, type=m.type, entrepot=e, pdv=p, acteur=a, commentaire=m.commentaire
        )
        for m, e, p, a in lignes
    ]


@router.post("/{decodeur_id}/retirer")
def retirer(decodeur_id: int, donnees: Retrait, db: Db, acteur: Gestionnaire) -> DecodeurLu:
    """Sort du stock d'un point de vente un décodeur cassé, perdu ou rendu. Le motif est obligatoire."""
    decodeur = db.get(Decodeur, decodeur_id, with_for_update=True)
    if decodeur is None:
        raise erreur(404, "DECODEUR_INTROUVABLE", "Ce décodeur n'existe pas.")
    if decodeur.etat != EtatDecodeur.CHEZ_PDV.value:
        raise erreur(409, "RETRAIT_IMPOSSIBLE", "Seul un décodeur détenu par un point de vente peut être retiré.")
    pdv = db.scalar(select(PointDeVente.nom).where(PointDeVente.id == decodeur.pdv_id))
    decodeur.etat = EtatDecodeur.RETIRE.value
    db.add(
        MouvementStock(
            decodeur_id=decodeur.id,
            type="RETRAIT",
            pdv_id=decodeur.pdv_id,
            acteur_id=acteur.id,
            commentaire=donnees.motif,
        )
    )
    db.commit()
    return _lu(decodeur, None, pdv)
