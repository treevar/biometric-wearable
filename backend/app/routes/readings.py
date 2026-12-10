"""Routes that receive wearable measurements."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query, Request, status, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.routes.calendar import _session_user_id
from app.schemas.measurement_batch import MeasurementBatchV1


router = APIRouter(
    prefix="/api/readings",
    tags=["readings"],
)

step_counts: dict[str, tuple[datetime, int]] = {}
step_counts_lock = Lock()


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
    resting_heart_rate_bpm: int | None = None
    steps: int | None = None

class LiveBPMUpload(BaseModel):
    device_id: str
    heart_rate_bpm: int = Field(ge=20, le=250)
    recorded_at: datetime

class LiveBPMResponse(BaseModel):
    heart_rate_bpm: int
    recorded_at: datetime

class LiveStepsUpload(BaseModel):
    device_id: str
    steps: int = Field(ge=0)

class HeartRateHistoryResponse(BaseModel):
    device_id: str
    readings: list[LiveBPMResponse]

def _reading_timestamp(recorded_at: datetime, offset_ms: int) -> datetime:
    """Return a timezone-free UTC timestamp for the current database columns."""
    return (recorded_at + timedelta(milliseconds=offset_ms)).replace(tzinfo=None)


def _token_hash(token: str) -> str:
    """Return the protected value stored for a high-entropy device token."""
    return "sha256:" + hashlib.sha256(token.encode("utf-8")).hexdigest()


def _require_device_access(databases, device_name: str, authorization: str | None) -> None:
    """Reject an upload unless its bearer token belongs to the named device."""
    if databases is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection is not configured",
        )

    parts = authorization.split(maxsplit=1) if authorization else []
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid device token is required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    with databases.user_data.connect() as connection:
        stored_hash = connection.execute(
            text(
                'SELECT auth_token FROM "Device" '
                "WHERE device_name = :device_name ORDER BY device_id LIMIT 1"
            ),
            {"device_name": device_name},
        ).scalar_one_or_none()

    if stored_hash is None or not secrets.compare_digest(
        str(stored_hash), _token_hash(parts[1])
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid device token is required",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _save_batch(databases, batch: MeasurementBatchV1) -> bool:
    """Save a new batch and return False when the device already sent it."""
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
                "(device_id, external_batch_id, upload_timestamp, battery_percent) "
                "VALUES (:device_id, :external_batch_id, :upload_timestamp, :battery_percent) "
                "ON CONFLICT (device_id, external_batch_id) DO NOTHING "
                "RETURNING batch_id"
            ),
            {
                "device_id": database_device_id,
                "external_batch_id": batch.batch_id,
                "upload_timestamp": datetime.now(timezone.utc).replace(tzinfo=None),
                "battery_percent": batch.battery_percent,
            },
        ).scalar_one_or_none()

        if database_batch_id is None:
            return False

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

    return True


def _resting_heart_rate(connection, device_id: int) -> int | None:
    """Estimate resting BPM from at least three good readings in quiet batches."""
    return connection.execute(
        text(
            'SELECT round(percentile_cont(0.5) WITHIN GROUP '
            '(ORDER BY h.heart_rate_bpm)::numeric)::int '
            'FROM "HeartReading" h JOIN "UploadBatch" b USING (batch_id) '
            "WHERE b.device_id = :device_id "
            "AND h.timestamp >= (now() AT TIME ZONE 'UTC') - interval '24 hours' "
            "AND h.quality_score >= 0.8 "
            'AND EXISTS (SELECT 1 FROM "MovementSummary" m WHERE m.batch_id = h.batch_id) '
            'AND NOT EXISTS (SELECT 1 FROM "MovementSummary" m '
            'WHERE m.batch_id = h.batch_id AND (m.movement_count IS DISTINCT FROM 0 '
            'OR m.movement_level IS NULL OR m.movement_level > 0.10)) '
            "HAVING count(*) >= 3"
        ),
        {"device_id": device_id},
    ).scalar_one_or_none()


def _remember_steps(device_id: str, steps: int, recorded_at: datetime) -> None:
    with step_counts_lock:
        current = step_counts.get(device_id)
        if current is None or recorded_at >= current[0]:
            step_counts[device_id] = (recorded_at, steps)


def _latest_steps(device_id: str) -> int | None:
    current = step_counts.get(device_id)
    return current[1] if current is not None else None


def _load_latest_reading(databases, owner_id: int | None = None) -> LatestReadingResponse:
    if databases is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection is not configured",
        )

    owner_filter = 'WHERE d.user_id = :owner_id ' if owner_id is not None else ""
    with databases.user_data.connect() as connection:
        batch = connection.execute(
            text(
                'SELECT b.batch_id, b.device_id, b.upload_timestamp, b.battery_percent, '
                'd.device_name FROM "UploadBatch" b '
                'JOIN "Device" d ON d.device_id = b.device_id '
                f"{owner_filter}ORDER BY b.upload_timestamp DESC, b.batch_id DESC LIMIT 1"
            ),
            {"owner_id": owner_id},
        ).mappings().first()
        if batch is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No wearable data has been uploaded yet",
            )

        heart = connection.execute(
            text(
                'SELECT h.heart_rate_bpm, h.timestamp FROM "HeartReading" h '
                'JOIN "UploadBatch" b USING (batch_id) WHERE b.device_id = :device_id '
                "ORDER BY h.timestamp DESC, h.heart_reading_id DESC LIMIT 1"
            ),
            {"device_id": batch["device_id"]},
        ).mappings().first()
        resting_bpm = _resting_heart_rate(connection, batch["device_id"])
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
        resting_heart_rate_bpm=resting_bpm,
        steps=_latest_steps(batch["device_name"]),
    )


def _save_live_bpm(databases, data: LiveBPMUpload) -> None:
    """Persist one authenticated live reading for later trend queries."""
    if databases is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection is not configured",
        )

    recorded_at = data.recorded_at.astimezone(timezone.utc).replace(tzinfo=None)
    with databases.user_data.begin() as connection:
        saved = connection.execute(
            text(
                'INSERT INTO "LiveHeartReading" '
                '(device_id, timestamp, heart_rate_bpm) '
                'SELECT device_id, :timestamp, :heart_rate_bpm FROM "Device" '
                'WHERE device_name = :device_name '
                'ORDER BY device_id LIMIT 1 RETURNING live_heart_reading_id'
            ),
            {
                "device_name": data.device_id,
                "timestamp": recorded_at,
                "heart_rate_bpm": data.heart_rate_bpm,
            },
        ).scalar_one_or_none()
        if saved is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Device '{data.device_id}' is not registered",
            )


def _load_heart_rate_history(databases, device_id: str, hours: int):
    if databases is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection is not configured",
        )

    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=hours)
    with databases.user_data.connect() as connection:
        rows = connection.execute(
            text(
                'SELECT r.heart_rate_bpm, r.timestamp FROM "LiveHeartReading" r '
                'JOIN "Device" d ON d.device_id = r.device_id '
                'WHERE d.device_name = :device_name AND r.timestamp >= :since '
                'ORDER BY r.timestamp ASC, r.live_heart_reading_id ASC LIMIT 2000'
            ),
            {"device_name": device_id, "since": since},
        ).mappings().all()

    return HeartRateHistoryResponse(
        device_id=device_id,
        readings=[
            LiveBPMResponse(
                heart_rate_bpm=row["heart_rate_bpm"],
                recorded_at=row["timestamp"].replace(tzinfo=timezone.utc),
            )
            for row in rows
        ],
    )


def _require_hosted_read_access(request: Request, device_id: str | None = None) -> int | None:
    """For the hosted PWA, allow only the signed-in user's device readings."""
    if not request.app.state.pwa_hosted:
        return None

    owner_id = _session_user_id(request, request.app.state.settings)
    if device_id is not None:
        databases = request.app.state.databases
        if databases is None:
            raise HTTPException(status_code=503, detail="Database connection is not configured")
        with databases.user_data.connect() as connection:
            owners = connection.execute(
                text('SELECT user_id FROM "Device" WHERE device_name = :name LIMIT 2'),
                {"name": device_id},
            ).scalars().all()
        if owners != [owner_id]:
            raise HTTPException(status_code=404, detail="Wearable not found")
    return owner_id


@router.get("/latest", response_model=LatestReadingResponse)
def latest_reading(request: Request) -> LatestReadingResponse:
    owner_id = _require_hosted_read_access(request)
    if owner_id is None:
        return _load_latest_reading(request.app.state.databases)
    return _load_latest_reading(request.app.state.databases, owner_id)


@router.post(
    "/batches",
    response_model=UploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def upload_batch(
    request: Request,
    batch: MeasurementBatchV1,
    authorization: Annotated[str | None, Header()] = None,
) -> UploadResponse:
    _require_device_access(
        request.app.state.databases,
        batch.device_id,
        authorization,
    )
    was_saved = _save_batch(request.app.state.databases, batch)
    if batch.steps is not None:
        _remember_steps(batch.device_id, batch.steps, batch.recorded_at)
    return UploadResponse(
        status="accepted" if was_saved else "duplicate",
        batch_id=batch.batch_id,
    )

STALE_LIVE_BPM_RM_TIME = 30  # Seconds
# stores live bpm for each device
live_bpm = {}

@router.post(
    "/live_bpm",
    status_code=status.HTTP_202_ACCEPTED
)
def recv_live_bpm(request: Request, data: LiveBPMUpload, authorization: Annotated[str | None, Header()] = None):
    _require_device_access(
            request.app.state.databases,
            data.device_id,
            authorization,
    )
    _save_live_bpm(request.app.state.databases, data)
    live_bpm[data.device_id] = { 'heart_rate_bpm': data.heart_rate_bpm, 'recorded_at' : data.recorded_at }
    return Response(status_code=status.HTTP_202_ACCEPTED)


@router.get("/heart_rate/history", response_model=HeartRateHistoryResponse)
def get_heart_rate_history(
    request: Request,
    device_id: str,
    hours: Annotated[int, Query(ge=1, le=168)] = 24,
) -> HeartRateHistoryResponse:
    _require_hosted_read_access(request, device_id)
    return _load_heart_rate_history(request.app.state.databases, device_id, hours)

@router.get(
    "/live_bpm",
    response_model=LiveBPMResponse,
    responses={
        status.HTTP_204_NO_CONTENT: {
            "description": "Device has no recent heart-rate data"
        }
    },
)
def get_live_bpm(request: Request, device_id: str):
    _require_hosted_read_access(request, device_id)
    current_bpm = live_bpm.get(device_id)

    if not current_bpm:
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    bpm_timestamp = current_bpm["recorded_at"]

    if bpm_timestamp.tzinfo is None:
        bpm_timestamp = bpm_timestamp.replace(tzinfo=timezone.utc)

    seconds_since_reading = (
        datetime.now(timezone.utc) - bpm_timestamp
    ).total_seconds()

    if seconds_since_reading > STALE_LIVE_BPM_RM_TIME:
        live_bpm.pop(device_id, None)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return current_bpm

@router.post(
    "/steps",
    status_code=status.HTTP_202_ACCEPTED
)
def recv_steps(request: Request, data: LiveStepsUpload, authorization: Annotated[str | None, Header()] = None):
    _require_device_access(
        request.app.state.databases,
        data.device_id,
        authorization,
    )
    _remember_steps(data.device_id, data.steps, datetime.now(timezone.utc))
    return Response(status_code=status.HTTP_202_ACCEPTED)

@router.get(
    "/steps",
    responses={
        status.HTTP_204_NO_CONTENT: {
            "description": "Device has no step data"
        }
    },
)
def get_steps(request: Request, device_id: str):
    _require_hosted_read_access(request, device_id)
    steps = _latest_steps(device_id)
    if steps is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return steps
