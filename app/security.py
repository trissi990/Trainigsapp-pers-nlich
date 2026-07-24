"""
Hilfsfunktionen fuer den sicheren Umgang mit Zugangsdaten und Links.

- Passwoerter (Garmin, iCloud-App-Passwort) liegen NIE im Klartext im Code
  oder in der .env-Datei, sondern im Windows-Credential-Manager. Der Zugriff
  darauf laeuft ueber die Bibliothek "keyring".
- Check-in-Links in E-Mails werden signiert (itsdangerous), damit niemand
  einfach eine URL raten und in deinem Namen einen Check-in abschicken kann.
"""
from __future__ import annotations

import keyring
from itsdangerous import BadSignature, URLSafeTimedSerializer

from app.config import settings

_KEYRING_SERVICE = "trainingsapp"


def get_garmin_password() -> str | None:
    return keyring.get_password(_KEYRING_SERVICE + "_garmin", settings.garmin_email)


def set_garmin_password(password: str) -> None:
    keyring.set_password(_KEYRING_SERVICE + "_garmin", settings.garmin_email, password)


def get_icloud_app_password() -> str | None:
    return keyring.get_password(_KEYRING_SERVICE + "_icloud", settings.email_address)


def set_icloud_app_password(password: str) -> None:
    keyring.set_password(_KEYRING_SERVICE + "_icloud", settings.email_address, password)


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.secret_key, salt="checkin-link")


def make_checkin_token(plan_day_id: int, status: str) -> str:
    """Erzeugt ein signiertes Token fuer einen Check-in-Link in der Mail."""
    return _serializer().dumps({"plan_day_id": plan_day_id, "status": status})


def read_checkin_token(token: str, max_age_seconds: int = 60 * 60 * 24 * 7) -> dict | None:
    """Liest ein Check-in-Token. Gibt None zurueck, wenn ungueltig/abgelaufen."""
    try:
        return _serializer().loads(token, max_age=max_age_seconds)
    except BadSignature:
        return None
