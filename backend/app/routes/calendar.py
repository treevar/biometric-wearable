"""Google Calendar connection routes."""

import logging
import secrets
from datetime import datetime, timezone

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials
from google.oauth2 import id_token as google_id_token
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from oauthlib.oauth2 import OAuth2Error
from sqlalchemy import text


router = APIRouter(prefix="/api/calendar", tags=["calendar"])
logger = logging.getLogger(__name__)

CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.readonly"
GOOGLE_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    CALENDAR_SCOPE,
]
STATE_COOKIE = "wristly_calendar_state"
VERIFIER_COOKIE = "wristly_calendar_verifier"
SESSION_COOKIE = "wristly_session"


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


def _google_identity(credentials, client_id: str) -> dict:
    """Verify Google's identity token and return its user information."""
    if not credentials.id_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google did not return account information",
        )
    return google_id_token.verify_oauth2_token(
        credentials.id_token,
        GoogleRequest(),
        client_id,
        clock_skew_in_seconds=10,
    )


def _fernet(settings) -> Fernet:
    if settings.calendar_token_encryption_key is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Calendar saving is not configured",
        )
    return Fernet(settings.calendar_token_encryption_key.get_secret_value().encode())


def _session_user_id(request: Request, settings) -> int:
    session = request.cookies.get(SESSION_COOKIE)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in with Google first",
        )
    try:
        return int(_fernet(settings).decrypt(session.encode()).decode())
    except (InvalidToken, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in with Google again",
        ) from error


def _load_saved_credentials(databases, settings, user_id: int) -> Credentials:
    if databases is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection is not configured",
        )
    with databases.user_accounts.connect() as connection:
        encrypted_token = connection.execute(
            text(
                'SELECT refresh_token_encrypted FROM "Calendar" '
                "WHERE user_id = :user_id"
            ),
            {"user_id": user_id},
        ).scalar_one_or_none()
    if not encrypted_token:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No Google Calendar connection was found",
        )
    try:
        refresh_token = _fernet(settings).decrypt(encrypted_token.encode()).decode()
    except InvalidToken as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The saved calendar connection could not be read",
        ) from error
    return Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret.get_secret_value(),
        scopes=GOOGLE_SCOPES,
    )


def _upcoming_events(credentials) -> list[dict]:
    calendar = build("calendar", "v3", credentials=credentials)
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
    return [
        {
            "name": event.get("summary", "Untitled event"),
            "start": event.get("start", {}).get("dateTime")
            or event.get("start", {}).get("date"),
            "end": event.get("end", {}).get("dateTime")
            or event.get("end", {}).get("date"),
        }
        for event in result.get("items", [])
    ]


def _save_google_connection(databases, settings, identity: dict, refresh_token: str) -> int:
    """Create or update the Google user and encrypted calendar connection."""
    if databases is None or settings.calendar_token_encryption_key is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Calendar saving is not configured",
        )

    google_user_id = identity.get("sub")
    email = identity.get("email")
    if not google_user_id or not email or not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google did not return the information needed to save this account",
        )

    encrypted_token = _fernet(settings).encrypt(refresh_token.encode()).decode()
    username = f"google_{google_user_id[-20:]}"

    with databases.user_accounts.begin() as connection:
        user_id = connection.execute(
            text(
                'SELECT user_id FROM "User" '
                "WHERE google_user_id = :google_user_id OR email = :email "
                "ORDER BY CASE WHEN google_user_id = :google_user_id THEN 0 ELSE 1 END "
                "LIMIT 1"
            ),
            {"google_user_id": google_user_id, "email": email},
        ).scalar_one_or_none()

        if user_id is None:
            user_id = connection.execute(
                text(
                    'INSERT INTO "User" (username, google_user_id, email) '
                    "VALUES (:username, :google_user_id, :email) RETURNING user_id"
                ),
                {
                    "username": username,
                    "google_user_id": google_user_id,
                    "email": email,
                },
            ).scalar_one()
        else:
            connection.execute(
                text(
                    'UPDATE "User" SET google_user_id = :google_user_id, email = :email '
                    "WHERE user_id = :user_id"
                ),
                {
                    "user_id": user_id,
                    "google_user_id": google_user_id,
                    "email": email,
                },
            )

        connection.execute(
            text(
                'INSERT INTO "Calendar" '
                "(user_id, refresh_token_encrypted) "
                "VALUES (:user_id, :token) "
                "ON CONFLICT (user_id) DO UPDATE SET "
                "refresh_token_encrypted = EXCLUDED.refresh_token_encrypted"
            ),
            {"user_id": user_id, "token": encrypted_token},
        )

    return user_id


@router.get("/connect")
def connect_calendar(request: Request) -> RedirectResponse:
    """Send the user to Google to approve read-only calendar access."""
    settings = _require_calendar_settings(request)
    state_value = secrets.token_urlsafe(32)
    flow = Flow.from_client_config(
        _client_config(settings), scopes=GOOGLE_SCOPES, state=state_value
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
        scopes=GOOGLE_SCOPES,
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

    identity = _google_identity(flow.credentials, settings.google_client_id)
    user_id = _save_google_connection(
        request.app.state.databases,
        settings,
        identity,
        flow.credentials.refresh_token,
    )

    try:
        events = _upcoming_events(flow.credentials)
    except HttpError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Google Calendar is temporarily unavailable",
        ) from error
    result = {
        "status": "connected",
        "user": {
            "user_id": user_id,
            "email": identity["email"],
            "name": identity.get("name"),
        },
        "events": events,
        "message": "Google account and calendar connection saved.",
    }
    pwa_url = "/" if request.app.state.pwa_hosted else settings.pwa_url
    response = (
        RedirectResponse(f"{pwa_url}?calendar=connected")
        if settings.environment == "production"
        else JSONResponse(result)
    )
    response.delete_cookie(STATE_COOKIE)
    response.delete_cookie(VERIFIER_COOKIE)
    response.set_cookie(
        SESSION_COOKIE,
        _fernet(settings).encrypt(str(user_id).encode()).decode(),
        httponly=True,
        samesite="none" if settings.environment == "production" else "lax",
        secure=settings.environment == "production",
        max_age=60 * 60 * 24 * 7,
    )
    return response


@router.get("/events")
def get_calendar_events(request: Request) -> dict:
    """Return upcoming events using the signed-in user's saved connection."""
    settings = _require_calendar_settings(request)
    user_id = _session_user_id(request, settings)
    credentials = _load_saved_credentials(
        request.app.state.databases, settings, user_id
    )
    try:
        credentials.refresh(GoogleRequest())
        events = _upcoming_events(credentials)
    except RefreshError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Connect Google Calendar again",
        ) from error
    except HttpError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Google Calendar is temporarily unavailable",
        ) from error
    return {"events": events}
