"""Version 1 of the wearable measurement upload contract."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


DeviceId = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")]
BatchId = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")]


class ContractModel(BaseModel):
    """Reject unknown fields so firmware mistakes are visible immediately."""

    model_config = ConfigDict(extra="forbid")


class HeartReading(ContractModel):
    """Heart information calculated on the ESP32 from MAX30102 readings."""

    offset_ms: int = Field(ge=0)
    heart_rate_bpm: float = Field(ge=20, le=250)
    rr_interval_ms: int = Field(ge=240, le=3_000)
    quality_score: float | None = Field(default=None, ge=0, le=1)


class MovementSummary(ContractModel):
    """Approximately one minute of movement, timestamped at the window's actual start."""

    offset_ms: int = Field(ge=0)
    movement_level: float = Field(ge=0, le=1)
    movement_count: int = Field(ge=0)
    quality_score: float | None = Field(default=None, ge=0, le=1)


class MeasurementBatchV1(ContractModel):
    """A retry-safe batch sent by a wearable or development simulator."""

    schema_version: Literal["1.0"]
    device_id: DeviceId
    batch_id: BatchId
    recorded_at: datetime = Field(
        description="UTC timestamp for offset_ms=0, formatted as ISO 8601 with Z"
    )
    battery_percent: float | None = Field(default=None, ge=0, le=100)
    firmware_version: str | None = Field(default=None, min_length=1, max_length=64)
    steps: int | None = Field(default=None, ge=0)
    heart_readings: list[HeartReading] | None = Field(
        default=None, min_length=1, max_length=5_000
    )
    movement_summaries: list[MovementSummary] | None = Field(
        default=None, min_length=1, max_length=1_440
    )

    @field_validator("recorded_at")
    @classmethod
    def timestamp_must_be_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("recorded_at must include a UTC offset")
        if value.utcoffset().total_seconds() != 0:
            raise ValueError("recorded_at must be UTC")
        return value

    @field_validator("heart_readings", "movement_summaries")
    @classmethod
    def offsets_must_increase(cls, readings):
        if readings is None:
            return readings
        offsets = [reading.offset_ms for reading in readings]
        if any(current <= previous for previous, current in zip(offsets, offsets[1:])):
            raise ValueError("reading offsets must be strictly increasing")
        return readings

    @model_validator(mode="after")
    def at_least_one_reading_type(self) -> "MeasurementBatchV1":
        if self.heart_readings is None and self.movement_summaries is None:
            raise ValueError("at least one reading type is required")
        return self
