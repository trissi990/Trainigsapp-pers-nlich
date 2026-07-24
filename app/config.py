"""
Zentrale Konfiguration der App.

Alles wird aus einer .env-Datei im Projekt-Hauptordner geladen (siehe .env.example).
Geheime Zugangsdaten (Passwoerter) stehen NICHT hier, sondern im Windows-
Credential-Manager (siehe app/security.py und scripts/setup_credentials.py).
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

load_dotenv(BASE_DIR / ".env")


def _get(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


class Settings:
    # Strava
    strava_client_id: str = _get("STRAVA_CLIENT_ID")
    strava_client_secret: str = _get("STRAVA_CLIENT_SECRET")

    # Garmin
    garmin_email: str = _get("GARMIN_EMAIL")

    # Apple Health
    apple_health_export_dir: str = _get("APPLE_HEALTH_EXPORT_DIR")

    # E-Mail
    smtp_host: str = _get("SMTP_HOST", "smtp.mail.me.com")
    smtp_port: int = int(_get("SMTP_PORT", "587"))
    imap_host: str = _get("IMAP_HOST", "imap.mail.me.com")
    imap_port: int = int(_get("IMAP_PORT", "993"))
    email_address: str = _get("EMAIL_ADDRESS")
    email_to: str = _get("EMAIL_TO") or _get("EMAIL_ADDRESS")

    # App
    app_base_url: str = _get("APP_BASE_URL", "http://localhost:8000")
    daily_email_hour: int = int(_get("DAILY_EMAIL_HOUR", "7"))
    daily_email_minute: int = int(_get("DAILY_EMAIL_MINUTE", "0"))
    secret_key: str = _get("SECRET_KEY", "unsicherer-standard-schluessel-bitte-aendern")
    timezone: str = _get("TIMEZONE", "Europe/Berlin")

    # Datenbank
    database_path: Path = DATA_DIR / "app.db"
    database_url: str = f"sqlite:///{database_path}"


settings = Settings()
