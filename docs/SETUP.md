# Einrichtung (Windows)

Diese Anleitung richtet sich an komplette Programmier-Anfänger. Jeder
Schritt ist einzeln durchführbar - du musst nicht alles auf einmal
einrichten. Strava, Garmin, Apple Health und E-Mail sind unabhängig
voneinander; die App funktioniert auch, wenn erstmal nur ein Teil davon
läuft (die anderen Bereiche zeigen dann einfach "noch nicht eingerichtet").

## 1. Voraussetzungen installieren

1. **Python installieren**: [python.org/downloads](https://www.python.org/downloads/)
   herunterladen (Version 3.11 oder neuer), Installer starten. Beim ersten
   Installer-Fenster unbedingt den Haken bei **"Add python.exe to PATH"**
   setzen.
2. **Projekt herunterladen**: Diesen Ordner (`Trainigsapp-pers-nlich`) auf
   deinen Rechner kopieren, z.B. nach `C:\Users\DEIN_NAME\Trainingsapp`.
3. **Eingabeaufforderung (cmd) öffnen** und in den Projektordner wechseln:
   ```
   cd C:\Users\DEIN_NAME\Trainingsapp
   ```

## 2. Grundinstallation

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Die Datei `.env` ist deine persönliche Konfiguration - öffne sie mit einem
Texteditor (z.B. Notepad) und trage nach und nach die Werte aus den
folgenden Abschnitten ein. Sie wird nie zu Git/GitHub hochgeladen.

Test, ob alles grundsätzlich funktioniert:
```
python scripts\init_db.py
python run.py
```
Dann im Browser `http://localhost:8000` öffnen - das Dashboard sollte
erscheinen (noch ohne Daten). Mit Strg+C im Fenster stoppst du die App
wieder.

## 3. Strava einrichten

1. Bei [strava.com/settings/api](https://www.strava.com/settings/api)
   einloggen und eine neue Anwendung anlegen:
   - **Application Name**: z.B. "Meine Trainings-App"
   - **Category**: beliebig, z.B. "Training"
   - **Website**: `http://localhost`
   - **Authorization Callback Domain**: `localhost`
2. Nach dem Speichern siehst du **Client ID** und **Client Secret** - beide
   in die `.env`-Datei eintragen:
   ```
   STRAVA_CLIENT_ID=12345
   STRAVA_CLIENT_SECRET=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   ```
3. App neu starten (`python run.py`), im Dashboard auf **"Jetzt
   verbinden"** klicken und die Strava-Erlaubnis bestätigen. Danach zeigt
   das Dashboard "Strava ist verbunden".

## 4. Garmin Connect einrichten

Kurzer Hinweis zur Technik: Garmin bietet keine öffentliche API für
Privatnutzer an. Wir nutzen daher die verbreitete, aber inoffizielle
Bibliothek "garminconnect", die sich wie die Garmin-Connect-App mit deinen
normalen Zugangsdaten anmeldet. Das funktioniert zuverlässig, kann sich
aber bei Änderungen auf Garmin-Seite anpassen müssen (siehe
"Fehlerbehebung" unten).

1. In `.env` deine Garmin-E-Mail-Adresse eintragen:
   ```
   GARMIN_EMAIL=deine@email.de
   ```
2. Zugangsdaten einrichten (Passwort wird sicher im Windows-Credential-
   Manager gespeichert, nicht im Klartext):
   ```
   python scripts\setup_credentials.py
   ```
3. Einmalige Anmeldung (dabei ggf. einen Zwei-Faktor-Code eingeben, falls
   du 2FA aktiviert hast):
   ```
   python scripts\garmin_login.py
   ```
   Danach siehst du "Erfolgreich angemeldet". Die App merkt sich die
   Anmeldung dauerhaft (Ordner `data\garmin_tokens`) - der Scheduler im
   Hintergrund muss sich nicht jedes Mal neu einloggen.

## 5. Apple Health einrichten

Die App liest Apple-Health-Daten **nicht live vom iPhone**, sondern über
tägliche Datei-Exporte, die über iCloud Drive auf deinen Windows-Rechner
synchronisiert werden. Kein eigener Server, kein Internet-Hosting nötig.

1. **iCloud für Windows installieren**: über die Microsoft Store App oder
   [support.apple.com/de-de/HT204283](https://support.apple.com/de-de/HT204283).
   Mit deiner Apple-ID anmelden und "iCloud Drive" aktivieren.
2. **"Health Auto Export"** aus dem iOS App Store auf deinem iPhone
   installieren.
3. In der App einen **Automatischen Export** einrichten:
   - Format: **JSON**
   - Häufigkeit: täglich (z.B. über die "Automatisierung"-Funktion der
     App oder einen iOS-Kurzbefehl, der die App täglich zu einer festen
     Uhrzeit öffnet/triggert)
   - Ziel-Ordner: ein Unterordner in iCloud Drive, z.B.
     `iCloud Drive/HealthAutoExport`
   - Metriken auswählen: mindestens Ruhepuls (Resting Heart Rate),
     Herzfrequenzvariabilität (HRV), Schlaf (Sleep Analysis), Aktive
     Energie, Körpergewicht, Schritte
4. Auf deinem Windows-Rechner taucht dieser Ordner nach der iCloud-
   Synchronisierung typischerweise unter
   `C:\Users\DEIN_NAME\iCloudDrive\HealthAutoExport` auf. Diesen exakten
   Pfad in `.env` eintragen:
   ```
   APPLE_HEALTH_EXPORT_DIR=C:\Users\DEIN_NAME\iCloudDrive\HealthAutoExport
   ```
5. Die App liest neue/veränderte Dateien in diesem Ordner automatisch alle
   2 Stunden ein (siehe app/scheduler.py).

## 6. E-Mail einrichten (iCloud Mail)

1. **App-spezifisches Passwort erzeugen** (NICHT dein normales Apple-ID-
   Passwort verwenden): auf
   [appleid.apple.com](https://appleid.apple.com) einloggen → "Anmelden
   und Sicherheit" → "App-spezifische Passwörter" → neues Passwort
   erzeugen.
2. In `.env` eintragen:
   ```
   EMAIL_ADDRESS=deine@icloud.com
   EMAIL_TO=deine@icloud.com
   ```
3. Zugangsdaten sicher speichern:
   ```
   python scripts\setup_credentials.py
   ```
   (fragt nach dem gerade erzeugten App-Passwort und speichert es im
   Windows-Credential-Manager)
4. Uhrzeit für die tägliche Mail in `.env` anpassen, falls gewünscht:
   ```
   DAILY_EMAIL_HOUR=7
   DAILY_EMAIL_MINUTE=0
   ```

**Wie antworten?** Am einfachsten: auf die tägliche Mail antworten mit
einem Wort wie "erledigt", "teilweise" oder "ausgefallen" (auch "ja"/"nein"
werden erkannt). Die App liest deine Antwort automatisch innerhalb von 15
Minuten aus deinem Postfach ein. Alternativ funktionieren die Links in der
Mail, wenn du sie am selben Rechner/Netzwerk öffnest wie den, auf dem die
App läuft.

## 7. Trainingsziele eintragen

Im Browser unter `http://localhost:8000/ziele` kannst du Ziele/Wettkämpfe
anlegen (z.B. "Hyrox München, 01.11.2026, unter 70 Minuten,
7 Std./Woche"). Der Trainingsplan berücksichtigt das nächste anstehende
Ziel automatisch (inkl. Tapering vor dem Wettkampftag).

## 8. App dauerhaft laufen lassen

- Manuell starten: Doppelklick auf `start_windows.bat` (oder
  `python run.py` im aktivierten venv).
- **Autostart einrichten** (empfohlen, damit du nichts manuell starten
  musst):
  1. Windows-Taste → "Aufgabenplanung" ("Task Scheduler") öffnen.
  2. "Einfache Aufgabe erstellen" → Name z.B. "Trainingsapp".
  3. Trigger: "Bei Anmeldung".
  4. Aktion: "Programm starten" → Pfad zu `start_windows.bat` auswählen.
  5. Fertigstellen. Ab dem nächsten Login startet die App automatisch im
     Hintergrund.

## 9. Testen, ob alles funktioniert

- **Dashboard** (`http://localhost:8000`): zeigt Verbindungsstatus für
  Strava/Garmin, letzte Aktivitäten, Erholungswerte, nächste Plan-Tage.
- **Strava/Garmin**: nach dem Verbinden bis zu 2 Stunden warten (oder App
  neu starten - der erste Sync läuft kurz nach dem Start), dann im
  Dashboard prüfen, ob Aktivitäten auftauchen.
- **Apple Health**: prüfen, ob im konfigurierten Ordner tatsächlich
  `.json`-Dateien landen; im Konsolenfenster der App nach
  "Apple-Health-Import" suchen.
- **Trainingsplan** (`/plan`): zeigt die nächsten Tage inklusive kurzer
  Begründung, warum genau dieser Umfang/Typ vorgeschlagen wird.
- **E-Mail**: einen Tag abwarten (oder die Uhrzeit in `.env` kurzzeitig auf
  "in 2 Minuten" stellen und App neu starten), prüfen ob die Mail ankommt.
- **Check-in**: entweder auf die Mail antworten oder direkt unter
  `/checkin` im Browser eintragen.

## 10. Fehlerbehebung

- **Garmin-Login schlägt fehl / "Anmeldung fehlgeschlagen"**: Garmin hat
  gelegentlich Änderungen an seiner (inoffiziellen) Schnittstelle. Zuerst
  erneut `python scripts\garmin_login.py` versuchen. Hilft das nicht,
  prüfen ob es ein Update für die Bibliothek "garminconnect" gibt
  (`pip install --upgrade garminconnect`).
- **Keine E-Mail bekommen**: Prüfen, ob `EMAIL_ADDRESS` korrekt ist und du
  wirklich ein **App-spezifisches** Passwort (nicht dein normales Apple-ID-
  Passwort) hinterlegt hast. Im Konsolenfenster nach Fehlermeldungen
  suchen.
- **Health-Ordner "existiert nicht"**: iCloud-Synchronisierung kann etwas
  dauern. Prüfen, ob der Ordner unter dem in `.env` eingetragenen Pfad
  tatsächlich existiert (Windows-Explorer).
- **Windows Defender/Firewall fragt beim ersten Start**: das ist normal,
  weil die App einen lokalen Webserver startet (Port 8000). Zugriff für
  private Netzwerke erlauben.

## 11. Wartung & Datensicherung

- Die komplette Datenbank ist eine einzige Datei: `data\app.db`. Für ein
  Backup reicht es, diese Datei zu kopieren (App vorher kurz stoppen).
- Zugangsdaten liegen sicher im Windows-Credential-Manager (nicht in
  `data\app.db` und nicht in `.env`).
- Diese App verwendet für Garmin bewusst eine inoffizielle Bibliothek -
  falls Garmin nach einiger Zeit Sync-Fehler zeigt, ist das der
  wahrscheinlichste Grund. Strava und Apple Health nutzen offizielle bzw.
  dateibasierte Wege und sind entsprechend stabiler.
