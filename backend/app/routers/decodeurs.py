from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select, update

from app.deps import Db, Gestionnaire, Pilote, erreur, journaliser
from app.models import Commande, CommandeDecodeur, Decodeur, Entrepot, EtatDecodeur, MouvementStock, PointDeVente, Utilisateur
from app.fichiers import normaliser_numero
from app.schemas import CorrectionNumero, TypeDecodeur, DecodeurLu, LieuCourt, MouvementLu, PageDecodeurs, ParametrageConfirme, Retrait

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
        type=decodeur.type,
        etat=decodeur.etat,
        entrepot=LieuCourt(id=decodeur.entrepot_id, nom=entrepot) if decodeur.entrepot_id and entrepot else None,
        pdv=LieuCourt(id=decodeur.pdv_id, nom=pdv) if decodeur.pdv_id and pdv else None,
        cree_le=decodeur.cree_le,
        modifie_le=decodeur.modifie_le,
        commande_id=commande_id,
        transfere_le=transfere_le,
        parametre_le=decodeur.parametre_le,
    )


def requete_decodeurs(
    entrepot_id: int | None = None,
    pdv_id: int | None = None,
    etat: EtatDecodeur | None = None,
    recherche: str | None = None,
    transferes: bool = False,
    du: date | None = None,
    au: date | None = None,
    parametres: bool | None = None,
    type_decodeur: str | None = None,
):
    """Décodeurs avec leur lieu et la commande validée qui les a remis au point de vente.

    `transferes` écarte ceux qui sont encore en entrepôt ; `du` et `au` bornent la date du transfert.
    La même requête sert à la liste et aux exports, pour qu'un export contienne ce que l'écran montre.
    """
    filtres = []
    if type_decodeur is not None:
        filtres.append(Decodeur.type == type_decodeur)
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
    if parametres is not None:
        filtres.append(Decodeur.parametre_le.is_not(None) if parametres else Decodeur.parametre_le.is_(None))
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
    _: Pilote,
    entrepot_id: int | None = None,
    pdv_id: int | None = None,
    etat: EtatDecodeur | None = None,
    recherche: str | None = None,
    transferes: bool = False,
    du: date | None = None,
    au: date | None = None,
    parametres: bool | None = None,
    type: TypeDecodeur | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    taille: Annotated[int, Query(ge=1, le=200)] = 50,
) -> PageDecodeurs:
    requete = requete_decodeurs(entrepot_id, pdv_id, etat, recherche, transferes, du, au, parametres, type)
    total = db.scalar(select(func.count()).select_from(requete.subquery()))
    lignes = db.execute(requete.order_by(Decodeur.id.desc()).limit(taille).offset((page - 1) * taille))
    return PageDecodeurs(
        total=total,
        elements=[_lu(d, e, p.nom if p else None, commande, le) for d, e, p, commande, le in lignes],
    )


@router.post("/parametrage")
def confirmer_parametrage(
    db: Db,
    acteur: Gestionnaire,
    attendus: Annotated[int, Query(ge=1)],
    pdv_id: int | None = None,
    etat: EtatDecodeur | None = None,
    recherche: str | None = None,
    du: date | None = None,
    au: date | None = None,
    type: TypeDecodeur | None = None,
) -> ParametrageConfirme:
    """Classe comme paramétrés les décodeurs transférés qui répondent aux filtres de l'écran.

    `attendus` est le nombre que l'écran affichait : si la liste a changé entre-temps (une commande validée
    pendant l'export), rien n'est classé, sinon des décodeurs jamais exportés seraient rangés avec les autres.
    """
    requete = requete_decodeurs(None, pdv_id, etat, recherche, True, du, au, parametres=False, type_decodeur=type)
    ids = [d.id for d, *_ in db.execute(requete.with_for_update(of=Decodeur))]
    if len(ids) != attendus:
        raise erreur(
            409,
            "LISTE_MODIFIEE",
            f"La liste a changé : {len(ids)} décodeurs à paramétrer au lieu de {attendus}. "
            "Rechargez la page, refaites l'export, puis confirmez.",
        )
    db.execute(
        update(Decodeur)
        .where(Decodeur.id.in_(ids))
        .values(parametre_le=datetime.now(timezone.utc), parametre_par_id=acteur.id, modifie_le=Decodeur.modifie_le)
    )
    journaliser(db, acteur, "PARAMETRAGE_CONFIRME", None, {"nombre": len(ids), "pdv_id": pdv_id})
    db.commit()
    return ParametrageConfirme(nombre=len(ids))


@router.post("/{decodeur_id}/a-parametrer")
def remettre_a_parametrer(decodeur_id: int, db: Db, acteur: Gestionnaire) -> DecodeurLu:
    """Annule la confirmation pour un décodeur classé par erreur : il revient dans la liste à paramétrer."""
    decodeur = db.get(Decodeur, decodeur_id, with_for_update=True)
    if decodeur is None:
        raise erreur(404, "DECODEUR_INTROUVABLE", "Ce décodeur n'existe pas.")
    if decodeur.parametre_le is None:
        raise erreur(409, "DEJA_A_PARAMETRER", "Ce décodeur est déjà dans la liste à paramétrer.")
    decodeur.parametre_le = None
    decodeur.parametre_par_id = None
    journaliser(db, acteur, "PARAMETRAGE_ANNULE", decodeur, {"numero": decodeur.numero})
    db.commit()
    ligne = db.execute(requete_decodeurs().where(Decodeur.id == decodeur_id)).first()
    d, entrepot, pdv, commande, le = ligne
    return _lu(d, entrepot, pdv.nom if pdv else None, commande, le)


@router.patch("/{decodeur_id}")
def corriger_numero(decodeur_id: int, donnees: CorrectionNumero, db: Db, acteur: Gestionnaire) -> DecodeurLu:
    """Corrige le numéro d'un décodeur mal scanné ou mal saisi. L'ancien numéro reste dans son historique."""
    numero, motif = normaliser_numero(donnees.numero)
    if numero is None:
        raise erreur(422, "NUMERO_INVALIDE", motif)
    decodeur = db.get(Decodeur, decodeur_id, with_for_update=True)
    if decodeur is None:
        raise erreur(404, "DECODEUR_INTROUVABLE", "Ce décodeur n'existe pas.")
    if numero == decodeur.numero:
        raise erreur(409, "NUMERO_INCHANGE", "C'est déjà le numéro de ce décodeur.")
    if decodeur.etat == EtatDecodeur.VENDU.value:
        # La vente a été rapprochée du rapport Canal+ grâce à ce numéro : le changer la rendrait fausse.
        raise erreur(
            409, "DECODEUR_VENDU", "Ce décodeur est déjà vendu d'après un rapport Canal+ : son numéro ne se modifie plus."
        )
    autre = db.scalar(
        select(Decodeur).where(Decodeur.id != decodeur.id, (Decodeur.numero == numero) | (Decodeur.numero_carte == numero))
    )
    if autre is not None:
        raise erreur(409, "NUMERO_DEJA_UTILISE", f"Le numéro {numero} est déjà celui d'un autre décodeur.")
    ancien = decodeur.numero
    decodeur.numero = numero
    # Le mauvais numéro a peut-être déjà été paramétré : le bon doit repasser par la liste à paramétrer.
    etait_parametre = decodeur.parametre_le is not None
    decodeur.parametre_le = None
    decodeur.parametre_par_id = None
    db.add(
        MouvementStock(
            decodeur_id=decodeur.id,
            type="CORRECTION",
            entrepot_id=decodeur.entrepot_id,
            pdv_id=decodeur.pdv_id,
            acteur_id=acteur.id,
            commentaire=f"Numéro corrigé : {ancien} remplacé par {numero}",
        )
    )
    journaliser(db, acteur, "DECODEUR_NUMERO_CORRIGE", decodeur, {"avant": ancien, "apres": numero, "etait_parametre": etait_parametre})
    db.commit()
    d, entrepot, pdv, commande, le = db.execute(requete_decodeurs().where(Decodeur.id == decodeur_id)).first()
    return _lu(d, entrepot, pdv.nom if pdv else None, commande, le)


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
