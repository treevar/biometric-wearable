# Wearable Upload Contract Version 1

This is the shared format for mock uploads and ESP32 uploads. The ESP32 converts
raw MAX30102 readings into heart readings and raw MPU6050 readings into one-minute
movement summaries before uploading them. Raw sensor values are not part of normal
uploads.

The future ingestion endpoint will be `POST /api/readings/batches`.

## Fields

| Field | Meaning |
| --- | --- |
| `schema_version` | Contract version. Version 1 uses `"1.0"`. |
| `device_id` | Stable wearable label, such as `wearable-001`. |
| `batch_id` | Unique ID for one upload. A retry must reuse the same ID. |
| `recorded_at` | UTC timestamp corresponding to `offset_ms: 0`. |
| `battery_percent` | Optional battery estimate from 0 through 100. |
| `firmware_version` | Optional firmware version. |
| `heart_readings` | BPM and RR intervals calculated from the MAX30102. |
| `movement_summaries` | Fixed one-minute summaries calculated from the MPU6050. |

At least one of `heart_readings` or `movement_summaries` is required.

## Heart reading

| Field | Meaning |
| --- | --- |
| `offset_ms` | Milliseconds after `recorded_at`. |
| `heart_rate_bpm` | Calculated heartbeats per minute. |
| `rr_interval_ms` | Milliseconds between detected heartbeats. |
| `quality_score` | Optional signal confidence from 0 through 1. |

## Movement summary

Each movement summary covers a fixed 60-second window. Because the duration is
fixed, `duration_seconds` is not included. Movement offsets use one-minute
boundaries: `0`, `60000`, `120000`, and so on.

| Field | Meaning |
| --- | --- |
| `offset_ms` | Start of the one-minute window after `recorded_at`. |
| `movement_level` | Normalized movement amount from 0 through 1. |
| `movement_count` | Number of noticeable movements during the minute. |
| `quality_score` | Optional signal confidence from 0 through 1. |

## Example

```json
{
  "schema_version": "1.0",
  "device_id": "wearable-001",
  "batch_id": "wearable-001-000042",
  "recorded_at": "2026-10-01T03:00:00Z",
  "battery_percent": 82.5,
  "firmware_version": "0.1.0",
  "heart_readings": [
    {
      "offset_ms": 0,
      "heart_rate_bpm": 68,
      "rr_interval_ms": 882,
      "quality_score": 0.92
    },
    {
      "offset_ms": 882,
      "heart_rate_bpm": 69,
      "rr_interval_ms": 870,
      "quality_score": 0.94
    }
  ],
  "movement_summaries": [
    {
      "offset_ms": 0,
      "movement_level": 0.18,
      "movement_count": 3,
      "quality_score": 0.94
    },
    {
      "offset_ms": 60000,
      "movement_level": 0.10,
      "movement_count": 1,
      "quality_score": 0.96
    }
  ]
}
```

The device may use a separate debug mode for short raw-sensor samples. Debug data
is outside this normal upload contract.
