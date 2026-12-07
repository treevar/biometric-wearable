"""Database queries used by the dashboard endpoint."""

from sqlalchemy import text
from sqlalchemy.engine import Engine
from datetime import datetime

HEART_QUERY = text("""
    SELECT
        h.heart_reading_id,
        h."timestamp",
        h.heart_rate_bpm,
        h.r_interval_ms,
        h.quality_score
    FROM "HeartReading" AS h
    JOIN "UploadBatch" AS b
        ON h.batch_id = b.batch_id
    JOIN "Device" AS d
        ON b.device_id = d.device_id
    WHERE d.user_id = :user_id
      AND h."timestamp" >= :start_utc
      AND h."timestamp" < :end_utc
    ORDER BY h."timestamp" ASC, h.heart_reading_id ASC
""")

MOVEMENT_QUERY = text("""
    SELECT
        m.movement_summary_id,
        m."timestamp",
        m.movement_level,
        m.movement_count,
        m.quality_score
    FROM "MovementSummary" AS m
    JOIN "UploadBatch" AS b
        ON m.batch_id = b.batch_id
    JOIN "Device" AS d
        ON b.device_id = d.device_id
    WHERE d.user_id = :user_id
      AND m."timestamp" >= :start_utc
      AND m."timestamp" < :end_utc
    ORDER BY m."timestamp" ASC, m.movement_summary_id ASC
""")

FATIGUE_QUERY = text("""
    SELECT
        f.fatigue_score_id,
        f."timestamp",
        f.fatigue_score
    FROM "FatigueScore" AS f
    JOIN "Device" AS d
        ON f.device_id = d.device_id
    WHERE f.user_id = :user_id
      AND d.user_id = :user_id
      AND f."timestamp" >= :start_utc
      AND f."timestamp" < :end_utc
    ORDER BY f."timestamp" ASC, f.fatigue_score_id ASC
""")

CALENDAR_QUERY = text("""
    SELECT EXISTS (
        SELECT 1
        FROM "Calendar"
        WHERE user_id = :user_id
          AND refresh_token_encrypted IS NOT NULL
    )
""")

def get_dashboard_readings(
    engine: Engine,
    user_id: int,
    start_utc: datetime,
    end_utc: datetime
) -> dict:
    """
    Retrieve dashboard readings for a specific user
    within the provided UTC date range.

    Assumes database timestamps are stored as UTC
    without timezone information.
    """

    params = {
        'user_id': user_id,
        'start_utc': start_utc,
        'end_utc': end_utc
    }

    with engine.connect() as connection:

        # Retrieve heart rate readings
        heart_results = connection.execute(
            HEART_QUERY, params
        ).mappings().all()

        # Retrieve movement readings
        movement_results = connection.execute(
            MOVEMENT_QUERY, params
        ).mappings().all()

        # Retrieve fatigue scores
        fatigue_results = connection.execute(
            FATIGUE_QUERY, params
        ).mappings().all()

        # Check whether the calendar is connected
        calendar_connected = connection.execute(
            CALENDAR_QUERY,
            {'user_id': user_id}
        ).scalar_one()

    return {
        'heart': [dict(row) for row in heart_results],
        'movement': [dict(row) for row in movement_results],
        'fatigue': [dict(row) for row in fatigue_results],
        'calendar_connected': calendar_connected
    }