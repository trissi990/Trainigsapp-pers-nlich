"""
Liest die taeglichen Exporte der iPhone-App "Health Auto Export" ein.

Ablauf (siehe docs/SETUP.md, Abschnitt "Apple Health"):
1. Auf dem iPhone exportiert ein taeglicher Kurzbefehl (iOS-Automation) die
   Health-Daten als JSON-Datei in einen iCloud-Drive-Ordner.
2. Dieser Ordner ist unter Windows ganz normal als lokaler Ordner sichtbar
   (APPLE_HEALTH_EXPORT_DIR in .env), sobald iCloud fuer Windows synchronisiert.
3. Diese Funktion schaut periodisch in den Ordner, erkennt neue oder
   veraenderte Dateien (per Hash) und liest nur diese neu ein.

Kein Server, kein Webhook noetig - reine Datei-Verarbeitung.

Erwartetes JSON-Format von Health Auto Export (kann sich je nach App-Version
leicht unterscheiden, daher wird tolerant geparst):
{
  "data": {
    "metrics": [
      {"name": "resting_heart_rate", "units": "count/min",
       "data": [{"date": "2026-07-20 00:00:00 +0000", "qty": 58}, ...]},
      {"name": "sleep_analysis", "units": "hr",
       "data": [{"date": "2026-07-20 00:00:00 +0000", "asleep": 7.4}, ...]},
      ...
    ]
  }
}
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import HealthMetric, ImportedHealthFile

logger = logging.getLogger(__name__)

# Fuer jede Metrik: wie werden mehrere Messwerte am selben Tag zusammengefasst?
# "sum" fuer kumulative Werte (Schritte, Kalorien, Schlafstunden),
# "avg" fuer Momentaufnahmen (Ruhepuls, HRV, Gewicht).
AGGREGATION = {
    "resting_heart_rate": "avg",
    "heart_rate_variability": "avg",
    "sleep_analysis": "sum",
    "active_energy": "sum",
    "weight_body_mass": "avg",
    "step_count": "sum",
}

# Reihenfolge, in der nach dem eigentlichen Zahlenwert in einem Datenpunkt
# gesucht wird (verschiedene Health-Auto-Export-Versionen nennen das Feld
# unterschiedlich).
VALUE_KEYS = ("qty", "asleep", "avg", "value")


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _parse_date(value: str) -> dt.date | None:
    # Health Auto Export liefert i.d.R. "YYYY-MM-DD HH:MM:SS +ZZZZ".
    for fmt in ("%Y-%m-%d %H:%M:%S %z", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def _extract_value(point: dict) -> float | None:
    for key in VALUE_KEYS:
        value = point.get(key)
        if isinstance(value, (int, float)):
            return float(value)
    return None


def _upsert_metric(session: Session, metric_type: str, date: dt.date, value: float, unit: str, source_file: str) -> None:
    existing = session.execute(
        select(HealthMetric).where(HealthMetric.metric_type == metric_type, HealthMetric.date == date)
    ).scalars().first()
    if existing:
        existing.value = value
        existing.unit = unit
        existing.source_file = source_file
    else:
        session.add(
            HealthMetric(
                metric_type=metric_type, date=date, value=value, unit=unit, source_file=source_file
            )
        )


def _parse_file(session: Session, path: Path) -> int:
    with path.open("r", encoding="utf-8") as f:
        content = json.load(f)

    metrics = (content.get("data") or content).get("metrics", [])
    if not metrics:
        logger.warning("Health-Export-Datei %s enthaelt keine 'metrics'.", path.name)
        return 0

    count = 0
    for metric in metrics:
        name = metric.get("name")
        if not name:
            continue
        unit = metric.get("units", "")
        aggregation = AGGREGATION.get(name, "avg")

        by_date: dict[dt.date, list[float]] = {}
        for point in metric.get("data", []):
            date = _parse_date(point.get("date", ""))
            value = _extract_value(point)
            if date is None or value is None:
                continue
            by_date.setdefault(date, []).append(value)

        for date, values in by_date.items():
            aggregated = sum(values) if aggregation == "sum" else sum(values) / len(values)
            _upsert_metric(session, name, date, aggregated, unit, path.name)
            count += 1

    return count


def import_new_files(session: Session) -> int:
    """Liest alle neuen/veraenderten Health-Auto-Export-Dateien im
    konfigurierten Ordner ein. Gibt die Anzahl importierter Messwerte
    zurueck."""
    export_dir = settings.apple_health_export_dir
    if not export_dir:
        logger.info("APPLE_HEALTH_EXPORT_DIR ist nicht gesetzt - ueberspringe Health-Import.")
        return 0

    folder = Path(export_dir)
    if not folder.is_dir():
        logger.warning("Health-Export-Ordner %s existiert nicht (noch nicht synchronisiert?).", folder)
        return 0

    total_new_values = 0
    for path in sorted(folder.glob("*.json")):
        file_hash = _file_hash(path)
        imported = session.execute(
            select(ImportedHealthFile).where(ImportedHealthFile.filename == path.name)
        ).scalars().first()

        if imported and imported.file_hash == file_hash:
            continue  # Datei unveraendert seit dem letzten Import

        try:
            metrics_count = _parse_file(session, path)
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Konnte Health-Export-Datei %s nicht lesen: %s", path.name, exc)
            continue

        if imported is None:
            imported = ImportedHealthFile(filename=path.name)
            session.add(imported)
        imported.file_hash = file_hash
        imported.imported_at = dt.datetime.utcnow()
        imported.metrics_count = metrics_count
        total_new_values += metrics_count

    session.commit()
    if total_new_values:
        logger.info("Apple-Health-Import: %s Messwert(e) aktualisiert.", total_new_values)
    return total_new_values
