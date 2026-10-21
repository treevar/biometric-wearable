from copy import deepcopy

import pytest
from pydantic import ValidationError

from app.schemas.measurement_batch import MeasurementBatchV1


@pytest.fixture
def valid_batch() -> dict:
    return {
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
            },
            {
                "offset_ms": 882,
                "heart_rate_bpm": 69,
                "rr_interval_ms": 870,
                "quality_score": 0.94,
            },
        ],
        "movement_summaries": [
            {
                "offset_ms": 0,
                "movement_level": 0.18,
                "movement_count": 3,
                "quality_score": 0.94,
            },
            {
                "offset_ms": 60_000,
                "movement_level": 0.10,
                "movement_count": 1,
                "quality_score": 0.96,
            },
        ],
    }


def test_valid_processed_batch(valid_batch):
    batch = MeasurementBatchV1.model_validate(valid_batch)
    assert batch.heart_readings[0].heart_rate_bpm == 68
    assert batch.movement_summaries[0].movement_count == 3


@pytest.mark.parametrize("field", ["device_id", "batch_id", "recorded_at"])
def test_required_batch_metadata_cannot_be_omitted(valid_batch, field):
    payload = deepcopy(valid_batch)
    payload.pop(field)
    with pytest.raises(ValidationError):
        MeasurementBatchV1.model_validate(payload)


def test_timestamp_must_be_utc(valid_batch):
    valid_batch["recorded_at"] = "2026-10-01T03:00:00-05:00"
    with pytest.raises(ValidationError, match="must be UTC"):
        MeasurementBatchV1.model_validate(valid_batch)


def test_reading_offsets_must_be_strictly_increasing(valid_batch):
    valid_batch["heart_readings"][1]["offset_ms"] = 0
    with pytest.raises(ValidationError, match="strictly increasing"):
        MeasurementBatchV1.model_validate(valid_batch)


def test_at_least_one_reading_type_is_required(valid_batch):
    valid_batch["heart_readings"] = None
    valid_batch["movement_summaries"] = None
    with pytest.raises(ValidationError, match="at least one reading type"):
        MeasurementBatchV1.model_validate(valid_batch)


def test_unknown_fields_are_rejected(valid_batch):
    valid_batch["duration_seconds"] = 60
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        MeasurementBatchV1.model_validate(valid_batch)


def test_raw_sensor_fields_are_rejected(valid_batch):
    valid_batch["ppg"] = {"red": 102340, "infrared": 114820}
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        MeasurementBatchV1.model_validate(valid_batch)


@pytest.mark.parametrize("offsets", [(0, 60_000), (12, 60_012), (882, 60_895)])
def test_movement_offsets_preserve_actual_window_start_times(valid_batch, offsets):
    for summary, offset in zip(valid_batch["movement_summaries"], offsets):
        summary["offset_ms"] = offset
    batch = MeasurementBatchV1.model_validate(valid_batch)
    assert [summary.offset_ms for summary in batch.movement_summaries] == list(offsets)


@pytest.mark.parametrize("offsets", [(-1, 60_012), (12, 12), (60_012, 12)])
def test_invalid_movement_offsets_are_rejected(valid_batch, offsets):
    for summary, offset in zip(valid_batch["movement_summaries"], offsets):
        summary["offset_ms"] = offset
    with pytest.raises(ValidationError):
        MeasurementBatchV1.model_validate(valid_batch)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("heart_rate_bpm", 300),
        ("rr_interval_ms", 100),
        ("quality_score", 1.1),
    ],
)
def test_invalid_heart_values_are_rejected(valid_batch, field, value):
    valid_batch["heart_readings"][0][field] = value
    with pytest.raises(ValidationError):
        MeasurementBatchV1.model_validate(valid_batch)
