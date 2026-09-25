"""Dependency readiness checks for deployment and local troubleshooting."""

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

router = APIRouter(tags=["health"])


class DatabaseReadinessResponse(BaseModel):
    status: str
    user_data_database: str
    user_account_database: str


@router.get("/health/ready", response_model=DatabaseReadinessResponse)
def readiness(request: Request) -> DatabaseReadinessResponse:
    """Confirm that both databases accept connections and queries."""
    databases = request.app.state.databases
    if databases is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection is not configured",
        )

    try:
        databases.check_all()
    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="One or more databases are unavailable",
        ) from error

    return DatabaseReadinessResponse(
        status="ready",
        user_data_database="connected",
        user_account_database="connected",
    )
