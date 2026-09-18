# Wearable Upload Contract Version 1

This document defines the proposed data format shared by the mock wearable and
the ESP32 firmware. Jacob should review the hardware-specific settings before
version 1 is treated as final.

The future ingestion endpoint will be `POST /api/readings/batches`. That route is
not implemented in SCRUM-34; this task defines and validates its request body.

## Timing model

Every batch has one UTC start time in `recorded_at`. Each sensor sample contains
`offset_ms`, the number of milliseconds after that start. This reduces repeated
timestamps while preserving the time of every measurement.

PPG and motion are separate streams because the MAX30102 and MPU6050 may run at
different sample rates. Offsets must be strictly increasing within each stream.
Batches may arrive late or out of order; `recorded_at` represents collection time,
not upload time.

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

## Retry and identity rules

The backend will treat `(device_id, batch_id)` as the duplicate-detection key.
If a device loses its connection before receiving a response, it sends the exact
same payload again with the same batch ID. The ingestion task will define the
response and conflict behavior.

`device_id` is not a password. The ingestion endpoint will authenticate the
device separately and confirm that the credential is allowed to submit data for
that device ID.

The payload intentionally does not contain `is_simulated`. The backend determines
whether data is simulated from the authenticated device/credential; it must not
trust a caller to classify its own data.

## Limits in the validation model

- Device IDs: 1–64 letters, digits, periods, underscores, or hyphens.
- Batch IDs: 1–96 letters, digits, periods, underscores, or hyphens.
- At most 5,000 samples per stream in one batch.
- Sample rates must be greater than 0 and no more than 1,000 Hz.
- Raw optical values must fit the MAX30102 18-bit ADC range, 0–262143.
- Acceleration is expressed in `m/s²`; the contract accepts −200 through 200.

The HTTP request-size limit and recommended upload duration will be decided after
testing network reliability and memory use on the selected ESP32-C3 board.

## Items Jacob and the backend team must confirm

- MAX30102 sampling rate and LED-current configuration used by the firmware.
- MPU6050 sampling rate and accelerometer range.
- Whether the first firmware uploads both streams in every batch.
- How the ESP32 maintains UTC time and behaves after losing power or Wi-Fi.
- A practical batch duration and maximum payload size on the real device.
- Whether signal-quality flags can be calculated reliably on the device; version
  1 omits them until their definition is agreed.

Changes after implementation begins should create a new contract version instead
of silently changing version 1.
