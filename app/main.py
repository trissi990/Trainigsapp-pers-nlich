from __future__ import annotations

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.db import init_db
from app.routers import checkin, dashboard, goals, plan, strava_auth

app = FastAPI(title="Trainings- & Ernährungs-App")

app.mount("/static", StaticFiles(directory="app/static"), name="static")

app.include_router(dashboard.router)
app.include_router(plan.router)
app.include_router(goals.router)
app.include_router(checkin.router)
app.include_router(strava_auth.router)


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    # Der Scheduler (regelmaessiges Abrufen von Strava/Garmin/Health-Dateien,
    # taeglicher E-Mail-Versand, Plan-Neuberechnung) wird in app/scheduler.py
    # gestartet, sobald diese Bausteine gebaut sind.
    from app.scheduler import start_scheduler

    start_scheduler()
