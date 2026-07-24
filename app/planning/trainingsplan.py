"""
Regelbasierte Trainingsplan-Erstellung/-Anpassung.

Kein Machine Learning, keine Blackbox - nur nachvollziehbare Regeln, damit du
als Alleinbetreuer der App jederzeit verstehst und anpassen kannst, warum der
Plan etwas vorschlaegt. Jeder generierte Plan-Tag bekommt einen kurzen
Klartext-Grund (generation_reason), der auch auf der Plan-Seite angezeigt wird.

Grundidee:
1. Trainingsbelastung der letzten Wochen aus den (deduplizierten) Aktivitaeten
   berechnen und daraus ein "Acute:Chronic Workload Ratio" (ACWR) bilden -
   ein in der Sportwissenschaft gebraeuchliches, einfaches Mass dafuer, ob die
   Belastung der letzten 7 Tage im Verhaeltnis zu den letzten 4 Wochen zu hoch
   oder zu niedrig ist.
2. Erholungssignale aus Apple Health / Garmin (Ruhepuls, HRV, Schlaf)
   zusammenfassen zu einem einfachen Erholungs-Score.
3. Ein Wochen-Grundgeruest (abhaengig vom Ziel) wird anhand von ACWR,
   Erholungs-Score und dem letzten Check-in (z.B. Einheit ausgefallen) nach
   oben oder unten angepasst.

Das ist bewusst einfach gehalten und ersetzt keinen echten Trainer - aber es
reagiert nachvollziehbar auf das, was tatsaechlich passiert ist, statt ein
starres Template stur durchzuziehen.
"""
from __future__ import annotations

import datetime as dt
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Activity, Goal, HealthMetric, PlanDay, PlanStatus, SessionType

LOAD_LOOKBACK_DAYS = 28
ACUTE_WINDOW_DAYS = 7
RECOVERY_LOOKBACK_DAYS = 28

BASE_DURATION_MIN = {
    SessionType.ruhe: 0,
    SessionType.locker: 40,
    SessionType.intervalle: 50,
    SessionType.lang: 90,
    SessionType.kraft: 45,
    SessionType.wettkampf: 60,
}

BASE_DESCRIPTION = {
    SessionType.ruhe: "Ruhetag",
    SessionType.locker: "Lockerer Dauerlauf",
    SessionType.intervalle: "Intervalle (z.B. 6x800m zügig, Trabpausen)",
    SessionType.lang: "Langer Dauerlauf, ruhiges Tempo",
    SessionType.kraft: "Krafttraining / Hyrox-Elemente",
    SessionType.wettkampf: "Wettkampftag",
}

# Wochen-Grundgeruest: Montag=0 ... Sonntag=6
DEFAULT_WEEKLY_TEMPLATE = {
    0: SessionType.ruhe,
    1: SessionType.intervalle,
    2: SessionType.locker,
    3: SessionType.kraft,
    4: SessionType.locker,
    5: SessionType.kraft,
    6: SessionType.lang,
}


def get_primary_goal(session: Session) -> Goal | None:
    goals = session.execute(
        select(Goal).where(Goal.is_active.is_(True))
    ).scalars().all()
    if not goals:
        return None
    with_date = [g for g in goals if g.race_date and g.race_date >= dt.date.today()]
    if with_date:
        return min(with_date, key=lambda g: g.race_date)
    return goals[0]


def _daily_loads(session: Session) -> dict[dt.date, float]:
    since = dt.datetime.utcnow() - dt.timedelta(days=LOAD_LOOKBACK_DAYS)
    activities = session.execute(
        select(Activity).where(
            Activity.duplicate_of_id.is_(None), Activity.start_time >= since
        )
    ).scalars().all()

    loads: dict[dt.date, float] = defaultdict(float)
    for activity in activities:
        duration_min = activity.duration_s / 60
        # Garmins Training-Load-Wert ist die genauere Belastungskennzahl, falls
        # vorhanden. Sonst grobe Naeherung: Trainingsdauer in Minuten.
        load = activity.training_load if activity.training_load is not None else duration_min
        loads[activity.start_time.date()] += load
    return loads


def compute_acwr(loads: dict[dt.date, float]) -> float | None:
    today = dt.date.today()
    acute = sum(loads.get(today - dt.timedelta(days=i), 0.0) for i in range(ACUTE_WINDOW_DAYS))
    chronic_total = sum(loads.get(today - dt.timedelta(days=i), 0.0) for i in range(LOAD_LOOKBACK_DAYS))
    chronic_weekly_avg = chronic_total / (LOAD_LOOKBACK_DAYS / ACUTE_WINDOW_DAYS)
    if chronic_weekly_avg <= 0:
        return None
    return acute / chronic_weekly_avg


def _metric_history(session: Session, metric_types: list[str], days: int) -> list[HealthMetric]:
    since = dt.date.today() - dt.timedelta(days=days)
    return session.execute(
        select(HealthMetric)
        .where(HealthMetric.metric_type.in_(metric_types), HealthMetric.date >= since)
        .order_by(HealthMetric.date.asc())
    ).scalars().all()


def compute_recovery_score(session: Session) -> tuple[int, list[str]]:
    """Einfacher Erholungs-Score zwischen -3 (schlecht erholt) und +3 (gut
    erholt), zusammen mit einer Liste von Begruendungen fuer die Anzeige."""
    score = 0
    reasons: list[str] = []

    hrv_rows = _metric_history(session, ["garmin_hrv", "heart_rate_variability"], RECOVERY_LOOKBACK_DAYS)
    if len(hrv_rows) >= 2:
        latest = hrv_rows[-1].value
        avg = sum(r.value for r in hrv_rows[:-1]) / len(hrv_rows[:-1])
        if latest >= avg:
            score += 1
        else:
            score -= 1
            reasons.append("HRV unter dem Schnitt der letzten Wochen")

    rhr_rows = _metric_history(session, ["garmin_resting_hr", "resting_heart_rate"], RECOVERY_LOOKBACK_DAYS)
    if len(rhr_rows) >= 2:
        latest = rhr_rows[-1].value
        avg = sum(r.value for r in rhr_rows[:-1]) / len(rhr_rows[:-1])
        if latest <= avg:
            score += 1
        else:
            score -= 1
            reasons.append("Ruhepuls über dem Schnitt der letzten Wochen")

    sleep_rows = _metric_history(session, ["sleep_analysis"], 3)
    if sleep_rows:
        last_sleep = sleep_rows[-1].value
        if last_sleep >= 7:
            score += 1
        elif last_sleep < 6:
            score -= 1
            reasons.append(f"nur {last_sleep:.1f} Std. Schlaf letzte Nacht")

    return score, reasons


def _latest_checkin_status(session: Session, before: dt.date) -> PlanStatus | None:
    plan_day = session.execute(
        select(PlanDay).where(PlanDay.date == before)
    ).scalars().first()
    return plan_day.status if plan_day else None


def _decide_session(
    day: dt.date,
    goal: Goal | None,
    acwr: float | None,
    recovery_score: int,
    recovery_reasons: list[str],
    yesterday_status: PlanStatus | None,
) -> tuple[SessionType, str, int, str]:
    reasons: list[str] = []

    session_type = DEFAULT_WEEKLY_TEMPLATE[day.weekday()]
    if goal and goal.sport_type not in ("Hyrox", "CrossFit") and session_type == SessionType.kraft:
        # Kraft-Tage im Template sind vor allem fuer Hyrox/CrossFit gedacht -
        # bei reinen Lauf-/Radzielen wird daraus ein lockerer Tag.
        session_type = SessionType.locker

    duration_factor = (goal.weekly_hours_target / 6.0) if goal else 1.0

    # Taper vor dem Wettkampf
    if goal and goal.race_date:
        days_to_race = (goal.race_date - day).days
        if days_to_race == 0:
            session_type = SessionType.wettkampf
            reasons.append(f"Wettkampftag: {goal.title}")
        elif 0 < days_to_race <= 3:
            session_type = SessionType.locker if session_type != SessionType.ruhe else session_type
            duration_factor *= 0.5
            reasons.append(f"Tapering, noch {days_to_race} Tag(e) bis {goal.title}")
        elif 3 < days_to_race <= 10:
            if session_type in (SessionType.lang, SessionType.intervalle):
                session_type = SessionType.locker
            duration_factor *= 0.75
            reasons.append(f"Tapering-Phase vor {goal.title}")

    # Belastungssteuerung ueber ACWR
    if acwr is not None and acwr > 1.3:
        if session_type in (SessionType.lang, SessionType.intervalle, SessionType.kraft):
            session_type = SessionType.locker
        duration_factor *= 0.7
        reasons.append(f"hohe Belastung (ACWR {acwr:.2f}) - reduziert")
    elif acwr is not None and acwr < 0.8 and recovery_score >= 1:
        duration_factor *= 1.15
        reasons.append(f"niedrige Belastung (ACWR {acwr:.2f}) - etwas mehr möglich")

    # Erholungsstatus
    if recovery_score <= -2:
        if session_type in (SessionType.lang, SessionType.intervalle, SessionType.kraft):
            session_type = SessionType.locker
        duration_factor *= 0.7
        reasons.append("schlechte Erholung: " + ", ".join(recovery_reasons))

    # Gestern ausgefallen -> heute nicht gleich hart einsteigen
    if yesterday_status == PlanStatus.ausgefallen and session_type in (
        SessionType.intervalle,
        SessionType.lang,
    ):
        session_type = SessionType.locker
        reasons.append("gestrige Einheit ausgefallen - lieber locker wieder einsteigen")

    base_duration = BASE_DURATION_MIN[session_type]
    duration = max(0, round(base_duration * duration_factor)) if base_duration else 0
    description = BASE_DESCRIPTION[session_type]
    if duration:
        description += f", {duration} Min"

    reason_text = "; ".join(reasons) if reasons else "Standard-Wochenrhythmus"
    return session_type, description, duration, reason_text


def regenerate_plan(session: Session, horizon_days: int = 7) -> int:
    """Berechnet die naechsten `horizon_days` Tage neu. Tage, fuer die schon
    ein Check-in vorliegt (Status != geplant), werden nicht ueberschrieben -
    das ist die tatsaechliche Trainingshistorie. Gibt die Anzahl
    aktualisierter/neu angelegter Plan-Tage zurueck."""
    goal = get_primary_goal(session)
    loads = _daily_loads(session)
    acwr = compute_acwr(loads)
    recovery_score, recovery_reasons = compute_recovery_score(session)

    today = dt.date.today()
    yesterday_status = _latest_checkin_status(session, today - dt.timedelta(days=1))

    updated = 0
    for offset in range(horizon_days):
        day = today + dt.timedelta(days=offset)
        existing = session.execute(select(PlanDay).where(PlanDay.date == day)).scalars().first()
        if existing and existing.status != PlanStatus.geplant:
            continue

        session_type, description, duration, reason = _decide_session(
            day, goal, acwr, recovery_score, recovery_reasons, yesterday_status if offset == 0 else None
        )

        if existing:
            existing.session_type = session_type
            existing.description = description
            existing.target_duration_min = duration
            existing.generation_reason = reason
            existing.generated_at = dt.datetime.utcnow()
        else:
            session.add(
                PlanDay(
                    date=day,
                    session_type=session_type,
                    description=description,
                    target_duration_min=duration,
                    generation_reason=reason,
                )
            )
        updated += 1

    session.commit()
    return updated
