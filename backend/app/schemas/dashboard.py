"""Response models for the dashboard REST API"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

class DateRange(BaseModel):
    start: datetime
    end_exclusive: datetime

class HeartReadingResponse(BaseModel):
    heart_reading_id: int
    timestamp: datetime
    heart_rate_bpm: int | None = None
    r_interval_ms: int | None = None
    quality_score: float | None = None

class MovementReadingResponse(BaseModel):
    movement_summary_id: int
    timestamp: datetime
    movement_level: float | None = None
    movement_count: int | None = None
    quality_score: float | None = None

class FatigueReadingResponse(BaseModel):
    fatigue_score_id: int
    timestamp: datetime
    fatigue_score: float | None = None

class HealthSummary(BaseModel):
    average_heart_rate_bpm: float | None = None
    latest_heart_rate_bpm: int | None = None
    average_movement_level: float | None = None
    total_movement_count: int = 0
    latest_fatigue_score: float | None = None

class RecentReadings(BaseModel):
    heart: list[HeartReadingResponse] = Field(default_factory=list)
    movement: list[MovementReadingResponse] = Field(default_factory=list)
    fatigue: list[FatigueReadingResponse] = Field(default_factory=list)

class CalendarResponse(BaseModel):
    status: Literal['not_connected', 'connected', 'unavailable']
    events: list[dict] = Field(default_factory=list)

class SleepResponse(BaseModel):
    status: Literal['not_connected', 'connected', 'unavailable']
    events: list[dict] = Field(default_factory=list)

class DashboardResponse(BaseModel):
    date: date
    timezone: str
    date_range: DateRange
    data_source: Literal['database', 'mock']
    summary: HealthSummary
    recent_readings: RecentReadings
    calendar: CalendarResponse
    sleep: SleepResponse