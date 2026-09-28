from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_valid_wearable_batch_is_accepted():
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
                "offset_ms": 0,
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