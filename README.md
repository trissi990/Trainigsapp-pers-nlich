# Trainings- & Ernährungs-App

Eine lokal laufende Webapp, die Training und Ernährung automatisch mit
echten Daten aus Strava, Garmin Connect und Apple Health verknüpft: sie
zieht abgeschlossene Trainingseinheiten und Erholungswerte, fragt täglich
per E-Mail nach dem Trainingsstatus, schlägt passende Ernährung vor und
passt den Trainingsplan fortlaufend an das tatsächlich Absolvierte an.

Läuft komplett lokal auf deinem eigenen Rechner - kein eigenes Hosting im
Internet nötig (nur ausgehende Verbindungen für Strava/Garmin/E-Mail).

## Schnellstart

Ausführliche Schritt-für-Schritt-Anleitung (Strava-App anlegen, Garmin
einrichten, Apple Health/iCloud-Ordner konfigurieren, E-Mail einrichten,
Autostart unter Windows): **[docs/SETUP.md](docs/SETUP.md)**

Kurzfassung:
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python scripts\init_db.py
python run.py
```
Danach `http://localhost:8000` im Browser öffnen.

## Tech-Stack

- **Backend**: Python + FastAPI
- **Datenbank**: SQLite (eine Datei: `data/app.db`)
- **Frontend**: server-gerenderte HTML-Seiten (Jinja2), kein JS-Framework
- **Scheduler**: APScheduler, läuft im selben Prozess wie die Web-App
- **Strava**: offizielle API (OAuth) über `stravalib`
- **Garmin Connect**: inoffizielle Bibliothek `garminconnect` (siehe
  docs/SETUP.md für Hintergrund)
- **Apple Health**: Datei-Import aus einem per iCloud Drive
  synchronisierten Ordner (Export über die App "Health Auto Export")
- **E-Mail**: SMTP-Versand + IMAP-Abruf von Antworten (iCloud Mail)
- **Zugangsdaten**: sicher im Windows-Credential-Manager (`keyring`),
  nicht im Klartext

## Projektstruktur

```
app/
  main.py              FastAPI-App, Routen-Registrierung
  scheduler.py          Wiederkehrende Aufgaben (Sync, Mail, Plan)
  models.py             Datenmodell (SQLAlchemy)
  config.py, security.py  Konfiguration, sichere Zugangsdaten
  integrations/          Strava, Garmin, Apple Health, Dedupe-Logik
  planning/              Trainingsplan- und Essensvorschlag-Logik
  email_flow/             Täglicher Mail-Versand und Antwort-Auswertung
  routers/, templates/, static/   Web-Oberfläche
scripts/                 Einrichtungs-Hilfsskripte (DB, Zugangsdaten, Garmin-Login)
docs/SETUP.md            Ausführliche Einrichtungsanleitung
```

## Wie die Bausteine zusammenspielen

1. **Strava & Garmin** liefern teils dieselben Workouts doppelt - eine
   Dedupe-Logik (`app/integrations/dedupe.py`) gleicht sie über
   Start-Zeitpunkt und Dauer ab, damit nichts doppelt in Statistik und
   Plan einfließt.
2. **Apple Health** liefert Erholungsdaten (Ruhepuls, HRV, Schlaf).
3. Aus Trainingsbelastung (Acute:Chronic Workload Ratio) und
   Erholungssignalen berechnet `app/planning/trainingsplan.py` täglich
   neu, was für die kommenden Tage sinnvoll ist - inklusive Tapering vor
   hinterlegten Wettkämpfen.
4. Die tägliche E-Mail (`app/email_flow/`) fragt zur gestrigen Einheit
   nach, schlägt passendes Essen vor und zeigt einen Plan-Ausblick.
   Antworten (per Mail-Reply oder im Web-Formular unter `/checkin`)
   fließen direkt in die nächste Plan-Berechnung ein.
