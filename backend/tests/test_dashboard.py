"""Tests for dashboard authentication, endpoints, calculations and models."""

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

from app.config import Settings
from app.main import create_app
from app.routes import dashboard
from app.schemas.dashboard import (
    CalendarResponse,
    DashboardResponse,
    FatigueReadingResponse,
    HealthSummary,
    HeartReadingResponse,
    MovementReadingResponse,
    RecentReadings,
    SleepResponse,
)
from scripts.mock_wearable import create_mock_batch


# Shared fixtures

@pytest.fixture
def encryption_key():
    return Fernet.generate_key()


@pytest.fixture
def dashboard_app(encryption_key):
    app = create_app(Settings(
        _env_file=None,
        environment='test',
        database_host=None,
        database_user=None,
        database_password=None,
        calendar_token_encryption_key=encryption_key.decode(),
    ))

    app.state.databases = SimpleNamespace(user_data=object())

    return app


@pytest.fixture
def client(dashboard_app):
    client = TestClient(dashboard_app)
    yield client
    client.close()


@pytest.fixture
def authenticated_client(client, encryption_key):
    session = Fernet(encryption_key).encrypt(b'7').decode()
    client.cookies.set('wristly_session', session)

    return client


@pytest.fixture
def empty_readings():
    return {
        'heart': [],
        'movement': [],
        'fatigue': [],
        'calendar_connected': False
    }


@pytest.fixture
def mock_dashboard_readings():
    """Generate mock readings in the dashboard database format."""

    batch = create_mock_batch(
        device_id='wearable-mock-001',
        minutes=5,
        seed=42
    )

    recorded_at = datetime.fromisoformat(
        batch['recorded_at'].replace('Z', '+00:00')
    )

    def timestamp(reading):
        return (
            recorded_at + timedelta(
                milliseconds=reading['offset_ms']
            )
        ).replace(tzinfo=None)

    heart = [
        {
            'heart_reading_id': i,
            'timestamp': timestamp(r),
            'heart_rate_bpm': round(r['heart_rate_bpm']),
            'r_interval_ms': r['rr_interval_ms'],
            'quality_score': r['quality_score']
        }
        for i, r in enumerate(batch['heart_readings'], 1)
    ]

    movement = [
        {
            'movement_summary_id': i,
            'timestamp': timestamp(r),
            'movement_level': r['movement_level'],
            'movement_count': r['movement_count'],
            'quality_score': r['quality_score']
        }
        for i, r in enumerate(batch['movement_summaries'], 1)
    ]

    return {
        'heart': heart,
        'movement': movement,
        'fatigue': [],
        'calendar_connected': False
    }


@pytest.fixture
def mock_database(monkeypatch, dashboard_app):
    """Replace database queries and capture their parameters."""

    def configure(readings):
        captured = {}
        engine_expected = dashboard_app.state.databases.user_data

        def query(engine, user_id, start_utc, end_utc):
            assert engine is engine_expected
            assert start_utc < end_utc

            captured.update(
                user_id=user_id,
                start_utc=start_utc,
                end_utc=end_utc
            )

            return readings

        monkeypatch.setattr(
            dashboard,
            'get_dashboard_readings',
            query
        )

        return captured

    return configure


# Authentication and endpoint tests

URL = '/api/dashboard/today'


def test_dashboard_requires_authentication(client):
    """Dashboard should reject unauthenticated requests."""

    response = client.get(URL)

    assert response.status_code == 401
    assert response.json()['detail'] == 'Sign in with Google first'


def test_dashboard_rejects_invalid_session(client):
    """Dashboard should reject invalid session cookies."""

    client.cookies.set(
        'wristly_session',
        'invalid-session-token'
    )

    response = client.get(URL)

    assert response.status_code == 401
    assert response.json()['detail'] == 'Sign in with Google again'


def test_dashboard_uses_google_session(
    authenticated_client, mock_database, mock_dashboard_readings
):
    """Dashboard accepts the existing Google login session."""

    captured = mock_database(mock_dashboard_readings)

    response = authenticated_client.get(
        URL,
        headers={'X-Timezone': 'America/New_York'}
    )

    assert response.status_code == 200

    data = response.json()

    assert captured['user_id'] == 7
    assert data['timezone'] == 'America/New_York'
    assert data['data_source'] == 'database'
    assert data['summary']['average_heart_rate_bpm'] is not None
    assert len(data['recent_readings']['heart']) > 0


def test_dashboard_authenticated_with_mock_data(
    authenticated_client, mock_database, mock_dashboard_readings
):
    """Authenticated user receives dashboard data."""

    mock_database(mock_dashboard_readings)

    response = authenticated_client.get(URL)

    assert response.status_code == 200

    data = response.json()

    assert data['data_source'] == 'database'
    assert data['timezone'] == 'America/Chicago'
    assert data['summary']['average_heart_rate_bpm'] is not None
    assert len(data['recent_readings']['heart']) > 0
    assert len(data['recent_readings']['movement']) == 5
    assert data['calendar']['status'] == 'not_connected'
    assert data['sleep']['status'] == 'unavailable'


def test_dashboard_with_no_readings(
    authenticated_client, mock_database, empty_readings
):
    """Dashboard should work when a user has no readings."""

    mock_database(empty_readings)

    response = authenticated_client.get(URL)

    assert response.status_code == 200

    data = response.json()

    assert data['summary'] == HealthSummary().model_dump()
    assert data['recent_readings'] == RecentReadings().model_dump()
    assert data['calendar']['status'] == 'not_connected'
    assert data['sleep']['status'] == 'unavailable'


def test_dashboard_timezone_boundaries(
    authenticated_client, mock_database, empty_readings
):
    """Verify database queries use the user's local day."""

    captured = mock_database(empty_readings)

    response = authenticated_client.get(URL)

    assert response.status_code == 200

    data = response.json()

    chicago_today = datetime.now(
        ZoneInfo('America/Chicago')
    ).date()

    assert data['date'] == chicago_today.isoformat()

    for field, key in [
        ('start', 'start_utc'),
        ('end_exclusive', 'end_utc')
    ]:
        boundary = datetime.fromisoformat(
            data['date_range'][field]
        )

        assert boundary.hour == boundary.minute == boundary.second == 0

        assert captured[key] == (
            boundary.astimezone(timezone.utc).replace(tzinfo=None)
        )


def test_dashboard_invalid_timezone(authenticated_client):
    """Dashboard rejects invalid user timezones."""

    response = authenticated_client.get(
        URL,
        headers={'X-Timezone': 'Invalid/Timezone'}
    )

    assert response.status_code == 400
    assert response.json()['detail'] == 'Invalid user timezone'


def test_dashboard_database_failure(
    authenticated_client, monkeypatch
):
    """Dashboard returns 503 when a database query fails."""

    def fail(**kwargs):
        raise OperationalError(
            'SELECT * FROM private_table',
            {},
            Exception('Simulated failure')
        )

    monkeypatch.setattr(
        dashboard,
        'get_dashboard_readings',
        fail
    )

    response = authenticated_client.get(URL)

    assert response.status_code == 503
    assert response.json() == {
        'detail': 'Dashboard data is temporarily unavailable'
    }

    assert 'private_table' not in response.text


def test_dashboard_user_isolation(
    client, encryption_key, mock_database, empty_readings
):
    """Dashboard only queries data for the authenticated user."""

    captured = mock_database(empty_readings)

    session = Fernet(encryption_key).encrypt(b'42').decode()
    client.cookies.set('wristly_session', session)

    # Attempt to request another user's data.
    response = client.get(
        URL,
        params={'user_id': 1}
    )

    assert response.status_code == 200

    # Verify the session user ID is used instead.
    assert captured['user_id'] == 42


# Dashboard calculation tests

def test_dashboard_with_mock_data(mock_dashboard_readings):
    """Verify dashboard calculations using mock readings."""

    data = mock_dashboard_readings

    tz = ZoneInfo('America/Chicago')
    today = datetime.now(tz).date()

    start = datetime.combine(
        today,
        datetime.min.time(),
        tzinfo=tz
    )

    end = datetime.combine(
        today + timedelta(days=1),
        datetime.min.time(),
        tzinfo=tz
    )

    response = dashboard.build_dashboard_response(
        'America/Chicago',
        today,
        start,
        end,
        data
    )

    assert len(response.recent_readings.heart) > 0
    assert len(response.recent_readings.movement) == 5

    expected_average = sum(
        r['heart_rate_bpm'] for r in data['heart']
    ) / len(data['heart'])

    assert response.summary.average_heart_rate_bpm == expected_average

    assert response.summary.latest_heart_rate_bpm == (
        data['heart'][-1]['heart_rate_bpm']
    )

    assert response.summary.total_movement_count == sum(
        r['movement_count'] for r in data['movement']
    )

    assert response.calendar.status == 'not_connected'
    assert response.sleep.status == 'unavailable'


# Response model test data

TIMESTAMP = datetime(
    2026, 11, 6, 14, 30,
    tzinfo=timezone.utc
)

HEART = {
    'heart_reading_id': 1,
    'timestamp': TIMESTAMP,
    'heart_rate_bpm': 78,
    'r_interval_ms': 769,
    'quality_score': 0.95
}

MOVEMENT = {
    'movement_summary_id': 1,
    'timestamp': TIMESTAMP,
    'movement_level': 2.5,
    'movement_count': 120,
    'quality_score': 0.98
}

FATIGUE = {
    'fatigue_score_id': 1,
    'timestamp': TIMESTAMP,
    'fatigue_score': 0.35
}

SUMMARY = {
    'average_heart_rate_bpm': 78.0,
    'latest_heart_rate_bpm': 78,
    'average_movement_level': 2.5,
    'total_movement_count': 120,
    'latest_fatigue_score': 0.35
}


# Reading model tests

@pytest.mark.parametrize('model, values', [
    (HeartReadingResponse, HEART),
    (MovementReadingResponse, MOVEMENT),
    (FatigueReadingResponse, FATIGUE)
])
def test_valid_reading(model, values):
    """Verify valid reading models."""

    assert model(**values).model_dump() == values


@pytest.mark.parametrize('model, id_field, optional', [
    (
        HeartReadingResponse,
        'heart_reading_id',
        ['heart_rate_bpm', 'r_interval_ms', 'quality_score']
    ),
    (
        MovementReadingResponse,
        'movement_summary_id',
        ['movement_level', 'movement_count', 'quality_score']
    ),
    (
        FatigueReadingResponse,
        'fatigue_score_id',
        ['fatigue_score']
    )
])
def test_missing_optional_fields(model, id_field, optional):
    """Verify optional reading fields default to None."""

    reading = model(**{
        id_field: 1,
        'timestamp': TIMESTAMP
    })

    assert all(
        getattr(reading, field) is None
        for field in optional
    )


@pytest.mark.parametrize('model', [
    HeartReadingResponse,
    MovementReadingResponse,
    FatigueReadingResponse
])
def test_missing_required_fields(model):
    """Verify required reading fields are enforced."""

    with pytest.raises(ValidationError):
        model()


# Health summary tests

def test_valid_health_summary():
    values = {
        **SUMMARY,
        'average_heart_rate_bpm': 75.5
    }

    assert HealthSummary(**values).model_dump() == values


def test_empty_health_summary():
    expected = dict.fromkeys(SUMMARY, None)
    expected['total_movement_count'] = 0

    assert HealthSummary().model_dump() == expected


# Recent readings tests

def test_valid_recent_readings():
    readings = RecentReadings(
        heart=[HEART],
        movement=[MOVEMENT],
        fatigue=[FATIGUE]
    )

    assert readings.model_dump() == {
        'heart': [HEART],
        'movement': [MOVEMENT],
        'fatigue': [FATIGUE]
    }


def test_empty_recent_readings():
    assert RecentReadings().model_dump() == {
        'heart': [],
        'movement': [],
        'fatigue': []
    }


def test_partially_missing_recent_readings():
    assert RecentReadings(heart=[HEART]).model_dump() == {
        'heart': [HEART],
        'movement': [],
        'fatigue': []
    }


# Calendar and sleep model tests

def test_calendar_connected_with_events():
    event = {
        'title': 'Doctor Appointment',
        'start': '2026-11-06T10:00:00'
    }

    calendar = CalendarResponse(
        status='connected',
        events=[event]
    )

    assert calendar.model_dump() == {
        'status': 'connected',
        'events': [event]
    }


@pytest.mark.parametrize('model, status', [
    (CalendarResponse, 'connected'),
    (CalendarResponse, 'not_connected'),
    (SleepResponse, 'unavailable')
])
def test_empty_events(model, status):
    """Verify calendar and sleep responses with no events."""

    assert model(status=status).model_dump() == {
        'status': status,
        'events': []
    }


@pytest.mark.parametrize('model, status', [
    (CalendarResponse, 'invalid'),
    (SleepResponse, 'available')
])
def test_invalid_event_status(model, status):
    """Verify invalid calendar and sleep statuses are rejected."""

    with pytest.raises(ValidationError):
        model(status=status)


# Complete dashboard response tests

@pytest.fixture
def mock_dashboard():
    return {
        'date': date(2026, 11, 6),
        'timezone': 'America/Chicago',
        'date_range': {
            'start': datetime.fromisoformat(
                '2026-11-06T00:00:00-06:00'
            ),
            'end_exclusive': datetime.fromisoformat(
                '2026-11-07T00:00:00-06:00'
            )
        },
        'data_source': 'mock',
        'summary': SUMMARY.copy(),
        'recent_readings': {
            'heart': [HEART],
            'movement': [MOVEMENT],
            'fatigue': [FATIGUE]
        },
        'calendar': {
            'status': 'not_connected',
            'events': []
        },
        'sleep': {
            'status': 'unavailable',
            'events': []
        }
    }


def test_valid_dashboard_response(mock_dashboard):
    response = DashboardResponse(**mock_dashboard)

    assert response.model_dump() == mock_dashboard


def test_empty_dashboard_response(mock_dashboard):
    mock_dashboard.update(
        summary={},
        recent_readings={},
        calendar={
            'status': 'connected',
            'events': []
        }
    )

    response = DashboardResponse(**mock_dashboard)

    assert response.summary.total_movement_count == 0

    assert response.recent_readings.model_dump() == {
        'heart': [],
        'movement': [],
        'fatigue': []
    }

    assert response.calendar.events == []


@pytest.mark.parametrize('source', ['mock', 'database'])
def test_valid_data_sources(mock_dashboard, source):
    mock_dashboard['data_source'] = source

    assert DashboardResponse(**mock_dashboard).data_source == source


def test_invalid_data_source(mock_dashboard):
    mock_dashboard['data_source'] = 'fake'

    with pytest.raises(ValidationError):
        DashboardResponse(**mock_dashboard)


def test_dashboard_json_serialization(mock_dashboard):
    response = DashboardResponse(**mock_dashboard)
    data = response.model_dump(mode='json')

    assert isinstance(data['date'], str)
    assert isinstance(data['recent_readings']['heart'], list)
    assert isinstance(data['summary'], dict)
    assert data['data_source'] == 'mock'

    assert mock_dashboard.keys() <= data.keys()