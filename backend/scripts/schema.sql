-- 1. User Table
CREATE TABLE "User" (
    user_id SERIAL PRIMARY KEY,
    google_user_id CHAR(21) UNIQUE,
    email VARCHAR(254) NOT NULL UNIQUE,
    username VARCHAR(50) NOT NULL UNIQUE,
    password_hash VARCHAR(255),
    password_salt VARCHAR(255)
);

-- 2. UserProfile Table
CREATE TABLE "UserProfile" (
    user_id INT PRIMARY KEY,
    first_name VARCHAR(50),
    last_name VARCHAR(50),
    height_cm DECIMAL(5,2),
    weight_kg DECIMAL(5,2),
    date_of_birth DATE,
    gender VARCHAR(25),
    FOREIGN KEY (user_id) REFERENCES "User"(user_id)
);

-- 3. Device Table
CREATE TABLE "Device" (
    device_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL,
    device_name VARCHAR(100),
    auth_token VARCHAR(255),
    FOREIGN KEY (user_id) REFERENCES "User"(user_id)
);

-- 4. Sensor Table
CREATE TABLE "Sensor" (
    sensor_id SERIAL PRIMARY KEY,
    device_id INT NOT NULL,
    sensor_type VARCHAR(50),
    model VARCHAR(50),
    FOREIGN KEY (device_id) REFERENCES "Device"(device_id)
);

-- 5. UploadBatch Table
CREATE TABLE "UploadBatch" (
    batch_id SERIAL PRIMARY KEY,
    device_id INT NOT NULL,
    external_batch_id VARCHAR(96) NOT NULL,
    upload_timestamp TIMESTAMP,
    battery_percent DECIMAL(5,2),
    FOREIGN KEY (device_id) REFERENCES "Device"(device_id),
    UNIQUE (device_id, external_batch_id)
);

-- 6. SensorSetting Table
CREATE TABLE "SensorSetting" (
    setting_id SERIAL PRIMARY KEY,
    sensor_id INT NOT NULL,
    sample_rate_hz DECIMAL(10,2),
    accel_unit VARCHAR(20),
    gyro_unit VARCHAR(20),
    FOREIGN KEY (sensor_id) REFERENCES "Sensor"(sensor_id)
);

-- 7. HeartReading Table
CREATE TABLE "HeartReading" (
    heart_reading_id SERIAL PRIMARY KEY,
    batch_id INT NOT NULL,
    timestamp TIMESTAMP,
    heart_rate_bpm INT,
    r_interval_ms INT,
    quality_score DECIMAL(5,2),
    FOREIGN KEY (batch_id) REFERENCES "UploadBatch"(batch_id)
);

-- Live readings are stored separately from retry-safe uploaded batches.
CREATE TABLE "LiveHeartReading" (
    live_heart_reading_id BIGSERIAL PRIMARY KEY,
    device_id INT NOT NULL,
    timestamp TIMESTAMP NOT NULL,
    heart_rate_bpm INT NOT NULL CHECK (heart_rate_bpm BETWEEN 20 AND 250),
    FOREIGN KEY (device_id) REFERENCES "Device"(device_id)
);

CREATE INDEX "ix_live_heart_reading_device_timestamp"
ON "LiveHeartReading" (device_id, timestamp DESC);

-- 8. MovementSummary Table
CREATE TABLE "MovementSummary" (
    movement_summary_id SERIAL PRIMARY KEY,
    batch_id INT NOT NULL,
    timestamp TIMESTAMP,
    movement_level DECIMAL(5,2),
    movement_count INT,
    quality_score DECIMAL(5,2),
    FOREIGN KEY (batch_id) REFERENCES "UploadBatch"(batch_id)
);

-- 9. SleepSession Table
CREATE TABLE "SleepSession" (
    sleep_session_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL,
    device_id INT NOT NULL,
    start_timestamp TIMESTAMP,
    end_timestamp TIMESTAMP,
    quality_score DECIMAL(5,2),
    FOREIGN KEY (user_id) REFERENCES "User"(user_id),
    FOREIGN KEY (device_id) REFERENCES "Device"(device_id)
);

-- 10. FatigueScore Table
CREATE TABLE "FatigueScore" (
    fatigue_score_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL,
    device_id INT NOT NULL,
    timestamp TIMESTAMP,
    fatigue_score DECIMAL(5,2),
    FOREIGN KEY (user_id) REFERENCES "User"(user_id),
    FOREIGN KEY (device_id) REFERENCES "Device"(device_id)
);

-- 11. Calendar

CREATE TABLE "Calendar" (
    calendar_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    refresh_token_encrypted TEXT,
    FOREIGN KEY (user_id) REFERENCES "User"(user_id)
);
