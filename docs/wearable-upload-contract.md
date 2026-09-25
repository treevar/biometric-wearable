# Wearable Upload Contract Version 1

This document defines the proposed data format shared by the mock wearable and
the ESP32 firmware. Jacob should review the hardware-specific settings before
version 1 is treated as final.

The future ingestion endpoint will be `POST /api/readings/batches`. That route is
not implemented in SCRUM-34; this task defines and validates its request body.

## Fields

| Field | Meaning |
| --- | --- |
| `schema_version` | Contract version. Version 1 uses `"1.0"`. |
| `device_id` | Stable wearable label, such as `wearable-001`. It identifies a device but does not authenticate it. |
| `batch_id` | Unique ID for one device upload. Retrying the same batch must reuse this ID. |
| `recorded_at` | UTC ISO 8601 timestamp corresponding to `offset_ms: 0`. Use a trailing `Z`. |
| `battery_percent` | Optional battery estimate from 0 through 100. |
| `firmware_version` | Optional firmware build/version used to collect the readings. |
| `ppg` | Optional raw MAX30102 red/infrared stream with unsigned 18-bit ADC counts. |
| `motion` | Optional MPU6050 acceleration stream in meters per second squared. |

At least one of `ppg` or `motion` is required. Unknown fields are rejected so a
spelling mistake or unannounced firmware change cannot be stored silently.

## Example

```json
{
  "schema_version": "1.0",
  "device_id": "wearable-001",
  "batch_id": "wearable-001-000042",
  "recorded_at": "2026-10-01T03:00:00Z",
  "battery_percent": 82.5,
  "firmware_version": "0.1.0",
  "ppg": {
    "sensor": "MAX30102",
    "sample_rate_hz": 50,
    "led_current_red_ma": 6.4,
    "led_current_infrared_ma": 6.4,
    "samples": [
      {"offset_ms": 0, "red": 102340, "infrared": 114820},
      {"offset_ms": 20, "red": 102415, "infrared": 114910}
    ]
  },
  "motion": {
    "sensor": "MPU6050",
    "sample_rate_hz": 25,
    "accelerometer_range_g": 2,
    "samples": [
      {"offset_ms": 0, "x_mps2": 0.04, "y_mps2": -0.08, "z_mps2": 9.79},
      {"offset_ms": 40, "x_mps2": 0.05, "y_mps2": -0.07, "z_mps2": 9.80}
    ]
  }
}
```
