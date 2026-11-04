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
        target_raw_high=100000
    )

    last_seen_seq = 0
    last_print_tick = time.ticks_ms()

    try:
        while True:
            data, seq = hr_sensor.get_latest()

            if seq != last_seen_seq:
                last_seen_seq = seq
                now = time.ticks_ms()

                # Print instantly on detected beat, or throttle background status
                is_beat = data.get("beat", False)
                interval_expired = time.ticks_diff(now, last_print_tick) >= PRINT_INTERVAL_MS

                if is_beat or interval_expired:
                    last_print_tick = now

                    skin_flag = "SKIN_ON" if data.get("skin") else "NO_SKIN"
                    beat_flag = " ♥ [BEAT]" if is_beat else ""
                    bpm_str = f"BPM: {data['bpm']:>5.1f}" if data.get("bpm") else "BPM: ---"
                    ibi_str = f"IBI: {data['raw_ibi_ms']}ms" if data.get("raw_ibi_ms") else ""

                    print(f"IR: {data.get('ir_raw', 0):>6} | "
                          f"Amp: {data.get('ir_amp', 0):>3} | "
                          f"Filt: {data.get('filtered', 0.0):>8.1f} | "
                          f"State: {skin_flag:<7} | "
                          f"Est {bpm_str} | Inst: {data.get('instant_bpm')} | {ibi_str}{beat_flag}"
                          f"")

            time.sleep_ms(10)

    except KeyboardInterrupt:
        print("\nStopping monitor...")
        hr_sensor._set_ir_amp(0)
main()