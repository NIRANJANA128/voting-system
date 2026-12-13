"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    """Base configuration driven entirely by environment variables."""

    SECRET_KEY: str = os.environ.get("SECRET_KEY") or "dev-only-change-in-production"
    APP_BASE_URL: str = os.environ.get("APP_BASE_URL", "http://127.0.0.1:5000").rstrip("/")

    # Database configuration
    DB_BACKEND: str = os.environ.get("DB_BACKEND", "mysql").strip().lower()
    DB_HOST: str = os.environ.get("DB_HOST", "127.0.0.1")
    DB_PORT: int = int(os.environ.get("DB_PORT", "3306"))
    DB_USER: str = os.environ.get("DB_USER", "root")
    DB_PASSWORD: str = os.environ.get("DB_PASSWORD", "")
    DB_NAME: str = os.environ.get("DB_NAME", "securevote_db")
    SQLITE_PATH: str = os.environ.get("SQLITE_PATH", ":memory:")

    # Session & Cookie Security
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"
    SESSION_COOKIE_SECURE: bool = _as_bool(os.environ.get("SESSION_COOKIE_SECURE"), False)
    PERMANENT_SESSION_LIFETIME: timedelta = timedelta(hours=4)

    # SMTP Configuration
    MAIL_SERVER: str = os.environ.get("MAIL_SERVER", "smtp.gmail.com")
    MAIL_PORT: int = int(os.environ.get("MAIL_PORT", "587"))
    MAIL_USE_TLS: bool = _as_bool(os.environ.get("MAIL_USE_TLS"), True)
    MAIL_USE_SSL: bool = _as_bool(os.environ.get("MAIL_USE_SSL"), False)
    MAIL_USERNAME: str = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD: str = os.environ.get("MAIL_PASSWORD", "")
    MAIL_DEFAULT_SENDER_NAME: str = os.environ.get(
        "MAIL_DEFAULT_SENDER_NAME", "SecureVote Election Portal"
    )
    MAIL_DEFAULT_SENDER_EMAIL: str = os.environ.get(
        "MAIL_DEFAULT_SENDER_EMAIL", MAIL_USERNAME or "noreply@securevote.local"
    )
    MAIL_SUPPRESS_SEND: bool = _as_bool(os.environ.get("MAIL_SUPPRESS_SEND"), False)

    # Uploads
    UPLOAD_FOLDER: str = str(BASE_DIR / "app" / "static" / "uploads" / "candidates")
    MAX_CONTENT_LENGTH: int = int(os.environ.get("MAX_CONTENT_LENGTH_MB", "2")) * 1024 * 1024
    ALLOWED_IMAGE_EXTENSIONS: frozenset[str] = frozenset({"png", "jpg", "jpeg", "webp"})
