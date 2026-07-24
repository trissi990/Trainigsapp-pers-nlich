"""
Einfache, regelbasierte Essensvorschläge passend zur heutigen geplanten
Belastung und zum aktuellen Erholungsstatus. Kein Kalorien-Tracking, keine
Diätplanung - nur eine kurze, verständliche Empfehlung fürs Tages-Mail.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PlanDay, SessionType
from app.planning.trainingsplan import compute_recovery_score

SUGGESTIONS = {
    SessionType.lang: (
        "Heute steht eine lange Einheit an: reichlich Kohlenhydrate "
        "(Haferflocken, Reis, Kartoffeln, Bananen) vor dem Training, und "
        "nach dem Training zusätzlich etwas Eiweiß zur Regeneration."
    ),
    SessionType.intervalle: (
        "Vor den Intervallen leicht verdauliche Kohlenhydrate, danach eine "
        "Mahlzeit mit Kohlenhydraten und Eiweiß (z.B. Reis mit Hühnchen) "
        "zur schnellen Regeneration."
    ),
    SessionType.wettkampf: (
        "Wettkampftag: setze auf das, was du schon im Training erprobt hast "
        "(keine Experimente). Rechtzeitig vor dem Start Kohlenhydrate, "
        "danach zügig eine Mahlzeit mit Kohlenhydraten und Eiweiß."
    ),
    SessionType.kraft: (
        "Über den Tag verteilt ausreichend Eiweiß (Quark, Hülsenfrüchte, "
        "Fleisch/Fisch/Tofu) und rund ums Training moderate Kohlenhydrate."
    ),
    SessionType.locker: (
        "Ausgewogene Mischkost, Kohlenhydrate in normaler Menge, auf "
        "ausreichend Flüssigkeit achten."
    ),
    SessionType.ruhe: (
        "Heute ist Ruhetag - iss normal, aber etwas leichter: mehr Gemüse "
        "und Eiweiß, dafür weniger Kohlenhydrate als an Trainingstagen."
    ),
}


def suggest_meal_for_today(session: Session) -> str:
    today = dt.date.today()
    plan_day = session.execute(select(PlanDay).where(PlanDay.date == today)).scalars().first()
    session_type = plan_day.session_type if plan_day else SessionType.locker

    suggestion = SUGGESTIONS[session_type]

    recovery_score, _ = compute_recovery_score(session)
    if recovery_score <= -2:
        suggestion += (
            " Dein Erholungsstatus ist aktuell niedrig - achte zusätzlich "
            "besonders auf Schlaf und ausreichend Flüssigkeit."
        )

    return suggestion
