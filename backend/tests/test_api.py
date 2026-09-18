import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app


def test_health_is_public_and_returns_only_liveness():
    with TestClient(create_app(Settings(_env_file=None))) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_environment_overrides_dotenv(tmp_path, monkeypatch):
    dotenv = tmp_path / ".env"
    dotenv.write_text("WRISTLY_PORT=8001\n", encoding="utf-8")
    monkeypatch.setenv("WRISTLY_PORT", "9000")
    monkeypatch.setenv("WRISTLY_HOST", "0.0.0.0")
    monkeypatch.setenv("WRISTLY_ENVIRONMENT", "production")
    settings = Settings(_env_file=dotenv)
    assert (settings.port, settings.host, settings.environment) == (
        9000, "0.0.0.0", "production"
    )


@pytest.mark.parametrize("port", ["0", "65536", "invalid"])
def test_invalid_port_fails_configuration(port, monkeypatch):
    monkeypatch.setenv("WRISTLY_PORT", port)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
