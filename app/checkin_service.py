"""
Gemeinsame Logik zum Speichern eines Check-ins - wird sowohl vom Web-Formular
(app/routers/checkin.py) als auch vom E-Mail-Antwort-Import
(app/email_flow/receiver.py) genutzt.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import CheckIn, CheckInSource, PlanDay, PlanStatus

STATUS_LABELS = {
    PlanStatus.erledigt: "Erledigt wie geplant",
    PlanStatus.teilweise: "Teilweise / anders gemacht",
    PlanStatus.ausgefallen: "Ausgefallen",
}


def apply_checkin(
    session: Session,
    plan_day_id: int | None,
    status: PlanStatus,
    comment: str,
    source: CheckInSource,
) -> None:
    checkin = CheckIn(plan_day_id=plan_day_id, status=status, comment=comment, source=source)
    session.add(checkin)
    if plan_day_id:
        plan_day = session.get(PlanDay, plan_day_id)
        if plan_day:
            plan_day.status = status
    session.commit()
