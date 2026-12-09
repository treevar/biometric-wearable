from unittest.mock import MagicMock

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.routes.calendar import SESSION_COOKIE


@pytest.fixture
def hosted_app(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<h1>Wristly</h1>", encoding="utf-8")
    (tmp_path / "manifest.json").write_text('{"name":"Wristly"}', encoding="utf-8")
    monkeypatch.setattr("app.main.PWA_DIRECTORY", tmp_path)
    return create_app(Settings(
        _env_file=None,
        calendar_token_encryption_key=Fernet.generate_key().decode(),
    ))


def test_hosted_app_serves_pwa_and_preserves_api(hosted_app):
    with TestClient(hosted_app) as client:
        assert "Wristly" in client.get("/").text
        assert client.get("/manifest.json").json() == {"name": "Wristly"}
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/docs").status_code == 200


def test_hosted_readings_require_google_session(hosted_app):
    with TestClient(hosted_app) as client:
        for path in (
            "/api/readings/latest",
            "/api/readings/live_bpm?device_id=demo",
            "/api/readings/heart_rate/history?device_id=demo",
        ):
            assert client.get(path).status_code == 401


def test_hosted_readings_scope_to_signed_in_owner(hosted_app):
    databases = MagicMock()
    hosted_app.state.databases = databases
    connect = databases.user_data.connect.return_value.__enter__.return_value
    connect.execute.return_value.mappings.return_value.first.return_value = None
    connect.execute.return_value.scalars.return_value.all.return_value = [2]
    key = hosted_app.state.settings.calendar_token_encryption_key.get_secret_value()

    with TestClient(hosted_app) as client:
        client.cookies.set(SESSION_COOKIE, Fernet(key.encode()).encrypt(b"1").decode())
        assert client.get("/api/readings/latest").status_code == 404
        query, parameters = connect.execute.call_args.args
        assert 'WHERE d.user_id = :owner_id' in str(query)
        assert parameters == {"owner_id": 1}
        assert client.get("/api/readings/live_bpm?device_id=other").status_code == 404
        assert client.get("/api/readings/heart_rate/history?device_id=other").status_code == 404
