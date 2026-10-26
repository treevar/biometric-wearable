"""Routes that receive wearable measurements."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request, status, Response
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


class LatestReadingResponse(BaseModel):
    device_id: str
    received_at: datetime | None
    battery_percent: float | None
    heart_rate_bpm: int | None
    heart_rate_timestamp: datetime | None
    movement_level: float | None
    movement_count: int | None
    movement_timestamp: datetime | None

class LiveBPMUpload(BaseModel):
    device_id: str
    heart_rate_bpm: int
    recorded_at: datetime

class LiveBPMRequest(BaseModel):
    device_id: str

class LiveBPMResponse(BaseModel):
    heart_rate_bpm: int
    recorded_at: datetime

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


def _load_latest_reading(databases) -> LatestReadingResponse:
    if databases is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection is not configured",
        )

    with databases.user_data.connect() as connection:
        batch = connection.execute(
            text(
                'SELECT b.batch_id, b.upload_timestamp, b.battery_percent, '
                'd.device_name FROM "UploadBatch" b '
                'JOIN "Device" d ON d.device_id = b.device_id '
                "ORDER BY b.upload_timestamp DESC, b.batch_id DESC LIMIT 1"
            )
        ).mappings().first()
        if batch is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No wearable data has been uploaded yet",
            )

        heart = connection.execute(
            text(
                'SELECT heart_rate_bpm, timestamp FROM "HeartReading" '
                "WHERE batch_id = :batch_id "
                "ORDER BY timestamp DESC, heart_reading_id DESC LIMIT 1"
            ),
            {"batch_id": batch["batch_id"]},
        ).mappings().first()
        movement = connection.execute(
            text(
                'SELECT movement_level, movement_count, timestamp '
                'FROM "MovementSummary" WHERE batch_id = :batch_id '
                "ORDER BY timestamp DESC, movement_summary_id DESC LIMIT 1"
            ),
            {"batch_id": batch["batch_id"]},
        ).mappings().first()

    return LatestReadingResponse(
        device_id=batch["device_name"],
        received_at=batch["upload_timestamp"],
        battery_percent=float(batch["battery_percent"]) if batch["battery_percent"] is not None else None,
        heart_rate_bpm=heart["heart_rate_bpm"] if heart else None,
        heart_rate_timestamp=heart["timestamp"] if heart else None,
        movement_level=float(movement["movement_level"]) if movement else None,
        movement_count=movement["movement_count"] if movement else None,
        movement_timestamp=movement["timestamp"] if movement else None,
    )


@router.get("/latest", response_model=LatestReadingResponse)
def latest_reading(request: Request) -> LatestReadingResponse:
    return _load_latest_reading(request.app.state.databases)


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

# stores live bpm for each device
live_bpm = {}

@router.post(
    "/live_bpm",
    status_code=status.HTTP_202_ACCEPTED
)
def recv_live_bpm(data: LiveBPMUpload):
    live_bpm[data.device_id] = { 'heart_rate_bpm': data.heart_rate_bpm, 'recorded_at' : data.recorded_at }
    return Response(status_code=status.HTTP_202_ACCEPTED)

@router.get(
    "/live_bpm",
    response_model=LiveBPMResponse,
    responses={
        status.HTTP_204_NO_CONTENT: {"description": "Device has no data available"}
    }
)
def send_live_bpm(data: LiveBPMRequest):
    cur_bpm = live_bpm.get(data.device_id)
    if(not cur_bpm): # No data from device yet
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return cur_bpm
