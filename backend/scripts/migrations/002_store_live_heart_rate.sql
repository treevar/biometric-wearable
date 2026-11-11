CREATE TABLE IF NOT EXISTS "LiveHeartReading" (
    live_heart_reading_id BIGSERIAL PRIMARY KEY,
    device_id INT NOT NULL,
    timestamp TIMESTAMP NOT NULL,
    heart_rate_bpm INT NOT NULL CHECK (heart_rate_bpm BETWEEN 20 AND 250),
    FOREIGN KEY (device_id) REFERENCES "Device"(device_id)
);

CREATE INDEX IF NOT EXISTS "ix_live_heart_reading_device_timestamp"
ON "LiveHeartReading" (device_id, timestamp DESC);
