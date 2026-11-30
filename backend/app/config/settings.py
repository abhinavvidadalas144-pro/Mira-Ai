"""
MIRA Backend - Configuration Settings
"""
import os
from pathlib import Path
from pydantic_settings import BaseSettings
from functools import lru_cache


# Project root directory
BASE_DIR = Path(__file__).resolve().parent.parent.parent  # backend/
PROJECT_ROOT = BASE_DIR.parent  # mira/
STORAGE_DIR = PROJECT_ROOT / "storage"
WHISPER_MODELS_DIR = STORAGE_DIR / "whisper_models"
PIPER_VOICES_DIR = STORAGE_DIR / "piper_voices"


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Application
    APP_NAME: str = "MIRA"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False

    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database
    DATABASE_URL: str = f"sqlite:///{BASE_DIR / 'mira.db'}"

    # Authentication
    SECRET_KEY: str = "CHANGE-THIS-TO-A-RANDOM-SECRET-KEY"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours

    # Encryption key for API keys at rest
    ENCRYPTION_KEY: str = "CHANGE-THIS-TO-A-RANDOM-ENCRYPTION-KEY"

    # Whisper
    WHISPER_MODEL_SIZE: str = "base"
    WHISPER_DEVICE: str = "cpu"
    WHISPER_COMPUTE_TYPE: str = "int8"
    WHISPER_MODELS_DIR: str = str(WHISPER_MODELS_DIR)

    # Piper TTS
    PIPER_VOICES_DIR: str = str(PIPER_VOICES_DIR)
    PIPER_DEFAULT_VOICE: str = "en_US-amy-medium"

    model_config = {
        "env_file": str(BASE_DIR / ".env"),
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


@lru_cache()
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
