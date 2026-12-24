from fastapi import APIRouter
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.deps import Admin, Db, erreur, journaliser
from app.models import Entrepot, Role, Utilisateur
from app.routers.auth import revoquer_sessions
from app.schemas import UtilisateurAvecMotDePasse, UtilisateurCreation, UtilisateurLu, UtilisateurModification
from app.security import hacher_mot_de_passe, mot_de_passe_temporaire

router = APIRouter(prefix="/api/utilisateurs", tags=["utilisateurs"])


def _trouver(db: Session, utilisateur_id: int) -> Utilisateur:
    utilisateur = db.get(Utilisateur, utilisateur_id, with_for_update=True)
    if utilisateur is None:
        raise erreur(404, "UTILISATEUR_INTROUVABLE", "Ce compte n'existe pas.")
    return utilisateur


def _entrepot_du_compte(db: Session, role: str, entrepot_id: int | None) -> int | None:
    """Seul un compte « suivi entrepôt » est rattaché à un entrepôt ; pour les autres profils, rien."""
    if role != Role.SUIVI_ENTREPOT.value or entrepot_id is None:
        return None
    if db.get(Entrepot, entrepot_id) is None:
        raise erreur(422, "ENTREPOT_INTROUVABLE", "Cet entrepôt n'existe pas.")
    return entrepot_id


def _autres_admins_actifs(db: Session, sauf_id: int) -> int:
    return db.scalar(
        select(func.count())
        .select_from(Utilisateur)
        .where(Utilisateur.role == Role.ADMIN.value, Utilisateur.actif.is_(True), Utilisateur.id != sauf_id)
    )


@router.get("")
def lister(
    db: Db, _: Admin, recherche: str | None = None, role: Role | None = None, actif: bool | None = None
) -> list[UtilisateurLu]:
    requete = select(Utilisateur).order_by(Utilisateur.actif.desc(), Utilisateur.nom)
    if recherche and recherche.strip():
        motif = f"%{recherche.strip().lower()}%"
        requete = requete.where(
            or_(
                func.lower(Utilisateur.nom).like(motif),
                Utilisateur.identifiant.like(motif),
                Utilisateur.telephone.like(motif),
            )
        )
    if role is not None:
        requete = requete.where(Utilisateur.role == role.value)
    if actif is not None:
        requete = requete.where(Utilisateur.actif.is_(actif))
    return [UtilisateurLu.model_validate(u) for u in db.scalars(requete)]


@router.post("", status_code=201)
def creer(donnees: UtilisateurCreation, db: Db, admin: Admin) -> UtilisateurAvecMotDePasse:
    temporaire = mot_de_passe_temporaire()
    utilisateur = Utilisateur(
        identifiant=donnees.identifiant,
        nom=donnees.nom,
        telephone=donnees.telephone,
        role=donnees.role.value,
        entrepot_id=_entrepot_du_compte(db, donnees.role.value, donnees.entrepot_id),
        mot_de_passe_hash=hacher_mot_de_passe(temporaire),
        doit_changer_mot_de_passe=True,
        cree_par_id=admin.id,
    )
    db.add(utilisateur)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise erreur(409, "IDENTIFIANT_DEJA_UTILISE", f"L'identifiant « {donnees.identifiant} » est déjà utilisé.")
    journaliser(db, admin, "UTILISATEUR_CREE", utilisateur, {"role": utilisateur.role})
    db.commit()
    return UtilisateurAvecMotDePasse(
        utilisateur=UtilisateurLu.model_validate(utilisateur), mot_de_passe_temporaire=temporaire
    )


@router.patch("/{utilisateur_id}")
def modifier(utilisateur_id: int, donnees: UtilisateurModification, db: Db, admin: Admin) -> UtilisateurLu:
    utilisateur = _trouver(db, utilisateur_id)
    champs = donnees.model_dump(exclude_unset=True)

    nouveau_role = champs["role"].value if champs.get("role") else utilisateur.role
    nouvel_etat = champs["actif"] if champs.get("actif") is not None else utilisateur.actif
    perd_admin = utilisateur.role == Role.ADMIN.value and utilisateur.actif and (
        nouveau_role != Role.ADMIN.value or not nouvel_etat
    )
    if perd_admin:
        if utilisateur.id == admin.id:
            raise erreur(
                400, "ACTION_SUR_SOI", "Vous ne pouvez pas retirer votre propre accès administrateur."
            )
        if _autres_admins_actifs(db, utilisateur.id) == 0:
            raise erreur(400, "DERNIER_ADMIN", "Il doit rester au moins un administrateur actif.")

    avant = {
        "nom": utilisateur.nom, "telephone": utilisateur.telephone, "role": utilisateur.role,
        "actif": utilisateur.actif, "entrepot_id": utilisateur.entrepot_id,
    }
    if champs.get("nom") is not None:
        utilisateur.nom = champs["nom"]
    if "telephone" in champs:
        utilisateur.telephone = champs["telephone"]
    utilisateur.role = nouveau_role
    utilisateur.actif = nouvel_etat
    utilisateur.entrepot_id = _entrepot_du_compte(
        db, nouveau_role, champs["entrepot_id"] if "entrepot_id" in champs else utilisateur.entrepot_id
    )
    apres = {
        "nom": utilisateur.nom, "telephone": utilisateur.telephone, "role": utilisateur.role,
        "actif": utilisateur.actif, "entrepot_id": utilisateur.entrepot_id,
    }

    if not utilisateur.actif:
        revoquer_sessions(db, utilisateur.id)
    changements = {k: {"avant": avant[k], "apres": apres[k]} for k in avant if avant[k] != apres[k]}
    if changements:
        journaliser(db, admin, "UTILISATEUR_MODIFIE", utilisateur, changements)
    db.commit()
    return UtilisateurLu.model_validate(utilisateur)


@router.post("/{utilisateur_id}/reinitialiser-mot-de-passe")
def reinitialiser_mot_de_passe(utilisateur_id: int, db: Db, admin: Admin) -> UtilisateurAvecMotDePasse:
    utilisateur = _trouver(db, utilisateur_id)
    if utilisateur.id == admin.id:
        raise erreur(
            400, "ACTION_SUR_SOI", "Pour votre propre compte, utilisez « Changer mon mot de passe »."
        )
    temporaire = mot_de_passe_temporaire()
    utilisateur.mot_de_passe_hash = hacher_mot_de_passe(temporaire)
    utilisateur.doit_changer_mot_de_passe = True
    utilisateur.version_jeton += 1
    utilisateur.echecs_connexion = 0
    utilisateur.verrouille_jusqua = None
    revoquer_sessions(db, utilisateur.id)
    journaliser(db, admin, "MOT_DE_PASSE_REINITIALISE", utilisateur)
    db.commit()
    return UtilisateurAvecMotDePasse(
        utilisateur=UtilisateurLu.model_validate(utilisateur), mot_de_passe_temporaire=temporaire
    )
