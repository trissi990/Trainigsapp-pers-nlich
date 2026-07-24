"""
Datenbank-Setup. Nutzt SQLite - eine einzelne Datei unter data/app.db.
Kein Datenbankserver noetig, kein Setup, einfach zu sichern (Datei kopieren).
"""
from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    pass


engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False},
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db() -> None:
    """Legt alle Tabellen an, falls sie noch nicht existieren."""
    from app import models  # noqa: F401  (Modelle registrieren)

    Base.metadata.create_all(bind=engine)


def get_session() -> Session:
    """Fuer Verwendung als FastAPI-Dependency (yield-Pattern)."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
