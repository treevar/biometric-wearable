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
        "ppg": {
            "sensor": "MAX30102",
            "sample_rate_hz": 50,
            "led_current_red_ma": 6.4,
            "led_current_infrared_ma": 6.4,
            "samples": [
                {"offset_ms": 0, "red": 102340, "infrared": 114820},
                {"offset_ms": 20, "red": 102415, "infrared": 114910},
            ],
        },
        "motion": {
            "sensor": "MPU6050",
            "sample_rate_hz": 25,
            "accelerometer_range_g": 2,
            "samples": [
                {"offset_ms": 0, "x_mps2": 0.04, "y_mps2": -0.08, "z_mps2": 9.79},
                {"offset_ms": 40, "x_mps2": 0.05, "y_mps2": -0.07, "z_mps2": 9.80},
            ],
        },
    }


def test_valid_batch_accepts_independent_sensor_rates(valid_batch):
    batch = MeasurementBatchV1.model_validate(valid_batch)
    assert batch.ppg.sample_rate_hz == 50
    assert batch.motion.sample_rate_hz == 25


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


def test_sample_offsets_must_be_strictly_increasing(valid_batch):
    valid_batch["ppg"]["samples"][1]["offset_ms"] = 0
    with pytest.raises(ValidationError, match="strictly increasing"):
        MeasurementBatchV1.model_validate(valid_batch)


def test_at_least_one_sensor_stream_is_required(valid_batch):
    valid_batch["ppg"] = None
    valid_batch["motion"] = None
    with pytest.raises(ValidationError, match="at least one sensor stream"):
        MeasurementBatchV1.model_validate(valid_batch)


def test_unknown_fields_are_rejected(valid_batch):
    valid_batch["is_simulated"] = True
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        MeasurementBatchV1.model_validate(valid_batch)


def test_raw_ppg_must_fit_18_bit_adc(valid_batch):
    valid_batch["ppg"]["samples"][0]["red"] = 262_144
    with pytest.raises(ValidationError):
        MeasurementBatchV1.model_validate(valid_batch)
