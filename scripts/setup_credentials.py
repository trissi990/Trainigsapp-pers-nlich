"""
Richtet die geheimen Zugangsdaten sicher ein (Garmin-Passwort und
iCloud-App-Passwort). Die Werte landen NICHT im Code oder in der
.env-Datei, sondern im Windows-Credential-Manager (ueber die
Bibliothek "keyring").

Ausfuehren mit:  python scripts/setup_credentials.py
Danach einmalig auch:  python scripts/garmin_login.py
(fuer die eigentliche Garmin-Anmeldung inkl. moeglicher 2FA-Abfrage)
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.security import set_garmin_password, set_icloud_app_password


def main() -> None:
    print("=== Zugangsdaten einrichten ===")
    print("Die Eingaben werden nicht auf dem Bildschirm angezeigt.\n")

    if not settings.garmin_email:
        print("Hinweis: GARMIN_EMAIL ist in der .env noch leer - bitte dort zuerst eintragen.")
    else:
        pw = getpass.getpass(f"Garmin-Passwort fuer {settings.garmin_email}: ")
        if pw:
            set_garmin_password(pw)
            print("Garmin-Passwort gespeichert.")

    if not settings.email_address:
        print("Hinweis: EMAIL_ADDRESS ist in der .env noch leer - bitte dort zuerst eintragen.")
    else:
        print(
            "\nFuer iCloud Mail brauchst du ein APP-SPEZIFISCHES Passwort "
            "(nicht dein normales Apple-ID-Passwort). Erzeugen unter "
            "appleid.apple.com -> Anmelden und Sicherheit -> App-spezifische Passwoerter."
        )
        pw = getpass.getpass(f"iCloud App-spezifisches Passwort fuer {settings.email_address}: ")
        if pw:
            set_icloud_app_password(pw)
            print("iCloud-App-Passwort gespeichert.")

    print("\nFertig. Als naechstes: python scripts/garmin_login.py ausfuehren.")


if __name__ == "__main__":
    main()
