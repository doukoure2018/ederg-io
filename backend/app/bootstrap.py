"""Crée le premier administrateur quand la base ne contient encore aucun compte.

Lancé à chaque démarrage du conteneur : sans effet dès qu'un compte existe.
"""

from sqlalchemy import func, select

from app.config import get_settings
from app.database import SessionLocal
from app.deps import journaliser
from app.models import Role, Utilisateur
from app.security import hacher_mot_de_passe


def creer_premier_admin() -> bool:
    s = get_settings()
    with SessionLocal() as db:
        if db.scalar(select(func.count()).select_from(Utilisateur)):
            return False
        if not s.admin_password:
            print("Aucun compte et ADMIN_PASSWORD vide : aucun administrateur créé.")
            return False
        admin = Utilisateur(
            identifiant=s.admin_identifiant.strip().lower(),
            nom=s.admin_nom,
            role=Role.ADMIN.value,
            mot_de_passe_hash=hacher_mot_de_passe(s.admin_password),
            doit_changer_mot_de_passe=True,
        )
        db.add(admin)
        db.flush()
        journaliser(db, None, "PREMIER_ADMIN_CREE", admin)
        db.commit()
        print(f"Administrateur « {admin.identifiant} » créé.")
        return True


if __name__ == "__main__":
    creer_premier_admin()
