"""Les tests tournent sur une vraie base PostgreSQL, distincte de celle de l'application.

Par défaut : la base `ederg_test` du PostgreSQL de docker-compose (port 5442).
Surcharger avec TEST_DATABASE_URL si besoin.
"""

import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


def _url_par_defaut() -> str:
    env = {}
    fichier = Path(__file__).resolve().parents[2] / ".env"
    if fichier.exists():
        for ligne in fichier.read_text().splitlines():
            if "=" in ligne and not ligne.lstrip().startswith("#"):
                cle, valeur = ligne.split("=", 1)
                env[cle.strip()] = valeur.strip()
    return "postgresql+psycopg://{u}:{p}@localhost:{port}/ederg_test".format(
        u=env.get("POSTGRES_USER", "ederg"), p=env.get("POSTGRES_PASSWORD", "ederg"), port=env.get("DB_PORT", "5442")
    )


URL = os.environ.get("TEST_DATABASE_URL") or _url_par_defaut()
assert make_url(URL).database.endswith("_test"), "La base de test doit se terminer par _test"

os.environ["DATABASE_URL"] = URL
os.environ["JWT_SECRET"] = "secret-de-test-secret-de-test-secret-de-test"
os.environ["COOKIE_SECURE"] = "false"
os.environ["LOGIN_MAX_ATTEMPTS"] = "3"


def _creer_base() -> None:
    url = make_url(URL)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        if not c.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database}):
            c.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()


_creer_base()

from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Role, Utilisateur  # noqa: E402
from app.security import hacher_mot_de_passe  # noqa: E402

MOT_DE_PASSE = "MotDePasse-123"


@pytest.fixture(autouse=True)
def base_vide():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def client():
    return TestClient(app)


def creer(identifiant: str, role: Role, doit_changer: bool = False, actif: bool = True) -> int:
    with SessionLocal() as db:
        u = Utilisateur(
            identifiant=identifiant,
            nom=identifiant.capitalize(),
            role=role.value,
            mot_de_passe_hash=hacher_mot_de_passe(MOT_DE_PASSE),
            doit_changer_mot_de_passe=doit_changer,
            actif=actif,
        )
        db.add(u)
        db.commit()
        return u.id


def connecter(client: TestClient, identifiant: str, mot_de_passe: str = MOT_DE_PASSE) -> dict:
    r = client.post("/api/auth/connexion", json={"identifiant": identifiant, "mot_de_passe": mot_de_passe})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['jeton_acces']}"}


@pytest.fixture
def admin(client):
    creer("admin", Role.ADMIN)
    return connecter(client, "admin")
