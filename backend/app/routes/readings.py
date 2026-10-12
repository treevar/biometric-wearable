"""Routes that receive wearable measurements."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import text

from app.schemas.measurement_batch import MeasurementBatchV1


router = APIRouter(
    prefix="/api/readings",
    tags=["readings"],
)


class UploadResponse(BaseModel):
    status: str
    batch_id: str


def _reading_timestamp(recorded_at: datetime, offset_ms: int) -> datetime:
    """Return a timezone-free UTC timestamp for the current database columns."""
    return (recorded_at + timedelta(milliseconds=offset_ms)).replace(tzinfo=None)


def _save_batch(databases, batch: MeasurementBatchV1) -> None:
    if databases is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection is not configured",
        )

    with databases.user_data.begin() as connection:
        database_device_id = connection.execute(
            text(
                'SELECT device_id FROM "Device" '
                "WHERE device_name = :device_name ORDER BY device_id LIMIT 1"
            ),
            {"device_name": batch.device_id},
        ).scalar_one_or_none()
        if database_device_id is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Device '{batch.device_id}' is not registered",
            )

        database_batch_id = connection.execute(
            text(
                'INSERT INTO "UploadBatch" '
                "(device_id, upload_timestamp, battery_percent) "
                "VALUES (:device_id, :upload_timestamp, :battery_percent) "
                "RETURNING batch_id"
            ),
            {
                "device_id": database_device_id,
                "upload_timestamp": datetime.now(timezone.utc).replace(tzinfo=None),
                "battery_percent": batch.battery_percent,
            },
        ).scalar_one()

        if batch.heart_readings:
            connection.execute(
                text(
                    'INSERT INTO "HeartReading" '
                    "(batch_id, timestamp, heart_rate_bpm, r_interval_ms, quality_score) "
                    "VALUES (:batch_id, :timestamp, :heart_rate_bpm, "
                    ":r_interval_ms, :quality_score)"
                ),
                [
                    {
                        "batch_id": database_batch_id,
                        "timestamp": _reading_timestamp(
                            batch.recorded_at, reading.offset_ms
                        ),
                        "heart_rate_bpm": round(reading.heart_rate_bpm),
                        "r_interval_ms": reading.rr_interval_ms,
                        "quality_score": reading.quality_score,
                    }
                    for reading in batch.heart_readings
                ],
            )

        if batch.movement_summaries:
            connection.execute(
                text(
                    'INSERT INTO "MovementSummary" '
                    "(batch_id, timestamp, movement_level, movement_count, quality_score) "
                    "VALUES (:batch_id, :timestamp, :movement_level, "
                    ":movement_count, :quality_score)"
                ),
                [
                    {
                        "batch_id": database_batch_id,
                        "timestamp": _reading_timestamp(
                            batch.recorded_at, summary.offset_ms
                        ),
                        "movement_level": summary.movement_level,
                        "movement_count": summary.movement_count,
                        "quality_score": summary.quality_score,
                    }
                    for summary in batch.movement_summaries
                ],
            )


@router.post(
    "/batches",
    response_model=UploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def upload_batch(request: Request, batch: MeasurementBatchV1) -> UploadResponse:
    _save_batch(request.app.state.databases, batch)
    return UploadResponse(
        status="accepted",
        batch_id=batch.batch_id,
    )
