from unittest.mock import MagicMock, patch
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.routes.readings import (
    _require_device_access,
    _save_batch,
    _token_hash,
    live_bpm,
)
from app.schemas.measurement_batch import MeasurementBatchV1


@patch("app.routes.readings._load_latest_reading")
def test_latest_wearable_reading_is_returned(load_latest_reading):
    load_latest_reading.return_value = {
        "device_id": "wearable-mock-001",
        "received_at": "2026-10-19T12:00:00",
        "battery_percent": 84,
        "heart_rate_bpm": 72,
        "heart_rate_timestamp": "2026-10-19T11:59:30",
        "movement_level": 0.24,
        "movement_count": 4,
        "movement_timestamp": "2026-10-19T11:59:00",
    }
    application = create_app(Settings(_env_file=None))

    with TestClient(application) as client:
        response = client.get("/api/readings/latest")

    assert response.status_code == 200
    assert response.json()["heart_rate_bpm"] == 72
    assert response.json()["movement_count"] == 4


def test_latest_wearable_reading_requires_database_configuration():
    application = create_app(Settings(_env_file=None))

    with TestClient(application) as client:
        response = client.get("/api/readings/latest")

    assert response.status_code == 503


@patch("app.routes.readings._save_batch")
@patch("app.routes.readings._require_device_access")
def test_valid_wearable_batch_is_accepted(require_device_access, save_batch):
    save_batch.return_value = True
    application = create_app(Settings(_env_file=None))

    batch = {
        "schema_version": "1.0",
        "device_id": "wearable-001",
        "batch_id": "wearable-001-000042",
        "recorded_at": "2026-10-01T03:00:00Z",
        "battery_percent": 82.5,
        "firmware_version": "0.1.0",
        "heart_readings": [
            {
                "offset_ms": 0,
                "heart_rate_bpm": 68,
                "rr_interval_ms": 882,
                "quality_score": 0.92,
            }
        ],
        "movement_summaries": [
            {
                "offset_ms": 60_012,
                "movement_level": 0.18,
                "movement_count": 3,
                "quality_score": 0.94,
            }
        ],
    }

    with TestClient(application) as client:
        response = client.post("/api/readings/batches", json=batch)

    assert response.status_code == 202
    assert response.json() == {
        "status": "accepted",
        "batch_id": "wearable-001-000042",
    }
    save_batch.assert_called_once()
    require_device_access.assert_called_once()
    assert save_batch.call_args.args[1].movement_summaries[0].offset_ms == 60_012


@patch("app.routes.readings._save_batch", return_value=False)
@patch("app.routes.readings._require_device_access")
def test_retried_batch_is_reported_as_duplicate(require_device_access, save_batch):
    application = create_app(Settings(_env_file=None))
    batch = {
        "schema_version": "1.0",
        "device_id": "wearable-001",
        "batch_id": "wearable-001-000042",
        "recorded_at": "2026-10-01T03:00:00Z",
        "heart_readings": [
            {
                "offset_ms": 0,
                "heart_rate_bpm": 68,
                "rr_interval_ms": 882,
            }
        ],
    }

    with TestClient(application) as client:
        response = client.post("/api/readings/batches", json=batch)

    assert response.status_code == 202
    assert response.json() == {
        "status": "duplicate",
        "batch_id": "wearable-001-000042",
    }


@patch("app.routes.readings._save_batch", return_value=True)
@patch("app.routes.readings._require_device_access")
def test_steps_from_a_batch_are_available_for_the_same_device(require_access, save_batch):
    application = create_app(Settings(_env_file=None))
    batch = {
        "schema_version": "1.0",
        "device_id": "steps-demo-test",
        "batch_id": "current",
        "recorded_at": "2026-12-10T12:00:00Z",
        "steps": 18,
        "movement_summaries": [{
            "offset_ms": 60_000,
            "movement_level": 0.12,
            "movement_count": 5,
        }],
    }

    with TestClient(application) as client:
        assert client.get("/api/readings/steps?device_id=steps-demo-test").status_code == 204
        assert client.post("/api/readings/batches", json=batch).status_code == 202
        older = dict(batch, batch_id="older", steps=5, recorded_at="2026-12-10T11:59:00Z")
        assert client.post("/api/readings/batches", json=older).status_code == 202
        assert client.get("/api/readings/steps?device_id=steps-demo-test").json() == 18
        assert client.get("/api/readings/steps?device_id=another-device").status_code == 204


def test_registered_device_token_is_accepted():
    result = MagicMock()
    result.scalar_one_or_none.return_value = _token_hash("test-device-secret")
    connection = MagicMock()
    connection.execute.return_value = result
    context = MagicMock()
    context.__enter__.return_value = connection
    databases = MagicMock()
    databases.user_data.connect.return_value = context

    _require_device_access(
        databases,
        "wearable-001",
        "Bearer test-device-secret",
    )


def test_incorrect_device_token_is_rejected():
    result = MagicMock()
    result.scalar_one_or_none.return_value = _token_hash("correct-secret")
    connection = MagicMock()
    connection.execute.return_value = result
    context = MagicMock()
    context.__enter__.return_value = connection
    databases = MagicMock()
    databases.user_data.connect.return_value = context

    try:
        _require_device_access(databases, "wearable-001", "Bearer wrong-secret")
    except Exception as error:
        assert error.status_code == 401
    else:
        raise AssertionError("An incorrect device token was accepted")


def test_duplicate_batch_does_not_save_measurements():
    device_result = MagicMock()
    device_result.scalar_one_or_none.return_value = 7
    duplicate_result = MagicMock()
    duplicate_result.scalar_one_or_none.return_value = None
    connection = MagicMock()
    connection.execute.side_effect = [device_result, duplicate_result]
    transaction = MagicMock()
    transaction.__enter__.return_value = connection
    databases = MagicMock()
    databases.user_data.begin.return_value = transaction
    batch = MeasurementBatchV1.model_validate(
        {
            "schema_version": "1.0",
            "device_id": "wearable-001",
            "batch_id": "wearable-001-000042",
            "recorded_at": "2026-10-01T03:00:00Z",
            "heart_readings": [
                {
                    "offset_ms": 0,
                    "heart_rate_bpm": 68,
                    "rr_interval_ms": 882,
                }
            ],
        }
    )

    assert _save_batch(databases, batch) is False
    assert connection.execute.call_count == 2


def test_upload_requires_database_configuration():
    application = create_app(Settings(_env_file=None))
    batch = {
        "schema_version": "1.0",
        "device_id": "wearable-001",
        "batch_id": "wearable-001-000042",
        "recorded_at": "2026-10-01T03:00:00Z",
        "heart_readings": [
            {
                "offset_ms": 0,
                "heart_rate_bpm": 68,
                "rr_interval_ms": 882,
                "quality_score": 0.92,
            }
        ],
    }

    with TestClient(application) as client:
        response = client.post("/api/readings/batches", json=batch)

    assert response.status_code == 503
    assert response.json() == {"detail": "Database connection is not configured"}


@patch("app.routes.readings._save_live_bpm")
def test_live_bpm_can_be_received_and_read(save_live_bpm):
    live_bpm.clear()
    application = create_app(Settings(_env_file=None))

    reading = {
        "device_id": "wearable-001",
        "heart_rate_bpm": 72,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }

    with patch("app.routes.readings._require_device_access"):
        with TestClient(application) as client:
            upload_response = client.post(
                "/api/readings/live_bpm",
                json=reading,
                headers={"Authorization": "Bearer test-device-token"},
            )

            get_response = client.get(
                "/api/readings/live_bpm",
                params={"device_id": "wearable-001"},
            )

    assert upload_response.status_code == 202
    save_live_bpm.assert_called_once()
    assert get_response.status_code == 200
    assert get_response.json()["heart_rate_bpm"] == 72

    live_bpm.clear()


@patch("app.routes.readings._load_heart_rate_history")
def test_heart_rate_history_is_returned(load_history):
    load_history.return_value = {
        "device_id": "wearable-001",
        "readings": [
            {
                "heart_rate_bpm": 72,
                "recorded_at": "2026-11-11T18:30:00Z",
            },
            {
                "heart_rate_bpm": 75,
                "recorded_at": "2026-11-11T18:31:00Z",
            },
        ],
    }
    application = create_app(Settings(_env_file=None))

    with TestClient(application) as client:
        response = client.get(
            "/api/readings/heart_rate/history",
            params={"device_id": "wearable-001", "hours": 24},
        )

    assert response.status_code == 200
    assert [item["heart_rate_bpm"] for item in response.json()["readings"]] == [72, 75]
    load_history.assert_called_once()


def test_heart_rate_history_rejects_excessive_range():
    application = create_app(Settings(_env_file=None))

    with TestClient(application) as client:
        response = client.get(
            "/api/readings/heart_rate/history",
            params={"device_id": "wearable-001", "hours": 169},
        )

    assert response.status_code == 422


def test_live_bpm_returns_no_content_when_device_has_not_sent_data():
    live_bpm.clear()
    application = create_app(Settings(_env_file=None))

    with TestClient(application) as client:
        response = client.get(
            "/api/readings/live_bpm",
            params={"device_id": "wearable-001"},
        )

    assert response.status_code == 204


def test_old_live_bpm_is_not_returned():
    live_bpm.clear()

    live_bpm["wearable-001"] = {
        "heart_rate_bpm": 72,
        "recorded_at": datetime.now(timezone.utc) - timedelta(seconds=31),
    }

    application = create_app(Settings(_env_file=None))

    with TestClient(application) as client:
        response = client.get(
            "/api/readings/live_bpm",
            params={"device_id": "wearable-001"},
        )

    assert response.status_code == 204
    assert "wearable-001" not in live_bpm
