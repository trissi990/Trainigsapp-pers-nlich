from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Form, Request
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.checkin_service import STATUS_LABELS, apply_checkin
from app.db import get_session
from app.models import CheckIn, CheckInSource, PlanDay, PlanStatus
from app.security import read_checkin_token

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


@router.get("/checkin")
def checkin_form(request: Request, session: Session = Depends(get_session)):
    start = dt.date.today() - dt.timedelta(days=3)
    end = dt.date.today() + dt.timedelta(days=1)
    plan_days = session.execute(
        select(PlanDay)
        .where(PlanDay.date >= start, PlanDay.date <= end)
        .order_by(PlanDay.date.desc())
    ).scalars().all()

    recent_checkins = session.execute(
        select(CheckIn).order_by(CheckIn.created_at.desc()).limit(10)
    ).scalars().all()

    return templates.TemplateResponse(
        request,
        "checkin.html",
        {"plan_days": plan_days, "recent_checkins": recent_checkins},
    )


@router.post("/checkin")
def checkin_submit(
    plan_day_id: int = Form(...),
    status: PlanStatus = Form(...),
    comment: str = Form(""),
    session: Session = Depends(get_session),
):
    apply_checkin(session, plan_day_id, status, comment, CheckInSource.web)
    from fastapi.responses import RedirectResponse

    return RedirectResponse("/checkin", status_code=303)


@router.get("/checkin/link/{token}")
def checkin_via_link(token: str, request: Request, session: Session = Depends(get_session)):
    """Wird aufgerufen, wenn du in der taeglichen E-Mail auf einen der
    Antwort-Buttons klickst (funktioniert nur im selben Heimnetz wie der
    Rechner, auf dem die App laeuft)."""
    data = read_checkin_token(token)
    if not data:
        return templates.TemplateResponse(
            request, "checkin_confirm.html", {"success": False}
        )

    status = PlanStatus(data["status"])
    apply_checkin(session, data.get("plan_day_id"), status, "", CheckInSource.email)
    return templates.TemplateResponse(
        request,
        "checkin_confirm.html",
        {"success": True, "status_label": STATUS_LABELS[status]},
    )
