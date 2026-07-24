from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Goal

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


@router.get("/ziele")
def list_goals(request: Request, session: Session = Depends(get_session)):
    goals = session.execute(
        select(Goal).where(Goal.is_active.is_(True)).order_by(Goal.race_date.asc().nulls_last())
    ).scalars().all()
    return templates.TemplateResponse(request, "goals.html", {"goals": goals})


@router.post("/ziele")
def create_goal(
    title: str = Form(...),
    sport_type: str = Form("Lauf"),
    race_date: str = Form(""),
    target_description: str = Form(""),
    weekly_hours_target: float = Form(6.0),
    notes: str = Form(""),
    session: Session = Depends(get_session),
):
    parsed_date = dt.date.fromisoformat(race_date) if race_date else None
    goal = Goal(
        title=title,
        sport_type=sport_type,
        race_date=parsed_date,
        target_description=target_description,
        weekly_hours_target=weekly_hours_target,
        notes=notes,
    )
    session.add(goal)
    session.commit()
    return RedirectResponse("/ziele", status_code=303)


@router.post("/ziele/{goal_id}/loeschen")
def delete_goal(goal_id: int, session: Session = Depends(get_session)):
    goal = session.get(Goal, goal_id)
    if goal:
        goal.is_active = False
        session.commit()
    return RedirectResponse("/ziele", status_code=303)
