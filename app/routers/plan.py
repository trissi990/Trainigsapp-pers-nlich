from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Request
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import PlanDay

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


@router.get("/plan")
def plan_view(request: Request, session: Session = Depends(get_session)):
    start = dt.date.today() - dt.timedelta(days=7)
    plan_days = session.execute(
        select(PlanDay).where(PlanDay.date >= start).order_by(PlanDay.date.asc())
    ).scalars().all()
    return templates.TemplateResponse(
        request, "plan.html", {"plan_days": plan_days}
    )
