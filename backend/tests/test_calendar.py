from unittest.mock import Mock, patch

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from oauthlib.oauth2 import OAuth2Error

from app.config import Settings
from app.main import create_app

TEST_ENCRYPTION_KEY = "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="


def calendar_settings() -> Settings:
    return Settings(
        _env_file=None,
        google_client_id="test-client",
        google_client_secret="test-secret",
        calendar_token_encryption_key=TEST_ENCRYPTION_KEY,
    )


def test_connect_requires_google_configuration():
    with TestClient(create_app(Settings(_env_file=None))) as client:
        response = client.get("/api/calendar/connect")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Google Calendar connection is not configured"
    }


@patch("app.routes.calendar.Flow.from_client_config")
def test_connect_redirects_to_google_and_sets_state_cookie(from_client_config):
    flow = Mock()
    flow.code_verifier = "test-code-verifier"
    flow.authorization_url.return_value = ("https://accounts.google.com/test", "state")
    from_client_config.return_value = flow

    with TestClient(create_app(calendar_settings())) as client:
        response = client.get("/api/calendar/connect", follow_redirects=False)

    assert response.status_code == 307
    assert response.headers["location"] == "https://accounts.google.com/test"
    assert "wristly_calendar_state=" in response.headers["set-cookie"]
    assert "HttpOnly" in response.headers["set-cookie"]


def test_callback_rejects_an_invalid_state():
    with TestClient(create_app(calendar_settings())) as client:
        client.cookies.set("wristly_calendar_state", "expected")
        client.cookies.set("wristly_calendar_verifier", "test-code-verifier")
        response = client.get(
            "/api/calendar/callback?state=wrong&code=test-code",
        )

    assert response.status_code == 400
    assert response.json() == {"detail": "Invalid calendar connection state"}


@patch("app.routes.calendar._save_google_connection", return_value=7)
@patch(
    "app.routes.calendar._google_identity",
    return_value={"sub": "123", "email": "student@example.com", "name": "Student"},
)
@patch("app.routes.calendar.build")
@patch("app.routes.calendar.Flow.from_client_config")
def test_callback_returns_upcoming_events(
    from_client_config, build, google_identity, save_connection
):
    flow = Mock()
    flow.credentials.refresh_token = "refresh-token"
    from_client_config.return_value = flow
    execute = build.return_value.events.return_value.list.return_value.execute
    execute.return_value = {
        "items": [
            {
                "summary": "Capstone meeting",
                "start": {"dateTime": "2026-10-10T14:00:00-05:00"},
                "end": {"dateTime": "2026-10-10T15:00:00-05:00"},
            }
        ]
    }

    with TestClient(create_app(calendar_settings())) as client:
        client.cookies.set("wristly_calendar_state", "expected")
        client.cookies.set("wristly_calendar_verifier", "test-code-verifier")
        response = client.get(
            "/api/calendar/callback?state=expected&code=test-code"
        )

    assert response.status_code == 200
    assert response.json()["status"] == "connected"
    assert response.json()["user"] == {
        "user_id": 7,
        "email": "student@example.com",
        "name": "Student",
    }
    assert response.json()["events"] == [
        {
            "name": "Capstone meeting",
            "start": "2026-10-10T14:00:00-05:00",
            "end": "2026-10-10T15:00:00-05:00",
        }
    ]
    assert "wristly_session=" in response.headers["set-cookie"]


@patch("app.routes.calendar._save_google_connection", return_value=7)
@patch(
    "app.routes.calendar._google_identity",
    return_value={"sub": "123", "email": "student@example.com"},
)
@patch("app.routes.calendar.build")
@patch("app.routes.calendar.Flow.from_client_config")
def test_callback_returns_an_empty_list_when_calendar_is_empty(
    from_client_config, build, google_identity, save_connection
):
    flow = Mock()
    flow.credentials.refresh_token = "refresh-token"
    from_client_config.return_value = flow
    build.return_value.events.return_value.list.return_value.execute.return_value = {
        "items": []
    }

    with TestClient(create_app(calendar_settings())) as client:
        client.cookies.set("wristly_calendar_state", "expected")
        client.cookies.set("wristly_calendar_verifier", "test-code-verifier")
        response = client.get(
            "/api/calendar/callback?state=expected&code=test-code"
        )

    assert response.status_code == 200
    assert response.json()["events"] == []


@patch("app.routes.calendar.Flow.from_client_config")
def test_callback_handles_denied_permission(from_client_config):
    flow = Mock()
    flow.fetch_token.side_effect = OAuth2Error("permission denied")
    from_client_config.return_value = flow

    with TestClient(create_app(calendar_settings())) as client:
        client.cookies.set("wristly_calendar_state", "expected")
        client.cookies.set("wristly_calendar_verifier", "test-code-verifier")
        response = client.get(
            "/api/calendar/callback?state=expected&code=test-code"
        )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "Google Calendar permission was denied or expired"
    }


def test_saved_events_require_google_login():
    with TestClient(create_app(calendar_settings())) as client:
        response = client.get("/api/calendar/events")

    assert response.status_code == 401
    assert response.json() == {"detail": "Sign in with Google first"}


@patch("app.routes.calendar._upcoming_events")
@patch("app.routes.calendar._load_saved_credentials")
def test_saved_events_use_the_signed_in_users_connection(
    load_saved_credentials, upcoming_events
):
    credentials = Mock()
    load_saved_credentials.return_value = credentials
    upcoming_events.return_value = [
        {
            "name": "Capstone meeting",
            "start": "2026-10-12T13:00:00-05:00",
            "end": "2026-10-12T14:00:00-05:00",
        }
    ]
    session = Fernet(TEST_ENCRYPTION_KEY.encode()).encrypt(b"7").decode()

    with TestClient(create_app(calendar_settings())) as client:
        client.cookies.set("wristly_session", session)
        response = client.get("/api/calendar/events")

    assert response.status_code == 200
    assert response.json() == {"events": upcoming_events.return_value}
    load_saved_credentials.assert_called_once_with(None, client.app.state.settings, 7)
    credentials.refresh.assert_called_once()
