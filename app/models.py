"""
Datenmodell der App. Jede Klasse hier entspricht einer Tabelle in der SQLite-
Datenbank (data/app.db). SQLAlchemy kuemmert sich darum, Python-Objekte in
Datenbank-Zeilen zu uebersetzen und zurueck.
"""
from __future__ import annotations

import datetime as dt
import enum

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class ActivitySource(str, enum.Enum):
    strava = "strava"
    garmin = "garmin"


class Activity(Base):
    """Eine abgeschlossene Trainingseinheit (Lauf, Rad, Hyrox/CrossFit, ...)."""

    __tablename__ = "activities"
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_activity_source_external_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[ActivitySource] = mapped_column(Enum(ActivitySource), nullable=False)
    external_id: Mapped[str] = mapped_column(String, nullable=False)

    name: Mapped[str] = mapped_column(String, default="")
    sport_type: Mapped[str] = mapped_column(String, default="")
    start_time: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False)
    duration_s: Mapped[int] = mapped_column(Integer, default=0)
    distance_m: Mapped[float] = mapped_column(Float, default=0.0)
    elevation_gain_m: Mapped[float] = mapped_column(Float, default=0.0)

    avg_hr: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_hr: Mapped[float | None] = mapped_column(Float, nullable=True)
    calories: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_power_w: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Zusatzmetriken, die typischerweise nur Garmin liefert. Wenn eine
    # Strava-Aktivitaet mit einer Garmin-Aktivitaet zusammengefuehrt wird
    # (siehe integrations/dedupe.py), werden diese Felder auf der
    # "primaeren" Aktivitaet ergaenzt.
    training_load: Mapped[float | None] = mapped_column(Float, nullable=True)
    vo2max_estimate: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Wenn diese Aktivitaet als Duplikat einer anderen erkannt wurde, zeigt
    # dieses Feld auf die "primaere" Aktivitaet. Duplikate fliessen nicht in
    # Statistik/Trainingsplan ein.
    duplicate_of_id: Mapped[int | None] = mapped_column(
        ForeignKey("activities.id"), nullable=True
    )
    duplicate_of: Mapped["Activity | None"] = relationship(
        remote_side="Activity.id", foreign_keys=[duplicate_of_id]
    )

    raw_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)

    @property
    def is_duplicate(self) -> bool:
        return self.duplicate_of_id is not None


class StravaToken(Base):
    """OAuth-Zugangsdaten fuer Strava (Access-/Refresh-Token)."""

    __tablename__ = "strava_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    athlete_id: Mapped[str] = mapped_column(String, default="")
    access_token: Mapped[str] = mapped_column(String, nullable=False)
    refresh_token: Mapped[str] = mapped_column(String, nullable=False)
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False)
    last_synced_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)


class HealthMetric(Base):
    """Ein einzelner Gesundheits-/Erholungswert aus Apple Health fuer einen Tag."""

    __tablename__ = "health_metrics"
    __table_args__ = (
        UniqueConstraint("metric_type", "date", name="uq_health_metric_type_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    metric_type: Mapped[str] = mapped_column(String, nullable=False)  # z.B. "resting_heart_rate"
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String, default="")
    source_file: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)


class ImportedHealthFile(Base):
    """Merkt sich, welche Health-Auto-Export-Dateien schon eingelesen wurden."""

    __tablename__ = "imported_health_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    filename: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    file_hash: Mapped[str] = mapped_column(String, default="")
    imported_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)
    metrics_count: Mapped[int] = mapped_column(Integer, default=0)


class Goal(Base):
    """Ein Trainingsziel bzw. Zielwettkampf."""

    __tablename__ = "goals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    sport_type: Mapped[str] = mapped_column(String, default="Lauf")
    race_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    target_description: Mapped[str] = mapped_column(String, default="")
    weekly_hours_target: Mapped[float] = mapped_column(Float, default=6.0)
    notes: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)


class SessionType(str, enum.Enum):
    ruhe = "ruhe"
    locker = "locker"
    lang = "lang"
    intervalle = "intervalle"
    kraft = "kraft"
    wettkampf = "wettkampf"


class PlanStatus(str, enum.Enum):
    geplant = "geplant"
    erledigt = "erledigt"
    teilweise = "teilweise"
    ausgefallen = "ausgefallen"


class PlanDay(Base):
    """Eine geplante Trainingseinheit fuer einen bestimmten Tag."""

    __tablename__ = "plan_days"
    __table_args__ = (UniqueConstraint("date", name="uq_plan_day_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    session_type: Mapped[SessionType] = mapped_column(Enum(SessionType), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    target_duration_min: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[PlanStatus] = mapped_column(Enum(PlanStatus), default=PlanStatus.geplant)
    generated_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)
    generation_reason: Mapped[str] = mapped_column(Text, default="")


class CheckInSource(str, enum.Enum):
    email = "email"
    web = "web"


class CheckIn(Base):
    """Deine taegliche Rueckmeldung zur geplanten Einheit."""

    __tablename__ = "check_ins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_day_id: Mapped[int | None] = mapped_column(ForeignKey("plan_days.id"), nullable=True)
    plan_day: Mapped["PlanDay | None"] = relationship()
    status: Mapped[PlanStatus] = mapped_column(Enum(PlanStatus), nullable=False)
    comment: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[CheckInSource] = mapped_column(Enum(CheckInSource), nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)


class DailyEmailLog(Base):
    """Protokoll der taeglich verschickten Mails, um Antworten zuordnen zu koennen."""

    __tablename__ = "daily_email_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sent_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.utcnow)
    message_id: Mapped[str] = mapped_column(String, default="")
    plan_day_id: Mapped[int | None] = mapped_column(ForeignKey("plan_days.id"), nullable=True)
    subject: Mapped[str] = mapped_column(String, default="")
