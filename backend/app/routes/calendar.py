"""Google Calendar connection routes."""

import logging
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from oauthlib.oauth2 import OAuth2Error


router = APIRouter(prefix="/api/calendar", tags=["calendar"])
logger = logging.getLogger(__name__)

CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.readonly"
STATE_COOKIE = "wristly_calendar_state"
VERIFIER_COOKIE = "wristly_calendar_verifier"


def _client_config(settings) -> dict:
    return {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret.get_secret_value(),
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [settings.google_redirect_uri],
        }
    }


def _require_calendar_settings(request: Request):
    settings = request.app.state.settings
    if not settings.google_calendar_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Calendar connection is not configured",
        )
    return settings


@router.get("/connect")
def connect_calendar(request: Request) -> RedirectResponse:
    """Send the user to Google to approve read-only calendar access."""
    settings = _require_calendar_settings(request)
    state_value = secrets.token_urlsafe(32)
    flow = Flow.from_client_config(
        _client_config(settings), scopes=[CALENDAR_SCOPE], state=state_value
    )
    flow.redirect_uri = settings.google_redirect_uri
    authorization_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )

    response = RedirectResponse(authorization_url)
    response.set_cookie(
        STATE_COOKIE,
        state_value,
        httponly=True,
        samesite="lax",
        max_age=600,
    )
    response.set_cookie(
        VERIFIER_COOKIE,
        flow.code_verifier,
        httponly=True,
        samesite="lax",
        max_age=600,
    )
    return response


@router.get("/callback")
def calendar_callback(request: Request, state: str, code: str) -> JSONResponse:
    """Finish Google approval and return upcoming events for initial testing."""
    settings = _require_calendar_settings(request)
    expected_state = request.cookies.get(STATE_COOKIE)
    code_verifier = request.cookies.get(VERIFIER_COOKIE)
    if (
        not expected_state
        or not code_verifier
        or not secrets.compare_digest(state, expected_state)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid calendar connection state",
        )

    flow = Flow.from_client_config(
        _client_config(settings),
        scopes=[CALENDAR_SCOPE],
        state=state,
        code_verifier=code_verifier,
    )
    flow.redirect_uri = settings.google_redirect_uri
    try:
        flow.fetch_token(code=code)
    except OAuth2Error as error:
        logger.exception("Google Calendar token exchange failed")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google Calendar permission was denied or expired",
        ) from error

    try:
        calendar = build("calendar", "v3", credentials=flow.credentials)
        result = (
            calendar.events()
            .list(
                calendarId="primary",
                timeMin=datetime.now(timezone.utc).isoformat(),
                maxResults=10,
                singleEvents=True,
                orderBy="startTime",
            )
            .execute()
        )
    except HttpError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Google Calendar is temporarily unavailable",
        ) from error
    events = [
        {
            "name": event.get("summary", "Untitled event"),
            "start": event.get("start", {}).get("dateTime")
            or event.get("start", {}).get("date"),
            "end": event.get("end", {}).get("dateTime")
            or event.get("end", {}).get("date"),
        }
        for event in result.get("items", [])
    ]
    response = JSONResponse(
        {
            "status": "connected_for_testing",
            "events": events,
            "message": "The connection is not saved yet.",
        }
    )
    response.delete_cookie(STATE_COOKIE)
    response.delete_cookie(VERIFIER_COOKIE)
    return response
