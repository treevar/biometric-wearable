"""REST API endpoint for retrieving dashboard data."""

from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.exc import SQLAlchemyError

from app.routes.calendar import _session_user_id
from app.schemas.dashboard import DashboardResponse
from app.services.database_service import get_dashboard_readings


router = APIRouter(
    prefix='/api/dashboard',
    tags=['Dashboard']
)


@dataclass(frozen=True)
class DashboardUser:
    """Authenticated dashboard user."""

    user_id: int
    timezone: str


def calculate_average(values):
    """Calculate an average, ignoring missing values."""
    valid_values = [value for value in values if value is not None]

    if not valid_values:
        return None

    return sum(valid_values) / len(valid_values)


def build_dashboard_response(user_timezone, today, start, end, data):
    """Build the dashboard response from database readings."""

    heart = data['heart']
    movement = data['movement']
    fatigue = data['fatigue']

    average_heart_rate = calculate_average([
        reading['heart_rate_bpm']
        for reading in heart
    ])

    average_movement = calculate_average([
        reading['movement_level']
        for reading in movement
    ])

    total_movement = sum(
        reading['movement_count'] or 0
        for reading in movement
    )

    latest_heart = (
        heart[-1]['heart_rate_bpm']
        if heart else None
    )

    latest_fatigue = (
        fatigue[-1]['fatigue_score']
        if fatigue else None
    )

    calendar_status = (
        'unavailable'
        if data['calendar_connected']
        else 'not_connected'
    )

    return DashboardResponse(
        date=today,
        timezone=user_timezone,
        date_range={
            'start': start,
            'end_exclusive': end
        },
        data_source='database',
        summary={
            'average_heart_rate_bpm': average_heart_rate,
            'latest_heart_rate_bpm': latest_heart,
            'average_movement_level': average_movement,
            'total_movement_count': total_movement,
            'latest_fatigue_score': latest_fatigue
        },
        recent_readings={
            'heart': [
                {
                    **reading,
                    'timestamp': reading['timestamp'].replace(
                        tzinfo=timezone.utc
                    )
                }
                for reading in heart
            ],
            'movement': [
                {
                    **reading,
                    'timestamp': reading['timestamp'].replace(
                        tzinfo=timezone.utc
                    )
                }
                for reading in movement
            ],
            'fatigue': [
                {
                    **reading,
                    'timestamp': reading['timestamp'].replace(
                        tzinfo=timezone.utc
                    )
                }
                for reading in fatigue
            ]
        },
        calendar={
            'status': calendar_status,
            'events': []
        },
        sleep={
            'status': 'unavailable',
            'events': []
        }
    )


def require_dashboard_user(request: Request) -> DashboardUser:
    """Authenticate the dashboard user using the Google session."""

    settings = request.app.state.settings

    # Reuse the existing Google session authentication.
    user_id = _session_user_id(request, settings)

    # Retrieve the user's timezone from the request.
    user_timezone = request.headers.get(
        'X-Timezone',
        'America/Chicago'
    )

    return DashboardUser(
        user_id=user_id,
        timezone=user_timezone
    )


@router.get('/today', response_model=DashboardResponse)
def get_dashboard_today(
    request: Request,
    current_user: DashboardUser = Depends(require_dashboard_user)
):
    """Retrieve today's dashboard data for the signed-in user."""

    user_id = current_user.user_id
    user_timezone = current_user.timezone

    try:
        tz = ZoneInfo(user_timezone)
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        raise HTTPException(
            status_code=400,
            detail='Invalid user timezone'
        )

    now = datetime.now(tz)
    today = now.date()

    start = datetime.combine(
        today,
        time.min,
        tzinfo=tz
    )

    end = datetime.combine(
        today + timedelta(days=1),
        time.min,
        tzinfo=tz
    )

    # Database timestamps are stored as naive UTC.
    start_utc = start.astimezone(timezone.utc).replace(tzinfo=None)
    end_utc = end.astimezone(timezone.utc).replace(tzinfo=None)

    databases = request.app.state.databases

    if databases is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail='Database connection is not configured'
        )

    try:
        data = get_dashboard_readings(
            engine=databases.user_data,
            user_id=user_id,
            start_utc=start_utc,
            end_utc=end_utc
        )
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail='Dashboard data is temporarily unavailable'
        )

    return build_dashboard_response(
        user_timezone=user_timezone,
        today=today,
        start=start,
        end=end,
        data=data
    )