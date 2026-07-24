"""Legt die SQLite-Datenbank mit allen Tabellen an (falls noch nicht vorhanden).

Ausfuehren mit:  python scripts/init_db.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import init_db

if __name__ == "__main__":
    init_db()
    print("Datenbank wurde initialisiert (data/app.db).")
