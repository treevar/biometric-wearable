import time
from supermax import SuperMax

SDA_PIN = 6
SCL_PIN = 7
INT_PIN = 8

PRINT_INTERVAL_MS = 500  # Telemetry update cadence when not hitting a beat

def main():
    print("Starting IR telemetry monitor...")
    
    hr_sensor = SuperMax(sda_pin=SDA_PIN, scl_pin=SCL_PIN, int_pin=INT_PIN)
    hr_sensor.setup(
        sample_rate=400,
        sample_avg=8,
        skin_thresh=30000,
        target_raw_low=80000,
        target_raw_high=100000,
        fifo_samples=17
    )

    last_seen_seq = 0
    last_print_tick = time.ticks_ms()

    try:
        while True:
            now = time.ticks_ms()
            data, seq = hr_sensor.get_latest()

            new_beat_arrived = (seq != last_seen_seq) and data.beat
            interval_expired = time.ticks_diff(now, last_print_tick) >= PRINT_INTERVAL_MS

            if new_beat_arrived or interval_expired:
                last_print_tick = now
                if new_beat_arrived:
                    last_seen_seq = seq

                skin_flag = "SKIN_ON" if data.skin else "NO_SKIN"
                beat_flag = " ♥ [BEAT]" if new_beat_arrived else ""
                bpm_str = f"BPM: {data.bpm:>5.1f}" if data.bpm is not None else "BPM:   ---"
                inst_str = f"{data.instant_bpm:>5.1f}" if data.instant_bpm is not None else "  ---"
                ibi_str = f"IBI: {data.raw_ibi_ms:>5.1f}ms" if data.raw_ibi_ms is not None else "IBI:   ---ms"

                print(f"IR: {data.ir_raw:>6} | "
                      f"Amp: {data.ir_amp:>3} | "
                      f"Filt: {data.ir_filtered:>8.1f} | "
                      f"State: {skin_flag:<7} | "
                      f"Est {bpm_str} | Inst: {inst_str} | {ibi_str}{beat_flag}")

            time.sleep_ms(10)

    except KeyboardInterrupt:
        print("\nStopping monitor...")
        hr_sensor._set_ir_amp(0)
        hr_sensor.sensor.shutdown()

main()