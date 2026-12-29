from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_SECRET_VALUES = {
    "",
    "placeholder-key-to-be-replaced-in-env",
    "generate-a-long-random-key-here",
}
INSECURE_PASSWORD_HASH_VALUES = {
    "",
    "placeholder-hash-to-be-replaced-in-env",
    "generate-using-scripts-change-password",
}


class Settings(BaseSettings):
    app_name: str = "Suivi Budget API"
    app_env: str = "dev"
    APP_VERSION: str = "dev"  # `git describe`, posé à la construction de l'image de démo (`make demo`)
    database_url: str = "sqlite:///./data/suivi_budget.db"
    logos_dir: str = "./data/logos"  # favicons d'entreprises mis en cache localement

    # Security
    SECRET_KEY: str = "placeholder-key-to-be-replaced-in-env"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60  # 1 hour
    SESSION_MAX_HOURS: int = 12  # au-delà, /auth/refresh refuse : nouvelle connexion par mot de passe
    ADMIN_USERNAME: str = "admin"
    # To generate a hash: python scripts/ops/change_password.py your-password
    ADMIN_PASSWORD_HASH: str = "placeholder-hash-to-be-replaced-in-env"
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:8082"
    LOGIN_MAX_ATTEMPTS: int = 5
    LOGIN_WINDOW_SECONDS: int = 900
    LOGIN_LOCKOUT_SECONDS: int = 900
    # Plafond global des échecs (toutes IP et identifiants) : borne une attaque distribuée
    LOGIN_GLOBAL_MAX_FAILURES: int = 50
    LOGIN_GLOBAL_WINDOW_SECONDS: int = 3600
    # Serveurs ntfy autorisés malgré une adresse interne (auto-hébergé sur le réseau local), séparés par des virgules
    NTFY_ALLOWED_HOSTS: str = ""
    # Instance de démonstration publique : données fictives régénérées chaque jour, réglages sensibles
    # bloqués, aucun appel aux données de marché (cf. services/demo/)
    DEMO_MODE: bool = False
    # Connexion bancaire (DSP2) : surchargeable pour viser le faux serveur local (`make fake-banking`)
    ENABLE_BANKING_API_URL: str = "https://api.enablebanking.com"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        # Le mode démo efface la base chaque jour : il ne doit jamais tourner sur la vraie base
        if self.DEMO_MODE and "demo" not in self.database_url.rsplit("/", 1)[-1]:
            raise ValueError("DEMO_MODE requires a dedicated database whose file name contains 'demo'")
        if self.app_env == "test":
            return self
        # Une clé vide/placeholder permet de forger des JWT : refusé dans tous les environnements
        # (dev compris, l'API est exposée sur 0.0.0.0 dans docker-compose).
        if self.SECRET_KEY in INSECURE_SECRET_VALUES or len(self.SECRET_KEY) < 32:
            raise ValueError(
                "SECRET_KEY must be a non-default value of at least 32 characters "
                "(generate one with: openssl rand -hex 32, or run `make setup`)"
            )
        if self.app_env != "prod":
            return self
        if self.ADMIN_PASSWORD_HASH in INSECURE_PASSWORD_HASH_VALUES:
            raise ValueError("ADMIN_PASSWORD_HASH must be configured in production")
        if not self.cors_origins or "*" in self.cors_origins:
            raise ValueError("CORS_ORIGINS must list explicit origins in production")
        return self

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


settings = Settings()
