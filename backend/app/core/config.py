
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "MedFusion"
    ENVIRONMENT: str = "development"
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = (
        "postgresql+psycopg://postgres:password@localhost:5432/medfusion"
    )

    JWT_SECRET_KEY: str = "development-only-change-this-secret"
    AI_SERVICE_URL: str = "http://localhost:8001"
    STORAGE_PATH: str = "./storage"
    STORAGE_PROVIDER: str = "google_drive"
    GOOGLE_DRIVE_FOLDER_ID: str = ""
    MAX_UPLOAD_BYTES: int = 20 * 1024 * 1024
    AI_TIMEOUT_SECONDS: float = 60.0
    RAG_SERVICE_URL: str = "http://localhost:8001"
    AI_SERVICE_TOKEN: str = ""
    AUTH_RATE_LIMIT: int = 10
    AUTH_RATE_WINDOW_SECONDS: int = 60

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / '.env',
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
