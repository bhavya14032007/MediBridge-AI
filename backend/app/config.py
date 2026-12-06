import logging
import os
import secrets
from functools import lru_cache
from dotenv import load_dotenv

load_dotenv()

_logger = logging.getLogger("medibridge.config")
_EPHEMERAL_SECRET = secrets.token_urlsafe(48)


def _resolve_secret_key() -> str:
    env_mode = os.getenv("ENVIRONMENT", "development").lower()
    raw_secret = os.getenv("SECRET_KEY", "").strip()
    insecure_placeholders = {
        "",
        "change-this-in-production-to-a-long-random-secret",
    }
    if raw_secret not in insecure_placeholders and len(raw_secret) >= 32:
        return raw_secret

    if env_mode == "production":
        _logger.warning(
            "SECRET_KEY is unset or uses a placeholder in production; "
            "using an ephemeral runtime secret. Set a 32+ char SECRET_KEY env var."
        )
    return _EPHEMERAL_SECRET


class Settings:
    """Application configuration loaded from environment variables."""

    APP_NAME: str = "MediBridge AI"
    APP_TAGLINE: str = "Intelligent Medicine Supply. Connected Healthcare."
    VERSION: str = "1.0.0"
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./medibridge.db")
    SECRET_KEY: str = _resolve_secret_key()
    TOKEN_EXPIRE_MINUTES: int = int(os.getenv("TOKEN_EXPIRE_MINUTES", "720"))
    LOGIN_RATE_LIMIT_PER_MINUTE: int = int(os.getenv("LOGIN_RATE_LIMIT_PER_MINUTE", "20"))
    CORS_ORIGINS: list[str] = [
        origin.strip().rstrip("/")
        for origin in os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
        if origin.strip()
    ]
    CORS_ORIGIN_REGEX: str = os.getenv(
        "CORS_ORIGIN_REGEX", r"^https://[a-zA-Z0-9-]+\.vercel\.app$"
    )
    OPTIONAL_LLM_API_KEY: str = os.getenv("OPTIONAL_LLM_API_KEY", "")
    OPTIONAL_LLM_MODEL: str = os.getenv("OPTIONAL_LLM_MODEL", "")


@lru_cache
def get_settings() -> Settings:
    return Settings()
