"""
Gleicht Strava- und Garmin-Aktivitaeten ab, damit ein und dasselbe Workout
nicht doppelt in Statistik und Trainingsplan einfliesst.

Viele Einheiten landen sowohl bei Strava als auch bei Garmin (z.B. weil die
Garmin-Uhr automatisch zu Strava hochlaedt). Wir erkennen das ueber:
- Start-Zeitpunkt: maximal 5 Minuten Unterschied
- Dauer: maximal 10% Unterschied

Wird ein Treffer gefunden, gilt die Strava-Aktivitaet als "primaer"
(sie erscheint in Dashboard/Statistik/Plan), die Garmin-Aktivitaet wird als
Duplikat markiert (duplicate_of_id) und fliesst nicht mehr separat ein.
Zusatzwerte, die nur Garmin liefert (Trainingsbelastung, VO2max-Schaetzung
je Aktivitaet, Leistungsdaten), werden dabei auf die primaere Aktivitaet
uebertragen, falls dort noch leer.

Nicht gematchte Garmin-Aktivitaeten (z.B. ein Hyrox-Workout, das nie zu
Strava hochgeladen wurde) bleiben eigenstaendig bestehen.
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Activity, ActivitySource

logger = logging.getLogger(__name__)

MAX_TIME_DIFF_SECONDS = 5 * 60
MAX_DURATION_DIFF_RATIO = 0.10

FIELDS_TO_FILL_FROM_GARMIN = [
    "avg_hr",
    "max_hr",
    "calories",
    "avg_power_w",
    "training_load",
    "vo2max_estimate",
]


def _is_match(strava_activity: Activity, garmin_activity: Activity) -> bool:
    time_diff = abs((garmin_activity.start_time - strava_activity.start_time).total_seconds())
    if time_diff > MAX_TIME_DIFF_SECONDS:
        return False

    if strava_activity.duration_s and garmin_activity.duration_s:
        ratio = abs(garmin_activity.duration_s - strava_activity.duration_s) / max(
            strava_activity.duration_s, 1
        )
        if ratio > MAX_DURATION_DIFF_RATIO:
            return False

    return True


def merge_activities(session: Session) -> int:
    """Sucht neue Duplikat-Paare und markiert sie. Gibt die Anzahl neu
    gefundener Duplikate zurueck. Kann gefahrlos mehrfach aufgerufen werden."""
    strava_activities = session.execute(
        select(Activity).where(
            Activity.source == ActivitySource.strava, Activity.duplicate_of_id.is_(None)
        )
    ).scalars().all()

    garmin_activities = session.execute(
        select(Activity).where(
            Activity.source == ActivitySource.garmin, Activity.duplicate_of_id.is_(None)
        )
    ).scalars().all()

    used_strava_ids: set[int] = set()
    merged_count = 0

    for garmin_activity in garmin_activities:
        best_match: Activity | None = None
        best_diff = None

        for strava_activity in strava_activities:
            if strava_activity.id in used_strava_ids:
                continue
            if not _is_match(strava_activity, garmin_activity):
                continue
            time_diff = abs((garmin_activity.start_time - strava_activity.start_time).total_seconds())
            if best_match is None or time_diff < best_diff:
                best_match = strava_activity
                best_diff = time_diff

        if best_match is None:
            continue

        garmin_activity.duplicate_of_id = best_match.id
        for field in FIELDS_TO_FILL_FROM_GARMIN:
            if getattr(best_match, field) is None and getattr(garmin_activity, field) is not None:
                setattr(best_match, field, getattr(garmin_activity, field))

        used_strava_ids.add(best_match.id)
        merged_count += 1

    session.commit()
    if merged_count:
        logger.info("Dedupe: %s Garmin-Aktivitaet(en) mit Strava zusammengefuehrt.", merged_count)
    return merged_count
