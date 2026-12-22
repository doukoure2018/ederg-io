from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.deps import Db, Gestionnaire, erreur
from app.models import Decodeur, Entrepot, EtatDecodeur, MouvementStock, PointDeVente, Utilisateur
from app.schemas import DecodeurLu, LieuCourt, MouvementLu, PageDecodeurs, Retrait

router = APIRouter(prefix="/api/decodeurs", tags=["décodeurs"])


def _lu(decodeur: Decodeur, entrepot: str | None, pdv: str | None) -> DecodeurLu:
    return DecodeurLu(
        id=decodeur.id,
        numero=decodeur.numero,
        numero_carte=decodeur.numero_carte,
        etat=decodeur.etat,
        entrepot=LieuCourt(id=decodeur.entrepot_id, nom=entrepot) if decodeur.entrepot_id and entrepot else None,
        pdv=LieuCourt(id=decodeur.pdv_id, nom=pdv) if decodeur.pdv_id and pdv else None,
        cree_le=decodeur.cree_le,
        modifie_le=decodeur.modifie_le,
    )


@router.get("")
def lister(
    db: Db,
    _: Gestionnaire,
    entrepot_id: int | None = None,
    pdv_id: int | None = None,
    etat: EtatDecodeur | None = None,
    recherche: str | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    taille: Annotated[int, Query(ge=1, le=200)] = 50,
) -> PageDecodeurs:
    filtres = []
    if entrepot_id is not None:
        filtres.append(Decodeur.entrepot_id == entrepot_id)
    if pdv_id is not None:
        filtres.append(Decodeur.pdv_id == pdv_id)
    if etat is not None:
        filtres.append(Decodeur.etat == etat.value)
    if recherche and recherche.strip():
        motif = f"%{''.join(recherche.split()).upper()}%"
        filtres.append(Decodeur.numero.like(motif) | Decodeur.numero_carte.like(motif))

    total = db.scalar(select(func.count()).select_from(Decodeur).where(*filtres))
    lignes = db.execute(
        select(Decodeur, Entrepot.nom, PointDeVente.nom)
        .outerjoin(Entrepot, Entrepot.id == Decodeur.entrepot_id)
        .outerjoin(PointDeVente, PointDeVente.id == Decodeur.pdv_id)
        .where(*filtres)
        .order_by(Decodeur.id.desc())
        .limit(taille)
        .offset((page - 1) * taille)
    )
    return PageDecodeurs(total=total, elements=[_lu(d, e, p) for d, e, p in lignes])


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
    """Sort du stock un décodeur saisi par erreur, cassé ou perdu. Le motif est obligatoire."""
    decodeur = db.get(Decodeur, decodeur_id, with_for_update=True)
    if decodeur is None:
        raise erreur(404, "DECODEUR_INTROUVABLE", "Ce décodeur n'existe pas.")
    if decodeur.etat != EtatDecodeur.EN_ENTREPOT.value:
        raise erreur(
            409, "RETRAIT_IMPOSSIBLE", "Seul un décodeur présent en entrepôt et non réservé peut être retiré."
        )
    entrepot_id = decodeur.entrepot_id
    decodeur.etat = EtatDecodeur.RETIRE.value
    decodeur.entrepot_id = None
    db.add(
        MouvementStock(
            decodeur_id=decodeur.id,
            type="RETRAIT",
            entrepot_id=entrepot_id,
            acteur_id=acteur.id,
            commentaire=donnees.motif,
        )
    )
    db.commit()
    return _lu(decodeur, None, None)
