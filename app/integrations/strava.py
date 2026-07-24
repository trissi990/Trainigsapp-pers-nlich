"""
Strava-Anbindung ueber die offizielle Strava-API (OAuth) mit der Bibliothek
"stravalib". Kein Webhook noetig - wir fragen einfach regelmaessig
("Polling") nach neuen Aktivitaeten seit dem letzten Abruf.

Ablauf:
1. Einmalig im Browser unter /strava/verbinden auf "Verbinden" klicken.
2. Strava fragt nach deiner Erlaubnis und leitet zurueck auf /strava/callback.
3. Von da an ruft der Scheduler (app/scheduler.py) regelmaessig
   sync_activities() auf, um neue Aktivitaeten zu holen.
"""
from __future__ import annotations

import datetime as dt
import json
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session
from stravalib.client import Client
from stravalib.model import SummaryActivity

from app.config import settings
from app.models import Activity, ActivitySource, StravaToken

logger = logging.getLogger(__name__)

REDIRECT_PATH = "/strava/callback"
SCOPES = ["read", "activity:read_all"]

# Beim allerersten Sync gibt es noch keinen "letzten Abruf" - dann holen wir
# Aktivitaeten der letzten N Tage, um nicht die komplette Strava-Historie
# auf einmal zu importieren.
INITIAL_LOOKBACK_DAYS = 60


def get_authorization_url(state: str) -> str:
    client = Client()
    return client.authorization_url(
        client_id=int(settings.strava_client_id),
        redirect_uri=settings.app_base_url + REDIRECT_PATH,
        scope=SCOPES,
        state=state,
    )


def _save_token(session: Session, access_token: str, refresh_token: str, expires_at: int) -> StravaToken:
    token = session.execute(select(StravaToken)).scalars().first()
    if token is None:
        token = StravaToken(access_token="", refresh_token="", expires_at=dt.datetime.utcnow())
        session.add(token)
    token.access_token = access_token
    token.refresh_token = refresh_token
    token.expires_at = dt.datetime.utcfromtimestamp(expires_at)
    session.commit()
    return token


def exchange_code_for_token(session: Session, code: str) -> None:
    """Wird von der /strava/callback-Route nach der Strava-Zustimmung aufgerufen."""
    client = Client()
    token_info = client.exchange_code_for_token(
        client_id=int(settings.strava_client_id),
        client_secret=settings.strava_client_secret,
        code=code,
    )
    _save_token(
        session,
        token_info["access_token"],
        token_info["refresh_token"],
        token_info["expires_at"],
    )


def is_connected(session: Session) -> bool:
    return session.execute(select(StravaToken)).scalars().first() is not None


def _get_valid_client(session: Session) -> tuple[Client, StravaToken] | None:
    token = session.execute(select(StravaToken)).scalars().first()
    if token is None:
        return None

    # Etwas Puffer (5 Minuten) einplanen, damit der Token waehrend des
    # Requests nicht mitten drin abläuft.
    if token.expires_at <= dt.datetime.utcnow() + dt.timedelta(minutes=5):
        client = Client()
        token_info = client.refresh_access_token(
            client_id=int(settings.strava_client_id),
            client_secret=settings.strava_client_secret,
            refresh_token=token.refresh_token,
        )
        token = _save_token(
            session,
            token_info["access_token"],
            token_info["refresh_token"],
            token_info["expires_at"],
        )

    client = Client(access_token=token.access_token)
    return client, token


def _map_sport_type(activity: SummaryActivity) -> str:
    sport_type = activity.sport_type
    return str(sport_type.root) if sport_type is not None else str(activity.type or "Sonstiges")


def _activity_to_model(activity: SummaryActivity) -> Activity:
    distance_m = float(activity.distance) if activity.distance is not None else 0.0
    duration_s = int(activity.moving_time) if activity.moving_time is not None else 0
    elevation_m = float(activity.total_elevation_gain) if activity.total_elevation_gain else 0.0

    return Activity(
        source=ActivitySource.strava,
        external_id=str(activity.id),
        name=activity.name or "",
        sport_type=_map_sport_type(activity),
        start_time=activity.start_date.replace(tzinfo=None) if activity.start_date else dt.datetime.utcnow(),
        duration_s=duration_s,
        distance_m=distance_m,
        elevation_gain_m=elevation_m,
        avg_hr=activity.average_heartrate,
        max_hr=activity.max_heartrate,
        # Kalorien liefert Strava in der Kurzuebersicht nicht direkt; bei
        # Aktivitaeten mit Leistungsmesser ist "kilojoules" eine brauchbare
        # Naeherung fuer den Kalorienverbrauch.
        calories=float(activity.kilojoules) if activity.kilojoules else None,
        avg_power_w=activity.average_watts,
        raw_json=json.dumps(activity.model_dump(mode="json", exclude={"bound_client", "athlete", "map"})),
    )


def sync_activities(session: Session) -> int:
    """Holt neue Aktivitaeten von Strava und speichert sie. Gibt die Anzahl
    neu gespeicherter Aktivitaeten zurueck."""
    result = _get_valid_client(session)
    if result is None:
        logger.info("Strava ist noch nicht verbunden - ueberspringe Sync.")
        return 0
    client, token = result

    after = token.last_synced_at or (dt.datetime.utcnow() - dt.timedelta(days=INITIAL_LOOKBACK_DAYS))

    new_count = 0
    for activity in client.get_activities(after=after):
        external_id = str(activity.id)
        exists = session.execute(
            select(Activity).where(
                Activity.source == ActivitySource.strava,
                Activity.external_id == external_id,
            )
        ).scalars().first()
        if exists:
            continue
        session.add(_activity_to_model(activity))
        new_count += 1

    token.last_synced_at = dt.datetime.utcnow()
    session.commit()

    if new_count:
        from app.integrations.dedupe import merge_activities

        merge_activities(session)

    logger.info("Strava-Sync: %s neue Aktivitaet(en).", new_count)
    return new_count
