# Biometric Schedule Analyzer

A capstone wearable that collects overnight measurements and presents a sleep
score and calendar context in a PWA. The current plan is a cloud-hosted Python
backend. Calendar-informed fatigue scoring is exploratory future work.

## Current implementation

The backend foundation implements `GET /health`, Azure PostgreSQL connection
management, runtime configuration, API documentation, and tests. Device ingestion,
database tables and persistence, authentication,
Google Calendar integration, sleep scoring, and the PWA are not implemented yet.

The health endpoint reports process liveness only, not dependency readiness.

## Run the backend

Use Python 3.11 or newer. From the repository root in PowerShell:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m app.run
```

On macOS/Linux, use `.venv/bin/python` for the environment's Python executable
and `cp .env.example .env` to copy the configuration.

Open http://127.0.0.1:8000/health for `{"status":"ok"}` and
http://127.0.0.1:8000/docs for interactive API documentation.

Run commands from `backend` so its `.env` is found. Environment variables override
the `.env` file. The `.env` file is excluded from Git; never commit credentials.

| Setting | Default | Meaning |
| --- | --- | --- |
| `WRISTLY_ENVIRONMENT` | `development` | `development`, `test`, or `production` |
| `WRISTLY_HOST` | `127.0.0.1` | Interface to bind; use `0.0.0.0` in a container |
| `WRISTLY_PORT` | `8000` | Listening port, from 1 to 65535 |
| `WRISTLY_DATABASE_HOST` | unset | Azure PostgreSQL server hostname |
| `WRISTLY_DATABASE_PORT` | `5432` | PostgreSQL server port |
| `WRISTLY_DATABASE_USER` | unset | PostgreSQL login name |
| `WRISTLY_DATABASE_PASSWORD` | unset | PostgreSQL password; keep it only in `.env` or Azure settings |
| `WRISTLY_USER_DATA_DATABASE` | `postgres` | Wearable and health-data database |
| `WRISTLY_USER_ACCOUNT_DATABASE` | `users` | User-account database |

`GET /health/ready` runs a small query against both databases. It returns HTTP 200
only when both are reachable. Azure connections require encryption.

## Verify

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
```

## Send a mock wearable upload

Open a terminal in `backend` and run:

```powershell
.\.venv\Scripts\python.exe scripts\mock_wearable.py
```

The script generates five minutes of mock BPM, RR intervals, one-minute movement
summaries, and battery information. It sends the batch to
the hosted Azure `POST /api/readings/batches` endpoint and prints the API
response. The local backend does not need to be running. To inspect a batch
without sending it, add `--print-only`.

## Layout

- `backend/app/routes`: HTTP endpoints
- `backend/app/config.py`: environment settings
- `backend/app/db`: future database/session code
- `backend/app/services`: future calendar and analysis logic
- `backend/tests`: automated checks
- `docs/wearable-upload-contract.md`: proposed format shared by the simulator and ESP32

## Next milestones

1. Agree on the device measurement contract and PostgreSQL/TimescaleDB schema.
2. Add database sessions, migrations, and simulated measurements.
3. Add authentication and user/device ownership before exposing biometric data.
4. Integrate Google Calendar with read-only access and secure token handling.
5. Connect real wearable measurements and define and evaluate a sleep score.
6. Deliver dashboard endpoints for the PWA.

Sleep-score inputs and validation remain undecided. This foundation implements
no fatigue predictions or sleep-stage claims.
