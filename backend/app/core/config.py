"""Application configuration loaded from environment variables / .env file."""

import logging
from pathlib import Path
from typing import List, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("madurai_land_intelligence.config")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)

# Resolve possible .env locations (backend/.env or project root .env)
BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent
DEFAULT_SQLITE_PATH = ROOT_DIR / "dev.db"
DEFAULT_SQLITE_URL = f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}"


class Settings(BaseSettings):
    """Global application settings validated via Pydantic."""

    APP_NAME: str = "Madurai Land Price Intelligence"
    APP_ENV: str = "development"
    DATABASE_URL: Optional[str] = None
    CORS_ORIGINS: str = "http://localhost:5173"
    LLM_API_KEY: Optional[str] = None
    ADMIN_API_KEY: Optional[str] = None

    model_config = SettingsConfigDict(
        env_file=(str(BACKEND_DIR / ".env"), str(ROOT_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @property
    def effective_database_url(self) -> str:
        """Return configured DATABASE_URL or fallback to local SQLite database."""
        if self.DATABASE_URL and self.DATABASE_URL.strip():
            return self.DATABASE_URL.strip()
        return DEFAULT_SQLITE_URL

    @property
    def is_sqlite(self) -> bool:
        """Check whether the active database URL uses SQLite."""
        return self.effective_database_url.startswith("sqlite")

    @property
    def cors_origins_list(self) -> List[str]:
        """Parse comma-separated CORS_ORIGINS into a clean list of origin URLs."""
        return [
            origin.strip()
            for origin in self.CORS_ORIGINS.split(",")
            if origin.strip()
        ]

    def log_database_selection(self) -> None:
        """Log clearly which database engine is active."""
        if self.DATABASE_URL and self.DATABASE_URL.strip():
            safe_url = self.DATABASE_URL.strip()
            if "@" in safe_url and "://" in safe_url:
                prefix, rest = safe_url.split("://", 1)
                _, host_part = rest.split("@", 1)
                safe_url = f"{prefix}://***@{host_part}"
            logger.info("Using configured DATABASE_URL (%s)", safe_url)
        else:
            logger.warning(
                "DATABASE_URL is not set. Falling back to local SQLite database (sqlite:///./dev.db -> %s) for development.",
                DEFAULT_SQLITE_PATH,
            )


settings = Settings()
settings.log_database_selection()
