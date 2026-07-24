"""
Liest Antworten auf die taegliche E-Mail per IMAP aus (iCloud Mail) und
verbucht sie als Check-in. Kein Webhook, keine oeffentlich erreichbare
Adresse noetig - die App ruft das Postfach einfach von sich aus ab.

Zuordnung: jede verschickte Mail bekommt eine eigene Message-ID
(gespeichert in DailyEmailLog). Antwortet man auf die Mail, setzt das
Mailprogramm automatisch den Header "In-Reply-To" auf genau diese
Message-ID - darüber wissen wir, zu welchem Plan-Tag die Antwort gehört.
"""
from __future__ import annotations

import email
import imaplib
import logging
import re
from email.message import Message

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.checkin_service import apply_checkin
from app.config import settings
from app.models import CheckInSource, DailyEmailLog, PlanStatus
from app.security import get_icloud_app_password

logger = logging.getLogger(__name__)

# Reihenfolge wichtig: spezifischere Begriffe zuerst pruefen.
KEYWORD_STATUS = [
    (r"\bteilweise\b|\banders gemacht\b", PlanStatus.teilweise),
    (r"\bausgefallen\b|\bnein\b|\babgesagt\b|\bkrank\b", PlanStatus.ausgefallen),
    (r"\berledigt\b|\bja\b|\bgemacht\b|\bdone\b", PlanStatus.erledigt),
]


def _extract_text(msg: Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and not part.get_filename():
                try:
                    return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", errors="replace")
                except Exception:
                    continue
        return ""
    try:
        return msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", errors="replace")
    except Exception:
        return ""


def _guess_status(body: str) -> PlanStatus | None:
    lowered = body.lower()
    for pattern, status in KEYWORD_STATUS:
        if re.search(pattern, lowered):
            return status
    return None


def check_replies(session: Session) -> int:
    """Prüft neue, ungelesene Mails auf Antworten zur täglichen Check-in-
    Mail. Gibt die Anzahl verarbeiteter Antworten zurück."""
    password = get_icloud_app_password()
    if not settings.email_address or not password:
        logger.info("E-Mail-Zugangsdaten fehlen noch - überspringe Antwort-Abruf.")
        return 0

    known_message_ids = {
        row.message_id
        for row in session.execute(select(DailyEmailLog)).scalars().all()
        if row.message_id
    }
    if not known_message_ids:
        return 0

    processed = 0
    try:
        with imaplib.IMAP4_SSL(settings.imap_host, settings.imap_port) as imap:
            imap.login(settings.email_address, password)
            imap.select("INBOX")
            status, data = imap.search(None, "UNSEEN")
            if status != "OK":
                return 0

            for num in data[0].split():
                status, msg_data = imap.fetch(num, "(RFC822)")
                if status != "OK" or not msg_data or not msg_data[0]:
                    continue
                msg = email.message_from_bytes(msg_data[0][1])

                in_reply_to = (msg.get("In-Reply-To") or "").strip()
                references = msg.get("References") or ""
                matched_message_id = None
                for mid in known_message_ids:
                    if mid and (mid == in_reply_to or mid in references):
                        matched_message_id = mid
                        break

                if not matched_message_id:
                    continue  # keine Antwort auf eine unserer Mails

                body = _extract_text(msg)
                guessed_status = _guess_status(body)
                if guessed_status is None:
                    logger.info("Antwort-Mail erkannt, aber Status konnte nicht erkannt werden: %.100s", body)
                    imap.store(num, "+FLAGS", "\\Seen")
                    continue

                log_row = session.execute(
                    select(DailyEmailLog).where(DailyEmailLog.message_id == matched_message_id)
                ).scalars().first()
                plan_day_id = log_row.plan_day_id if log_row else None

                apply_checkin(session, plan_day_id, guessed_status, body.strip()[:500], CheckInSource.email)
                imap.store(num, "+FLAGS", "\\Seen")
                processed += 1
    except (imaplib.IMAP4.error, OSError) as exc:
        logger.warning("Abruf der E-Mail-Antworten fehlgeschlagen: %s", exc)
        return processed

    if processed:
        logger.info("E-Mail-Antworten verarbeitet: %s", processed)
    return processed
