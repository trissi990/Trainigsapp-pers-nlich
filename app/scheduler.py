"""
Verdrahtet alle wiederkehrenden Aufgaben ueber APScheduler, der einfach im
selben Python-Prozess wie die Web-App laeuft. Kein separates Cron-Setup
noetig - die App kuemmert sich beim Start selbst darum.

Jobs:
- Datenabgleich (Strava, Garmin, Apple Health, Trainingsplan-Neuberechnung):
  alle 2 Stunden.
- Tägliche E-Mail (Rückfrage, Essensvorschlag, Plan-Ausblick): einmal pro Tag
  zur in .env konfigurierten Uhrzeit (DAILY_EMAIL_HOUR/MINUTE).
- Antwort-Mails abrufen: alle 15 Minuten.
"""
from __future__ import annotations

import datetime as dt
import logging
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler

from app.config import settings
from app.db import SessionLocal

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None


def job_sync_data() -> None:
    from app.integrations import apple_health, garmin, strava
    from app.planning.trainingsplan import regenerate_plan

    session = SessionLocal()
    try:
        strava.sync_activities(session)
        garmin.sync_activities(session)
        apple_health.import_new_files(session)
        regenerate_plan(session)
    except Exception:
        logger.exception("Fehler beim Datenabgleich (Strava/Garmin/Health/Plan).")
    finally:
        session.close()


def job_send_daily_email() -> None:
    from app.email_flow.sender import send_daily_email

    session = SessionLocal()
    try:
        send_daily_email(session)
    except Exception:
        logger.exception("Fehler beim Versand der täglichen E-Mail.")
    finally:
        session.close()


def job_check_replies() -> None:
    from app.email_flow.receiver import check_replies

    session = SessionLocal()
    try:
        check_replies(session)
    except Exception:
        logger.exception("Fehler beim Abrufen der E-Mail-Antworten.")
    finally:
        session.close()


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        return

    _scheduler = BackgroundScheduler(timezone=settings.timezone)
    _scheduler.add_job(job_sync_data, "interval", hours=2, id="sync_data")
    # Einmal kurz nach dem Start laufen lassen, damit man nicht bis zu 2 Std.
    # auf die ersten Daten warten muss. Zeitzonen-bewusst (muss zur Zeitzone
    # des Schedulers passen, sonst wird der Job faelschlich als "verpasst"
    # markiert und sofort ausgefuehrt statt in 10 Sekunden).
    now_tz_aware = dt.datetime.now(tz=ZoneInfo(settings.timezone))
    _scheduler.add_job(
        job_sync_data, "date", run_date=now_tz_aware + dt.timedelta(seconds=10), id="sync_data_initial"
    )
    _scheduler.add_job(
        job_send_daily_email,
        "cron",
        hour=settings.daily_email_hour,
        minute=settings.daily_email_minute,
        id="send_daily_email",
    )
    _scheduler.add_job(job_check_replies, "interval", minutes=15, id="check_replies")
    _scheduler.start()
    logger.info("Scheduler gestartet: Datenabgleich alle 2 Std., Mail täglich um %02d:%02d, Antworten alle 15 Min.",
                settings.daily_email_hour, settings.daily_email_minute)
