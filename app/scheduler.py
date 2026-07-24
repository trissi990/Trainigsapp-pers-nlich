"""
Verdrahtet alle wiederkehrenden Aufgaben (Strava/Garmin/Health-Import,
taeglicher E-Mail-Versand, Plan-Neuberechnung) ueber APScheduler.

Wird schrittweise befuellt, sobald die einzelnen Bausteine existieren.
"""
from __future__ import annotations

from apscheduler.schedulers.background import BackgroundScheduler

from app.config import settings

_scheduler: BackgroundScheduler | None = None


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        return
    _scheduler = BackgroundScheduler(timezone=settings.timezone)
    _scheduler.start()
