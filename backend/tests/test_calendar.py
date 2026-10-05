from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def calendar_settings() -> Settings:
    return Settings(
        _env_file=None,
        google_client_id="test-client",
        google_client_secret="test-secret",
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
        response = client.get(
            "/api/calendar/callback?state=wrong&code=test-code",
            cookies={"wristly_calendar_state": "expected"},
        )

    assert response.status_code == 400
    assert response.json() == {"detail": "Invalid calendar connection state"}
