from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[1]
_PROJECT_DIR = _BACKEND_DIR.parent


class Settings(BaseSettings):
    APP_NAME: str = "DMA Scanner Lite"
    APP_ENV: str = "development"
    DEBUG: bool = False
    PORT: int = 8001
    HOST: str = "127.0.0.1"
    CORS_ORIGINS: str = (
        "http://localhost:5174,http://127.0.0.1:5174,"
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:3000,http://127.0.0.1:3000"
    )
    DATABASE_URL: str = "sqlite:///./dma_lite.db"
    NEON_DATABASE_URL: str = ""
    USE_NEON_DB: bool = False

    UPSTOX_API_KEY: str = ""
    UPSTOX_API_SECRET: str = ""
    UPSTOX_ACCESS_TOKEN: str = ""
    UPSTOX_REDIRECT_URI: str = "http://localhost:8001/api/v1/auth/upstox/callback"

    UPSTOX_MAX_FULL_SUBSCRIPTIONS: int = 2000
    UPSTOX_STALE_SECONDS: int = 20
    SNAPSHOT_INTERVAL_MINUTES: int = 5

    model_config = SettingsConfigDict(
        env_file=(
            str(_BACKEND_DIR / ".env"),
            str(_PROJECT_DIR / ".env"),
        ),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def effective_database_url(self) -> str:
        url = (self.NEON_DATABASE_URL if (self.USE_NEON_DB and self.NEON_DATABASE_URL) else self.DATABASE_URL).strip()
        if url.startswith("postgres"):
            try:
                import psycopg2  # noqa: F401
            except ImportError:
                return "sqlite:///./dma_lite.db"
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]
        elif url.startswith("postgresql+psycopg://"):
            url = "postgresql+psycopg2://" + url[len("postgresql+psycopg://"):]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
