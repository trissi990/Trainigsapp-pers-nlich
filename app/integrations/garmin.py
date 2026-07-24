"""
Garmin-Connect-Anbindung.

Garmin bietet fuer Privatnutzer keine offiziell zugaengliche Developer-API.
Wir nutzen daher bewusst (nach Ruecksprache) die inoffizielle Bibliothek
"garminconnect", die sich mit den normalen Garmin-Zugangsdaten anmeldet und
dieselben Endpunkte wie die Garmin-Connect-App verwendet. Das ist nicht
offiziell unterstuetzt - Garmin kann Details jederzeit aendern.

Konsequenzen fuer diesen Code:
- Wir loggen uns EINMALIG interaktiv ein (siehe scripts/garmin_login.py),
  damit z.B. eine Zwei-Faktor-Abfrage beantwortet werden kann. Die
  Session-Tokens werden danach in data/garmin_tokens gespeichert und im
  Hintergrund automatisch erneuert - der Scheduler muss sich NICHT jedes
  Mal neu anmelden.
- Viele Detail-Endpunkte (Training Load, VO2max, Body Battery, HRV) liefern
  tief verschachtelte, undokumentierte JSON-Strukturen, die sich zwischen
  Garmin-Versionen leicht aendern koennen. Statt fest codierter Pfade nutzen
  wir deshalb eine tolerante Suchfunktion (_search_numeric), die einen
  passenden Zahlenwert anhand des Feldnamens sucht, egal wie tief er
  verschachtelt ist. Wird ein Feld nicht gefunden, wird es einfach
  uebersprungen statt die ganze Synchronisation abzubrechen.
"""
from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path

from garminconnect import (
    Garmin,
    GarminConnectAuthenticationError,
    GarminConnectConnectionError,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import DATA_DIR, settings
from app.models import Activity, ActivitySource, HealthMetric
from app.security import get_garmin_password

logger = logging.getLogger(__name__)

TOKENSTORE_DIR = DATA_DIR / "garmin_tokens"
ACTIVITY_LOOKBACK_DAYS = 14
METRICS_LOOKBACK_DAYS = 7


def is_connected() -> bool:
    return TOKENSTORE_DIR.exists() and any(TOKENSTORE_DIR.iterdir())


def get_client(prompt_mfa=None) -> Garmin:
    """Meldet sich bei Garmin Connect an. Nutzt zwischengespeicherte Tokens,
    wenn vorhanden - sonst Benutzername/Passwort. `prompt_mfa` wird nur bei
    der einmaligen, interaktiven Anmeldung gebraucht (siehe
    scripts/setup_credentials.py); im Hintergrundbetrieb sind die Tokens
    normalerweise schon vorhanden und es kommt nicht zu einer MFA-Abfrage."""
    client = Garmin(
        email=settings.garmin_email,
        password=get_garmin_password(),
        prompt_mfa=prompt_mfa,
    )
    TOKENSTORE_DIR.parent.mkdir(parents=True, exist_ok=True)
    client.login(tokenstore=str(TOKENSTORE_DIR))
    return client


def interactive_login() -> None:
    """Fuehrt die einmalige, interaktive Anmeldung im Terminal durch
    (fragt bei Bedarf nach einem Zwei-Faktor-Code) und speichert die
    Session-Tokens dauerhaft unter data/garmin_tokens."""
    get_client(prompt_mfa=lambda: input("Garmin-Zwei-Faktor-Code eingeben: "))


def _search_numeric(data, *required_substrings: str) -> float | None:
    """Durchsucht eine verschachtelte dict/list-Struktur nach dem ersten
    Zahlenwert, dessen voller Pfad (alle Schluessel von der Wurzel bis zum
    Wert, aneinandergehaengt) alle angegebenen Teilstrings enthaelt
    (Gross-/Kleinschreibung egal). Das findet z.B. auch Werte, die in
    "{'weeklyTrainingLoad': {'value': 321}}" stecken. Gibt None zurueck,
    wenn nichts passt."""
    required = [s.lower() for s in required_substrings]
    result: list[float] = []

    def visit(node, path: str) -> None:
        if result:
            return
        if isinstance(node, dict):
            for key, value in node.items():
                visit(value, path + str(key).lower())
        elif isinstance(node, list):
            for item in node:
                visit(item, path)
        elif isinstance(node, (int, float)) and not isinstance(node, bool):
            if all(s in path for s in required):
                result.append(float(node))

    visit(data, "")
    return result[0] if result else None


def _upsert_health_metric(session: Session, metric_type: str, date: dt.date, value: float, unit: str) -> None:
    existing = session.execute(
        select(HealthMetric).where(HealthMetric.metric_type == metric_type, HealthMetric.date == date)
    ).scalars().first()
    if existing:
        existing.value = value
        existing.unit = unit
    else:
        session.add(HealthMetric(metric_type=metric_type, date=date, value=value, unit=unit, source_file="garmin"))


def _sync_daily_metrics(session: Session, client: Garmin) -> None:
    today = dt.date.today()
    for offset in range(METRICS_LOOKBACK_DAYS + 1):
        date = today - dt.timedelta(days=offset)
        date_str = date.isoformat()

        try:
            max_metrics = client.get_max_metrics(date_str)
            vo2max = _search_numeric(max_metrics, "vo2max", "value")
            if vo2max:
                _upsert_health_metric(session, "garmin_vo2max", date, vo2max, "ml/kg/min")
        except Exception as exc:  # Endpunkt ist optional/instabil - nicht fatal
            logger.debug("Garmin get_max_metrics(%s) fehlgeschlagen: %s", date_str, exc)

        try:
            training_status = client.get_training_status(date_str)
            load = _search_numeric(training_status, "acute", "trainingload") or _search_numeric(
                training_status, "trainingload"
            )
            if load:
                _upsert_health_metric(session, "garmin_training_load", date, load, "")
        except Exception as exc:
            logger.debug("Garmin get_training_status(%s) fehlgeschlagen: %s", date_str, exc)

        try:
            hrv = client.get_hrv_data(date_str)
            hrv_value = _search_numeric(hrv, "lastnight", "avg") or _search_numeric(hrv, "weekly", "avg")
            if hrv_value:
                _upsert_health_metric(session, "garmin_hrv", date, hrv_value, "ms")
        except Exception as exc:
            logger.debug("Garmin get_hrv_data(%s) fehlgeschlagen: %s", date_str, exc)

        try:
            stats = client.get_stats(date_str)
            body_battery = _search_numeric(stats, "bodybattery", "recent")
            if body_battery:
                _upsert_health_metric(session, "garmin_body_battery", date, body_battery, "")
            resting_hr = _search_numeric(stats, "resting", "heartrate")
            if resting_hr:
                _upsert_health_metric(session, "garmin_resting_hr", date, resting_hr, "bpm")
        except Exception as exc:
            logger.debug("Garmin get_stats(%s) fehlgeschlagen: %s", date_str, exc)

    session.commit()


def _parse_garmin_datetime(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    try:
        return dt.datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def _activity_dict_to_model(raw: dict) -> Activity:
    activity_type = (raw.get("activityType") or {}).get("typeKey", "sonstiges")
    start_time = _parse_garmin_datetime(raw.get("startTimeGMT")) or dt.datetime.utcnow()

    return Activity(
        source=ActivitySource.garmin,
        external_id=str(raw.get("activityId")),
        name=raw.get("activityName") or "",
        sport_type=activity_type,
        start_time=start_time,
        duration_s=int(raw.get("duration") or 0),
        distance_m=float(raw.get("distance") or 0.0),
        elevation_gain_m=float(raw.get("elevationGain") or 0.0),
        avg_hr=raw.get("averageHR"),
        max_hr=raw.get("maxHR"),
        calories=raw.get("calories"),
        avg_power_w=raw.get("averagePower"),
        training_load=_search_numeric(raw, "trainingload"),
        vo2max_estimate=_search_numeric(raw, "vo2max"),
    )


def sync_activities(session: Session) -> int:
    """Holt neue Aktivitaeten und Tagesmetriken (VO2max, Training Load,
    Body Battery, HRV) von Garmin Connect. Gibt die Anzahl neu gespeicherter
    Aktivitaeten zurueck."""
    if not settings.garmin_email or not get_garmin_password():
        logger.info("Garmin ist noch nicht eingerichtet - ueberspringe Sync.")
        return 0

    try:
        client = get_client()
    except (GarminConnectAuthenticationError, GarminConnectConnectionError) as exc:
        logger.warning(
            "Garmin-Anmeldung fehlgeschlagen (%s). Bitte einmalig "
            "'python scripts/garmin_login.py' ausfuehren.", exc,
        )
        return 0

    today = dt.date.today()
    start = (today - dt.timedelta(days=ACTIVITY_LOOKBACK_DAYS)).isoformat()

    new_count = 0
    for raw in client.get_activities_by_date(start, today.isoformat()):
        external_id = str(raw.get("activityId"))
        exists = session.execute(
            select(Activity).where(
                Activity.source == ActivitySource.garmin,
                Activity.external_id == external_id,
            )
        ).scalars().first()
        if exists:
            continue
        session.add(_activity_dict_to_model(raw))
        new_count += 1

    session.commit()

    _sync_daily_metrics(session, client)

    if new_count:
        from app.integrations.dedupe import merge_activities

        merge_activities(session)

    logger.info("Garmin-Sync: %s neue Aktivitaet(en).", new_count)
    return new_count
