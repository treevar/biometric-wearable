"""Generate a mock wearable batch and send it to the hosted API."""

import argparse
import json
import os
import random
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def load_mock_device_token() -> str | None:
    """Read the local test-device token without putting it in source control."""
    token = os.getenv("WRISTLY_MOCK_DEVICE_TOKEN")
    if token:
        return token

    dotenv = Path(__file__).resolve().parents[1] / ".env"
    if not dotenv.exists():
        return None
    for line in dotenv.read_text(encoding="utf-8").splitlines():
        name, separator, value = line.partition("=")
        if separator and name.strip() == "WRISTLY_MOCK_DEVICE_TOKEN":
            return value.strip()
    return None


def create_mock_batch(device_id: str, minutes: int, seed: int | None = None) -> dict:
    """Create realistic-looking data that follows the version 1 upload contract."""
    randomizer = random.Random(seed)
    recorded_at = datetime.now(timezone.utc).replace(microsecond=0)
    total_ms = minutes * 60_000

    heart_readings = []
    offset_ms = 0
    while offset_ms < total_ms:
        heart_rate_bpm = round(randomizer.uniform(58, 76), 1)
        rr_interval_ms = round(60_000 / heart_rate_bpm)
        heart_readings.append(
            {
                "offset_ms": offset_ms,
                "heart_rate_bpm": heart_rate_bpm,
                "rr_interval_ms": rr_interval_ms,
                "quality_score": round(randomizer.uniform(0.85, 0.99), 2),
            }
        )
        offset_ms += rr_interval_ms

    movement_summaries = []
    for minute in range(minutes):
        movement_count = randomizer.choices(
            population=[0, 1, 2, 3, 4],
            weights=[45, 30, 15, 7, 3],
            k=1,
        )[0]
        movement_summaries.append(
            {
                "offset_ms": minute * 60_000,
                "movement_level": round(
                    min(1.0, movement_count * randomizer.uniform(0.04, 0.12)), 2
                ),
                "movement_count": movement_count,
                "quality_score": round(randomizer.uniform(0.90, 0.99), 2),
            }
        )

    batch_time = recorded_at.strftime("%Y%m%dT%H%M%SZ")
    return {
        "schema_version": "1.0",
        "device_id": device_id,
        "batch_id": f"{device_id}-{batch_time}",
        "recorded_at": recorded_at.isoformat().replace("+00:00", "Z"),
        "battery_percent": round(randomizer.uniform(60, 100), 1),
        "firmware_version": "mock-1.0",
        "heart_readings": heart_readings,
        "movement_summaries": movement_summaries,
    }


def upload_batch(url: str, batch: dict, token: str) -> dict:
    request = Request(
        url=url,
        data=json.dumps(batch).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    with urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Send mock wearable data to Wristly")
    parser.add_argument(
        "--url",
        default=(
            "https://biowear-api-ehdvaddmdgd3bxa8.canadacentral-01."
            "azurewebsites.net/api/readings/batches"
        ),
        help="Wearable batch endpoint",
    )
    parser.add_argument("--device-id", default="wearable-mock-001")
    parser.add_argument("--minutes", type=int, default=5, choices=range(1, 61))
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument(
        "--print-only",
        action="store_true",
        help="Print the batch without sending it",
    )
    args = parser.parse_args()

    batch = create_mock_batch(args.device_id, args.minutes, args.seed)
    if args.print_only:
        print(json.dumps(batch, indent=2))
        return

    token = load_mock_device_token()
    if not token:
        raise SystemExit("WRISTLY_MOCK_DEVICE_TOKEN is missing from backend/.env")

    try:
        response = upload_batch(
            args.url,
            batch,
            token,
        )
    except HTTPError as error:
        details = error.read().decode("utf-8")
        raise SystemExit(f"Upload rejected ({error.code}): {details}") from error
    except URLError as error:
        raise SystemExit("Could not reach the hosted backend.") from error

    print(json.dumps(response, indent=2))


if __name__ == "__main__":
    main()
