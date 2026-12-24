import hashlib
import secrets
from datetime import timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import get_settings
from app.models import Utilisateur, maintenant

_hasher = PasswordHasher()
_ALGO = "HS256"

# Vérifié quand l'identifiant n'existe pas, pour que la réponse prenne le même temps.
_HASH_FACTICE = _hasher.hash("mot-de-passe-factice")


def hacher_mot_de_passe(mot_de_passe: str) -> str:
    return _hasher.hash(mot_de_passe)


def verifier_mot_de_passe(mot_de_passe: str, hash_: str | None) -> bool:
    try:
        return _hasher.verify(hash_ or _HASH_FACTICE, mot_de_passe) and hash_ is not None
    except (VerificationError, InvalidHashError):
        return False


def mot_de_passe_temporaire() -> str:
    """Code à 6 chiffres, facile à dicter au téléphone ou à envoyer par SMS.

    Il ne sert qu'une fois : l'utilisateur doit le remplacer à sa première connexion, et les essais
    de connexion sont limités, ce qui compense sa faible longueur.
    """
    return f"{secrets.randbelow(1_000_000):06d}"


def creer_jeton_acces(utilisateur: Utilisateur) -> str:
    s = get_settings()
    charge = {
        "sub": str(utilisateur.id),
        "role": utilisateur.role,
        "ver": utilisateur.version_jeton,
        "exp": maintenant() + timedelta(minutes=s.access_token_minutes),
    }
    return jwt.encode(charge, s.jwt_secret, algorithm=_ALGO)


def lire_jeton_acces(jeton: str) -> dict | None:
    try:
        return jwt.decode(jeton, get_settings().jwt_secret, algorithms=[_ALGO])
    except jwt.PyJWTError:
        return None


def nouveau_jeton_rafraichissement() -> tuple[str, str]:
    """Retourne (jeton remis au navigateur, hachage conservé en base)."""
    jeton = secrets.token_urlsafe(48)
    return jeton, hacher_jeton(jeton)


def hacher_jeton(jeton: str) -> str:
    return hashlib.sha256(jeton.encode()).hexdigest()
