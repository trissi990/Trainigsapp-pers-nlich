"""
Einmalige, interaktive Anmeldung bei Garmin Connect. Fragt im Terminal nach
einem Zwei-Faktor-Code, falls Garmin einen anfordert, und speichert danach
die Session-Tokens dauerhaft unter data/garmin_tokens. Der Scheduler im
Hintergrund nutzt danach diese gespeicherten Tokens und muss sich nicht
erneut anmelden.

Voraussetzung: GARMIN_EMAIL in .env eingetragen und Passwort bereits per
"python scripts/setup_credentials.py" gespeichert.

Ausfuehren mit:  python scripts/garmin_login.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.integrations import garmin


def main() -> None:
    print("Melde mich bei Garmin Connect an...")
    garmin.interactive_login()
    print("Erfolgreich angemeldet. Tokens gespeichert unter data/garmin_tokens.")


if __name__ == "__main__":
    main()
