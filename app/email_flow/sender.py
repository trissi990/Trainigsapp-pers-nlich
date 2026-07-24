"""Versendet die taegliche E-Mail per SMTP (iCloud Mail)."""
from __future__ import annotations

import datetime as dt
import logging
import smtplib
from email.message import EmailMessage
from email.utils import make_msgid

from sqlalchemy.orm import Session

from app.config import settings
from app.email_flow.content import build_daily_email
from app.models import DailyEmailLog
from app.security import get_icloud_app_password

logger = logging.getLogger(__name__)


def send_daily_email(session: Session) -> bool:
    """Baut die taegliche Mail und verschickt sie. Gibt True bei Erfolg
    zurueck. Schlaegt der Versand fehl (z.B. fehlendes Passwort, kein
    Internet), wird das geloggt statt die App abstuerzen zu lassen."""
    password = get_icloud_app_password()
    if not settings.email_address or not password:
        logger.info("E-Mail-Zugangsdaten fehlen noch - ueberspringe Mail-Versand.")
        return False

    subject, text_body, html_body, plan_day_id = build_daily_email(session)

    msg = EmailMessage()
    msg["From"] = settings.email_address
    msg["To"] = settings.email_to
    msg["Subject"] = subject
    message_id = make_msgid()
    msg["Message-ID"] = message_id
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as smtp:
            smtp.starttls()
            smtp.login(settings.email_address, password)
            smtp.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        logger.warning("E-Mail-Versand fehlgeschlagen: %s", exc)
        return False

    session.add(
        DailyEmailLog(
            sent_at=dt.datetime.utcnow(),
            message_id=message_id,
            plan_day_id=plan_day_id,
            subject=subject,
        )
    )
    session.commit()
    logger.info("Tägliche E-Mail verschickt an %s.", settings.email_to)
    return True
