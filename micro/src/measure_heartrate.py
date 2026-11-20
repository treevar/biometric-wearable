from machine import I2C, Pin, RTC
import time
from supermax import SuperMax
from typing import List, Dict

_SDA_PIN = 6
_SCL_PIN = 7
_INT_PIN = 8

def get_heartrate_measurements(duration_ms):
    sensor = SuperMax(sda_pin=_SDA_PIN, scl_pin=_SCL_PIN, int_pin=_INT_PIN)
    sensor.setup(
        sample_rate=400,
        sample_avg=8,
        min_bpm=40,
        max_bpm=200,
        skin_thresh=30000,
        target_raw_low=80000,
        target_raw_high=100000,
        fifo_samples=16,
    )
    data = list()
    measure_start = time.ticks_ms()
    end_time = time.ticks_add(measure_start, duration_ms)
    prev_seq = 0
    try: 
        while time.ticks_diff(end_time, time.ticks_ms()) > 0:
            latest_data, seq = sensor.get_latest()
            if seq != prev_seq:
                data.append(latest_data)
                seq = prev_seq
            time.sleep_ms(500)



    except KeyboardInterrupt:
        sensor.shutdown()
        print("\nShutdown complete.")

    sensor._set_led_amp(0, 0)
    sensor.sensor.shutdown()
    return data
