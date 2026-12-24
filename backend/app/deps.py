from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import JournalAction, Role, Utilisateur
from app.security import lire_jeton_acces

_bearer = HTTPBearer(auto_error=False)

Db = Annotated[Session, Depends(get_db)]


def erreur(statut: int, code: str, message: str) -> HTTPException:
    """Toutes les erreurs métier ont la même forme : un code stable et un message affichable."""
    return HTTPException(status_code=statut, detail={"code": code, "message": message})


def utilisateur_authentifie(
    db: Db, identifiants: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
) -> Utilisateur:
    non_authentifie = erreur(401, "NON_AUTHENTIFIE", "Session expirée, veuillez vous reconnecter.")
    if identifiants is None:
        raise non_authentifie
    charge = lire_jeton_acces(identifiants.credentials)
    if charge is None:
        raise non_authentifie
    utilisateur = db.get(Utilisateur, int(charge["sub"]))
    # Relu en base à chaque requête : un compte désactivé ou dont le mot de passe
    # vient de changer perd l'accès immédiatement, sans attendre l'expiration du jeton.
    if utilisateur is None or not utilisateur.actif or utilisateur.version_jeton != charge.get("ver"):
        raise non_authentifie
    return utilisateur


UtilisateurAuthentifie = Annotated[Utilisateur, Depends(utilisateur_authentifie)]


def utilisateur_courant(utilisateur: UtilisateurAuthentifie) -> Utilisateur:
    """Utilisateur autorisé à travailler : son mot de passe temporaire a été remplacé."""
    if utilisateur.doit_changer_mot_de_passe:
        raise erreur(403, "MOT_DE_PASSE_A_CHANGER", "Vous devez d'abord changer votre mot de passe.")
    return utilisateur


UtilisateurCourant = Annotated[Utilisateur, Depends(utilisateur_courant)]


def exige_role(*roles: Role):
    autorises = {r.value for r in roles}

    def verifier(utilisateur: UtilisateurCourant) -> Utilisateur:
        if utilisateur.role not in autorises:
            raise erreur(403, "ACCES_REFUSE", "Votre profil ne permet pas cette action.")
        return utilisateur

    return verifier


Admin = Annotated[Utilisateur, Depends(exige_role(Role.ADMIN))]
# Entrepôts, points de vente et stock : la logistique, et l'administrateur en secours.
Gestionnaire = Annotated[Utilisateur, Depends(exige_role(Role.ADMIN, Role.LOGISTIQUE))]
# Points de vente et rapports Canal+ : la logistique et le responsable commercial.
Pilote = Annotated[Utilisateur, Depends(exige_role(Role.ADMIN, Role.LOGISTIQUE, Role.COMMERCIAL))]
# Objectifs du mois : le responsable commercial, et l'administrateur en secours.
Commercial = Annotated[Utilisateur, Depends(exige_role(Role.ADMIN, Role.COMMERCIAL))]
# Commandes d'approvisionnement : tout le monde sauf le commercial.
Approvisionneur = Annotated[Utilisateur, Depends(exige_role(Role.ADMIN, Role.LOGISTIQUE, Role.SUIVI_ENTREPOT))]
# Tableau de bord, écarts, performances, suivi mensuel, entrepôts en lecture : tous les profils.
Lecteur = UtilisateurCourant


def journaliser(
    db: Session,
    acteur: Utilisateur | None,
    action: str,
    cible: object | None = None,
    details: dict | None = None,
) -> None:
    """`cible` est n'importe quel objet enregistré (compte, entrepôt, point de vente…)."""
    db.add(
        JournalAction(
            acteur_id=acteur.id if acteur else None,
            action=action,
            cible_type=cible.__tablename__ if cible is not None else None,
            cible_id=cible.id if cible is not None else None,
            details=details,
        )
    )
