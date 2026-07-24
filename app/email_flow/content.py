"""Baut den Text- und HTML-Inhalt der taeglichen E-Mail zusammen."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import PlanDay
from app.planning.ernaehrung import suggest_meal_for_today
from app.security import make_checkin_token

REPLY_INSTRUCTIONS = (
    'Antworte einfach auf diese Mail mit einem Wort: "erledigt", '
    '"teilweise" oder "ausgefallen" (gerne mit ein paar Worten Kommentar '
    "dahinter)."
)


def _plan_day(session: Session, date: dt.date) -> PlanDay | None:
    return session.execute(select(PlanDay).where(PlanDay.date == date)).scalars().first()


def build_daily_email(session: Session) -> tuple[str, str, str, int | None]:
    """Gibt (subject, text_body, html_body, yesterday_plan_day_id) zurueck."""
    today = dt.date.today()
    yesterday = today - dt.timedelta(days=1)

    yesterday_plan = _plan_day(session, yesterday)
    upcoming = session.execute(
        select(PlanDay).where(PlanDay.date >= today, PlanDay.date < today + dt.timedelta(days=4))
        .order_by(PlanDay.date.asc())
    ).scalars().all()

    meal_suggestion = suggest_meal_for_today(session)

    subject = f"Trainings-Update {today.strftime('%d.%m.%Y')}"

    text_lines = [f"Guten Morgen!\n"]
    html_sections = []

    if yesterday_plan:
        text_lines.append(
            f"1) Rückfrage zu gestern ({yesterday.strftime('%d.%m.%Y')}): "
            f"{yesterday_plan.session_type.value} - {yesterday_plan.description}"
        )
        text_lines.append(REPLY_INSTRUCTIONS)

        link_html = ""
        if settings.app_base_url:
            links = []
            for status, label in (
                ("erledigt", "Erledigt"),
                ("teilweise", "Teilweise"),
                ("ausgefallen", "Ausgefallen"),
            ):
                token = make_checkin_token(yesterday_plan.id, status)
                url = f"{settings.app_base_url}/checkin/link/{token}"
                links.append(f'<a href="{url}">{label}</a>')
            link_html = " | ".join(links)
            text_lines.append(
                "(Alternativ, wenn du gerade am selben Rechner/Netzwerk bist, "
                f"in der HTML-Ansicht dieser Mail auf einen Link klicken.)"
            )

        html_sections.append(
            f"<h3>1) Wie ist dein Training von gestern gelaufen?</h3>"
            f"<p>{yesterday_plan.session_type.value} – {yesterday_plan.description}</p>"
            f"<p>{REPLY_INSTRUCTIONS}</p>"
            + (f"<p>{link_html}</p>" if link_html else "")
        )
    else:
        text_lines.append("1) Für gestern war noch keine Einheit im Plan hinterlegt.")
        html_sections.append("<h3>1) Rückfrage zu gestern</h3><p>Für gestern war noch keine Einheit im Plan hinterlegt.</p>")

    text_lines.append(f"\n2) Essensvorschlag für heute:\n{meal_suggestion}")
    html_sections.append(f"<h3>2) Essensvorschlag für heute</h3><p>{meal_suggestion}</p>")

    text_lines.append("\n3) Ausblick Trainingsplan:")
    html_plan_rows = []
    for p in upcoming:
        line = f"  {p.date.strftime('%a %d.%m.')}: {p.session_type.value} - {p.description}"
        text_lines.append(line)
        html_plan_rows.append(f"<li>{p.date.strftime('%a %d.%m.')}: {p.session_type.value} – {p.description}</li>")
    if not upcoming:
        text_lines.append("  (noch kein Plan vorhanden)")
        html_plan_rows.append("<li>(noch kein Plan vorhanden)</li>")

    html_sections.append("<h3>3) Ausblick Trainingsplan</h3><ul>" + "".join(html_plan_rows) + "</ul>")

    text_body = "\n".join(text_lines) + f"\n\nMehr Details in der App: {settings.app_base_url}\n"
    html_body = (
        "<html><body>"
        "<p>Guten Morgen!</p>"
        + "".join(html_sections)
        + f'<p><a href="{settings.app_base_url}">Zur App</a></p>'
        + "</body></html>"
    )

    return subject, text_body, html_body, (yesterday_plan.id if yesterday_plan else None)
