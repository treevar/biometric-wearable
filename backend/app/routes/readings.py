"""Routes that receive wearable measurements."""

from fastapi import APIRouter, status
from pydantic import BaseModel

from app.schemas.measurement_batch import MeasurementBatchV1


router = APIRouter(
    prefix="/api/readings",
    tags=["readings"],
)


class UploadResponse(BaseModel):
    status: str
    batch_id: str


@router.post(
    "/batches",
    response_model=UploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def upload_batch(batch: MeasurementBatchV1) -> UploadResponse:
    return UploadResponse(
        status="accepted",
        batch_id=batch.batch_id,
    )