import time
from machine import I2C, Pin
from supermax import SuperMax
from mpu6050 import MPU6050  # Make sure your provided library is saved as mpu6050.py

SDA_PIN = 6
SCL_PIN = 7
INT_PIN = 8

def main():
    print("Initializing I2C, IMU, and SuperMax...")
    
    # 1. Initialize the shared I2C bus
    i2c_bus = I2C(0, scl=Pin(SCL_PIN), sda=Pin(SDA_PIN), freq=400_000)

    # 2. Initialize the IMU from your provided library
    imu = MPU6050(i2c_bus)

    # 3. Initialize SuperMax and link the IMU/I2C
    sensor = SuperMax(sda_pin=SDA_PIN, scl_pin=SCL_PIN, int_pin=INT_PIN, imu=imu, i2c=i2c_bus)
    
    # Tune motion_thresh_g (e.g. 0.15g to 0.25g) to control how sensitive the rejection is
    sensor.setup(
        sample_rate=400,
        sample_avg=8,
        min_bpm=40,
        max_bpm=200,
        skin_thresh=30000,
        target_raw_low=80000,
        target_raw_high=100000,
        fifo_samples=16,
        motion_thresh_g=0.11,      # IMU trigger threshold
        motion_holdoff_ms=400,     # Time to wait after movement stops before accepting beats
    )

    last_seen_seq = 0
    last_print = time.ticks_ms()

    print("\nSystem armed. Rest your finger on the sensor and tap the table...")

    try:
        while True:
            now = time.ticks_ms()
            data, seq = sensor.get_latest()

            is_new = seq != last_seen_seq
            has_beat = is_new and data.beat

            # Print instantly if a beat happens, otherwise update terminal at 4 Hz
            if has_beat or time.ticks_diff(now, last_print) >= 250:
                last_print = now
                if is_new:
                    last_seen_seq = seq

                skin_tag = "TOUCH" if data.skin else "OPEN "

                # Evaluate motion state flags from SuperMax
                if data.coasting:
                    motion_tag = "[COASTING - REJECTING BEATS]"
                elif data.motion:
                    motion_tag = "[MOTION - HOLD OFF]"
                else:
                    motion_tag = "[CLEAN]"

                beat_tag = "♥ [BEAT]" if has_beat else "        "

                bpm_str = f"{data.bpm:>5.1f}" if data.bpm is not None else "  ---"
                ibi_str = f"{data.raw_ibi_ms:>5.1f}ms" if data.raw_ibi_ms is not None else "  ---ms"

                print(
                    f"[{skin_tag}] "
                    f"BPM: {bpm_str} | IBI: {ibi_str} | "
                    f"DynG: {data.dyn_g:>5.3f}g {motion_tag:28} {beat_tag}"
                )

            time.sleep_ms(10)

    except KeyboardInterrupt:
        sensor._set_led_amp(0, 0)
        sensor.sensor.shutdown()
        print("\nShutdown complete.")


if __name__ == "__main__":
    main()