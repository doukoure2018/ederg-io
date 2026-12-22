from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://ederg:ederg@localhost:5442/ederg"

    jwt_secret: str
    access_token_minutes: int = 30
    refresh_token_days: int = 7
    cookie_secure: bool = False

    # Origines autorisées en développement (séparées par des virgules).
    # En production le frontend et l'API partagent la même origine : laisser vide.
    cors_origins: str = ""

    admin_identifiant: str = "admin"
    admin_password: str | None = None
    admin_nom: str = "Administrateur"

    login_max_attempts: int = 5
    login_lock_minutes: int = 15

    @field_validator("jwt_secret")
    @classmethod
    def _secret_assez_long(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("JWT_SECRET doit contenir au moins 32 caractères")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
