import time
from supermax import SuperMax

SDA_PIN = 6
SCL_PIN = 7
INT_PIN = 8

PRINT_INTERVAL_MS = 500


def main():
    print("Starting Dual-LED IR/Red telemetry monitor...")

    hr_sensor = SuperMax(sda_pin=SDA_PIN, scl_pin=SCL_PIN, int_pin=INT_PIN)
    hr_sensor.setup(
        sample_rate=400,
        sample_avg=8,
        skin_thresh=30000,
        target_raw_low=80000,
        target_raw_high=100000,
        fifo_samples=16,
    )

    last_seen_seq = 0
    last_print_tick = time.ticks_ms()

    try:
        while True:
            now = time.ticks_ms()
            data, seq = hr_sensor.get_latest()

            is_new_seq = seq != last_seen_seq
            new_beat_arrived = is_new_seq and data.beat
            new_breath_arrived = is_new_seq and data.breath
            interval_expired = (
                time.ticks_diff(now, last_print_tick) >= PRINT_INTERVAL_MS
            )

            if new_beat_arrived or new_breath_arrived or interval_expired:
                last_print_tick = now
                if new_beat_arrived or new_breath_arrived:
                    last_seen_seq = seq

                skin_flag = "SKIN_ON" if data.skin else "NO_SKIN"

                beat_flag = " ♥ [BEAT]" if new_beat_arrived else ""
                bpm_str = (
                    f"BPM: {data.bpm:>5.1f}"
                    if data.bpm is not None
                    else "BPM:   ---"
                )
                inst_bpm_str = (
                    f"{data.instant_bpm:>5.1f}"
                    if data.instant_bpm is not None
                    else "  ---"
                )
                ibi_str = (
                    f"IBI: {data.raw_ibi_ms:>5.1f}ms"
                    if data.raw_ibi_ms is not None
                    else "IBI:   ---ms"
                )

                breath_flag = " ~ [BREATH]" if new_breath_arrived else ""
                rr_str = (
                    f"RR: {data.rr:>4.1f}"
                    if data.rr is not None
                    else "RR:  ---"
                )
                inst_rr_str = (
                    f"{data.instant_rr:>4.1f}"
                    if data.instant_rr is not None
                    else " ---"
                )
                breath_interval_str = (
                    f"RespIBI: {data.raw_ibi_breath_ms:>6.1f}ms"
                    if data.raw_ibi_breath_ms is not None
                    else "RespIBI:    ---ms"
                )

                #print(
                #    f"IR: {data.ir_raw:>6} | Red: {data.red_raw:>6} | "
                #    f"Amp: {data.ir_amp:>3} | State: {skin_flag:<7} | "
                #    f"Est {bpm_str} | Inst: {inst_bpm_str} | {ibi_str} | "
                #    f"Est {rr_str} | Inst: {inst_rr_str} | {breath_interval_str}"
                #    f"{beat_flag}{breath_flag}"
                #)
                print(f"Red: {data.red_raw:>6} | "
                    f"RR_Filt: {data.rr_filtered:>8.4f} | "
                    f"RR_Thr: {hr_sensor.rr_peak_detector.adaptive_threshold:>8.4f} | "
                    f"Breaths_Seen: {len(hr_sensor.rr_peak_detector.recent_ibis_ms)}")

            time.sleep_ms(10)

    except KeyboardInterrupt:
        print("\nStopping monitor...")
        hr_sensor._set_led_amp(0, 0)
        hr_sensor._set_led_amp(1, 0)
        hr_sensor.sensor.shutdown()


main()