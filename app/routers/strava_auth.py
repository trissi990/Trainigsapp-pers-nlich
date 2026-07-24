from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session
from app.integrations import strava

router = APIRouter()

_STATE_COOKIE = "strava_oauth_state"


@router.get("/strava/verbinden")
def strava_connect(request: Request, session: Session = Depends(get_session)):
    if not settings.strava_client_id or not settings.strava_client_secret:
        return HTMLResponse(
            "<p>Es fehlen noch STRAVA_CLIENT_ID / STRAVA_CLIENT_SECRET in deiner "
            ".env-Datei. Siehe docs/SETUP.md, Abschnitt \"Strava\", um eine eigene "
            "Strava-API-Anwendung anzulegen.</p>",
            status_code=400,
        )

    if strava.is_connected(session):
        return HTMLResponse(
            "<p>Strava ist bereits verbunden. "
            '<a href="/">Zurück zum Dashboard</a></p>'
        )

    state = secrets.token_urlsafe(16)
    url = strava.get_authorization_url(state)
    response = RedirectResponse(url)
    response.set_cookie(_STATE_COOKIE, state, httponly=True, max_age=600)
    return response


@router.get("/strava/callback")
def strava_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    session: Session = Depends(get_session),
):
    if error:
        return HTMLResponse(f"<p>Strava-Verbindung abgebrochen: {error}</p>", status_code=400)

    expected_state = request.cookies.get(_STATE_COOKIE)
    if not code or not state or state != expected_state:
        raise HTTPException(status_code=400, detail="Ungültiger oder abgelaufener Autorisierungs-Vorgang.")

    strava.exchange_code_for_token(session, code)
    response = RedirectResponse("/")
    response.delete_cookie(_STATE_COOKIE)
    return response
