import math
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Cookie, Request, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.deps import Db, UtilisateurAuthentifie, erreur, journaliser
from app.models import JetonRafraichissement, Utilisateur, maintenant
from app.schemas import ChangementMotDePasse, Connexion, SessionLue, UtilisateurLu
from app.security import (
    creer_jeton_acces,
    hacher_jeton,
    hacher_mot_de_passe,
    nouveau_jeton_rafraichissement,
    verifier_mot_de_passe,
)

router = APIRouter(prefix="/api/auth", tags=["authentification"])

COOKIE = "ederg_session"
CHEMIN_COOKIE = "/api/auth"


def _ouvrir_session(db: Session, reponse: Response, requete: Request, utilisateur: Utilisateur) -> SessionLue:
    s = get_settings()
    jeton, hash_ = nouveau_jeton_rafraichissement()
    db.add(
        JetonRafraichissement(
            utilisateur_id=utilisateur.id,
            jeton_hash=hash_,
            expire_le=maintenant() + timedelta(days=s.refresh_token_days),
            appareil=(requete.headers.get("user-agent") or "")[:255] or None,
        )
    )
    # Cookie illisible par JavaScript, jamais envoyé depuis un autre site,
    # et limité aux routes d'authentification.
    reponse.set_cookie(
        COOKIE,
        jeton,
        max_age=s.refresh_token_days * 86400,
        httponly=True,
        secure=s.cookie_secure,
        samesite="strict",
        path=CHEMIN_COOKIE,
    )
    return SessionLue(jeton_acces=creer_jeton_acces(utilisateur), utilisateur=UtilisateurLu.model_validate(utilisateur))


def revoquer_sessions(db: Session, utilisateur_id: int) -> None:
    db.execute(
        update(JetonRafraichissement)
        .where(JetonRafraichissement.utilisateur_id == utilisateur_id, JetonRafraichissement.revoque_le.is_(None))
        .values(revoque_le=maintenant())
    )


@router.post("/connexion")
def connexion(donnees: Connexion, requete: Request, reponse: Response, db: Db) -> SessionLue:
    s = get_settings()
    identifiant = donnees.identifiant.strip().lower()
    utilisateur = db.scalar(select(Utilisateur).where(Utilisateur.identifiant == identifiant).with_for_update())

    if utilisateur and utilisateur.verrouille_jusqua and utilisateur.verrouille_jusqua > maintenant():
        minutes = math.ceil((utilisateur.verrouille_jusqua - maintenant()).total_seconds() / 60)
        raise erreur(429, "COMPTE_VERROUILLE", f"Trop de tentatives. Réessayez dans {minutes} min.")

    correct = verifier_mot_de_passe(donnees.mot_de_passe, utilisateur.mot_de_passe_hash if utilisateur else None)
    if not utilisateur or not correct or not utilisateur.actif:
        if utilisateur and not correct:
            utilisateur.echecs_connexion += 1
            if utilisateur.echecs_connexion >= s.login_max_attempts:
                utilisateur.echecs_connexion = 0
                utilisateur.verrouille_jusqua = maintenant() + timedelta(minutes=s.login_lock_minutes)
                journaliser(db, None, "COMPTE_VERROUILLE", utilisateur)
            db.commit()
        raise erreur(401, "IDENTIFIANTS_INVALIDES", "Identifiant ou mot de passe incorrect.")

    utilisateur.echecs_connexion = 0
    utilisateur.verrouille_jusqua = None
    utilisateur.derniere_connexion = maintenant()
    session = _ouvrir_session(db, reponse, requete, utilisateur)
    db.commit()
    return session


@router.post("/rafraichir")
def rafraichir(
    requete: Request, reponse: Response, db: Db, jeton: Annotated[str | None, Cookie(alias=COOKIE)] = None
) -> SessionLue:
    expiree = erreur(401, "NON_AUTHENTIFIE", "Session expirée, veuillez vous reconnecter.")
    if not jeton:
        raise expiree
    ligne = db.scalar(
        select(JetonRafraichissement).where(JetonRafraichissement.jeton_hash == hacher_jeton(jeton)).with_for_update()
    )
    if ligne is None or ligne.revoque_le is not None or ligne.expire_le <= maintenant():
        raise expiree
    utilisateur = db.get(Utilisateur, ligne.utilisateur_id)
    if utilisateur is None or not utilisateur.actif:
        raise expiree
    # Rotation : chaque jeton ne sert qu'une fois.
    ligne.revoque_le = maintenant()
    session = _ouvrir_session(db, reponse, requete, utilisateur)
    db.commit()
    return session


@router.post("/deconnexion", status_code=204)
def deconnexion(reponse: Response, db: Db, jeton: Annotated[str | None, Cookie(alias=COOKIE)] = None) -> None:
    if jeton:
        db.execute(
            update(JetonRafraichissement)
            .where(JetonRafraichissement.jeton_hash == hacher_jeton(jeton), JetonRafraichissement.revoque_le.is_(None))
            .values(revoque_le=maintenant())
        )
        db.commit()
    reponse.delete_cookie(COOKIE, path=CHEMIN_COOKIE)


@router.get("/moi")
def moi(utilisateur: UtilisateurAuthentifie) -> UtilisateurLu:
    return UtilisateurLu.model_validate(utilisateur)


@router.post("/changer-mot-de-passe")
def changer_mot_de_passe(
    donnees: ChangementMotDePasse, requete: Request, reponse: Response, db: Db, utilisateur: UtilisateurAuthentifie
) -> SessionLue:
    if not verifier_mot_de_passe(donnees.ancien, utilisateur.mot_de_passe_hash):
        raise erreur(400, "ANCIEN_MOT_DE_PASSE_INCORRECT", "Le mot de passe actuel est incorrect.")
    if donnees.nouveau == donnees.ancien:
        raise erreur(400, "MOT_DE_PASSE_IDENTIQUE", "Le nouveau mot de passe doit être différent de l'actuel.")

    utilisateur.mot_de_passe_hash = hacher_mot_de_passe(donnees.nouveau)
    utilisateur.doit_changer_mot_de_passe = False
    utilisateur.version_jeton += 1
    # Les autres appareils sont déconnectés ; celui-ci reçoit une session neuve.
    revoquer_sessions(db, utilisateur.id)
    journaliser(db, utilisateur, "MOT_DE_PASSE_CHANGE", utilisateur)
    session = _ouvrir_session(db, reponse, requete, utilisateur)
    db.commit()
    return session
