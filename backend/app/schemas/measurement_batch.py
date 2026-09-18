"""Version 1 of the wearable measurement upload contract."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


DeviceId = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")]
BatchId = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")]


class ContractModel(BaseModel):
    """Reject unknown fields so firmware mistakes are visible immediately."""

    model_config = ConfigDict(extra="forbid")


class PpgSample(ContractModel):
    """One raw MAX30102 reading; values use the sensor's unsigned ADC counts."""

    offset_ms: int = Field(ge=0)
    red: int = Field(ge=0, le=262_143)
    infrared: int = Field(ge=0, le=262_143)


class AccelerationSample(ContractModel):
    """One MPU6050 acceleration reading in meters per second squared."""

    offset_ms: int = Field(ge=0)
    x_mps2: float = Field(ge=-200, le=200)
    y_mps2: float = Field(ge=-200, le=200)
    z_mps2: float = Field(ge=-200, le=200)


class PpgStream(ContractModel):
    sensor: Literal["MAX30102"] = "MAX30102"
    sample_rate_hz: float = Field(gt=0, le=1_000)
    led_current_red_ma: float | None = Field(default=None, ge=0, le=100)
    led_current_infrared_ma: float | None = Field(default=None, ge=0, le=100)
    samples: list[PpgSample] = Field(min_length=1, max_length=5_000)

    @field_validator("samples")
    @classmethod
    def offsets_must_increase(cls, samples: list[PpgSample]) -> list[PpgSample]:
        offsets = [sample.offset_ms for sample in samples]
        if any(current <= previous for previous, current in zip(offsets, offsets[1:])):
            raise ValueError("PPG sample offsets must be strictly increasing")
        return samples


class MotionStream(ContractModel):
    sensor: Literal["MPU6050"] = "MPU6050"
    sample_rate_hz: float = Field(gt=0, le=1_000)
    accelerometer_range_g: Literal[2, 4, 8, 16]
    samples: list[AccelerationSample] = Field(min_length=1, max_length=5_000)

    @field_validator("samples")
    @classmethod
    def offsets_must_increase(
        cls, samples: list[AccelerationSample]
    ) -> list[AccelerationSample]:
        offsets = [sample.offset_ms for sample in samples]
        if any(current <= previous for previous, current in zip(offsets, offsets[1:])):
            raise ValueError("motion sample offsets must be strictly increasing")
        return samples


class MeasurementBatchV1(ContractModel):
    """A retry-safe batch sent by a wearable or development simulator."""

    schema_version: Literal["1.0"]
    device_id: DeviceId
    batch_id: BatchId
    recorded_at: datetime = Field(
        description="UTC timestamp for offset_ms=0, formatted as ISO 8601 with Z"
    )
    battery_percent: float | None = Field(default=None, ge=0, le=100)
    firmware_version: str | None = Field(
        default=None, min_length=1, max_length=64
    )
    ppg: PpgStream | None = None
    motion: MotionStream | None = None

    @field_validator("recorded_at")
    @classmethod
    def timestamp_must_be_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("recorded_at must include a UTC offset")
        if value.utcoffset().total_seconds() != 0:
            raise ValueError("recorded_at must be UTC")
        return value

    @model_validator(mode="after")
    def at_least_one_sensor_stream(self) -> "MeasurementBatchV1":
        if self.ppg is None and self.motion is None:
            raise ValueError("at least one sensor stream is required")
        return self
