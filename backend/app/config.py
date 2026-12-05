import os
from functools import lru_cache
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Application configuration loaded from environment variables."""

    APP_NAME: str = "MediBridge AI"
    APP_TAGLINE: str = "Intelligent Medicine Supply. Connected Healthcare."
    VERSION: str = "1.0.0"
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./medibridge.db")
    SECRET_KEY: str = os.getenv(
        "SECRET_KEY", "medibridge-dev-secret-key-change-in-production-9f8a7b6c"
    )
    TOKEN_EXPIRE_MINUTES: int = int(os.getenv("TOKEN_EXPIRE_MINUTES", "720"))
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
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")


@lru_cache
def get_settings() -> Settings:
    return Settings()
