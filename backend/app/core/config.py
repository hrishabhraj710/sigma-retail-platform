from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "SIGMA"
    APP_ENV: str = "development"
    ENVIRONMENT: str = ""
    API_V1_PREFIX: str = "/api/v1"
    SECRET_KEY: str = "dev-secret-key-change-before-production-sigma-2026"
    JWT_SECRET: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    # PostgreSQL required in production. Example:
    # postgresql+psycopg://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
    DATABASE_URL: str = "sqlite:///./sigma_dev.db"

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    MAX_UPLOAD_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MiB
    MAX_IMPORT_ROWS: int = 50000
    UPLOAD_STORAGE_DIR: str = "./storage/uploads"

    # Optional Supabase Storage for retailer product photos. Never put service-role key in frontend.
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_RETAIL_BUCKET: str = "retailer-product-images"
    SUPABASE_SHARED_BUCKET: str = "shared-product-images"
    PUBLIC_API_BASE_URL: str = "https://sigma-api-2ljb.onrender.com"

    # Explicit opt-in for idempotent demo seeding in production.
    SIGMA_SEED_DEMO: bool = False

    # Phase 5: Optional Local AI (Ollama) & Rate Limiting
    AI_ENABLED: bool = False
    AI_PROVIDER: str = "ollama"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"
    AI_TIMEOUT_SECONDS: float = 10.0
    RATE_LIMIT_PER_MINUTE: int = 180

    def model_post_init(self, __context) -> None:
        if self.JWT_SECRET and not self.SECRET_KEY:
            self.SECRET_KEY = self.JWT_SECRET

    @property
    def environment(self) -> str:
        return (self.ENVIRONMENT or self.APP_ENV).strip()

    def validate_production_safety(self) -> None:
        if self.environment.lower() not in ("development", "test"):
            if (
                not self.SECRET_KEY
                or self.SECRET_KEY == "dev-secret-key-change-before-production-sigma-2026"
                or len(self.SECRET_KEY) < 32
            ):
                raise ValueError(
                    "SECRET_KEY/JWT_SECRET must be set to a strong (>=32 chars) secret outside development."
                )
            if self.normalized_database_url.startswith("sqlite"):
                raise ValueError("SQLite is not allowed in production. Set DATABASE_URL to a PostgreSQL URL.")

    @property
    def normalized_database_url(self) -> str:
        url = (self.DATABASE_URL or "").strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://"):]
        if url.startswith("postgresql://") and "+" not in url.split("://", 1)[0]:
            return "postgresql+psycopg://" + url[len("postgresql://"):]
        return url

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def upload_dir_path(self) -> Path:
        p = Path(self.UPLOAD_STORAGE_DIR)
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
