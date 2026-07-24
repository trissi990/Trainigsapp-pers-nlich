from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Request
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.integrations import garmin, strava
from app.models import Activity, HealthMetric, PlanDay

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

METRIC_LABELS = {
    "resting_heart_rate": "Ruhepuls (Apple Health)",
    "heart_rate_variability": "HRV (Apple Health)",
    "sleep_analysis": "Schlaf (Std.)",
    "active_energy": "Aktive Energie (kcal)",
    "weight_body_mass": "Körpergewicht (kg)",
    "step_count": "Schritte",
    "garmin_vo2max": "VO2max-Schätzung (Garmin)",
    "garmin_training_load": "Training Load (Garmin)",
    "garmin_body_battery": "Body Battery (Garmin)",
    "garmin_hrv": "HRV (Garmin)",
    "garmin_resting_hr": "Ruhepuls (Garmin)",
}


@router.get("/")
def dashboard(request: Request, session: Session = Depends(get_session)):
    activities = session.execute(
        select(Activity)
        .where(Activity.duplicate_of_id.is_(None))
        .order_by(Activity.start_time.desc())
        .limit(10)
    ).scalars().all()

    latest_metrics = []
    for metric_type, label in METRIC_LABELS.items():
        row = session.execute(
            select(HealthMetric)
            .where(HealthMetric.metric_type == metric_type)
            .order_by(HealthMetric.date.desc())
            .limit(1)
        ).scalars().first()
        if row:
            latest_metrics.append(
                {"label": label, "value": row.value, "unit": row.unit, "date": row.date}
            )

    today = dt.date.today()
    upcoming_plan = session.execute(
        select(PlanDay)
        .where(PlanDay.date >= today)
        .order_by(PlanDay.date.asc())
        .limit(5)
    ).scalars().all()

    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "activities": activities,
            "latest_metrics": latest_metrics,
            "upcoming_plan": upcoming_plan,
            "strava_connected": strava.is_connected(session),
            "garmin_connected": garmin.is_connected(),
        },
    )
