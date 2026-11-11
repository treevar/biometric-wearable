import time
from supermax import SuperMax

SDA_PIN = 6
SCL_PIN = 7
INT_PIN = 8

PRINT_INTERVAL_MS = 250


def main():
    print("Initializing Cardiac PPG Monitor...")

    sensor = SuperMax(sda_pin=SDA_PIN, scl_pin=SCL_PIN, int_pin=INT_PIN)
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

    last_seen_seq = 0
    last_print = time.ticks_ms()

    try:
        while True:
            now = time.ticks_ms()
            data, seq = sensor.get_latest()

            is_new = seq != last_seen_seq
            has_beat = is_new and data.beat
            timeout_print = time.ticks_diff(now, last_print) >= PRINT_INTERVAL_MS

            if has_beat or timeout_print:
                last_print = now
                if has_beat:
                    last_seen_seq = seq

                skin_tag = "TOUCH" if data.skin else "OPEN "
                beat_tag = "♥ [BEAT]" if has_beat else "        "

                bpm_str = (
                    f"{data.bpm:>5.1f}" if data.bpm is not None else "  ---"
                )
                inst_bpm_str = (
                    f"{data.instant_bpm:>5.1f}"
                    if data.instant_bpm is not None
                    else "  ---"
                )
                ibi_str = (
                    f"{data.raw_ibi_ms:>5.1f}ms"
                    if data.raw_ibi_ms is not None
                    else "  ---ms"
                )

                print(
                    f"[{skin_tag}] "
                    f"IR:{data.ir_raw:>6} (Amp:{data.ir_amp:>3}) | "
                    f"Filt:{data.ir_filtered:>7.1f} | "
                    f"BPM:{bpm_str} | Inst:{inst_bpm_str} | IBI:{ibi_str} {beat_tag}"
                )

            time.sleep_ms(10)

    except KeyboardInterrupt:
        sensor._set_led_amp(0, 0)
        sensor.sensor.shutdown()
        print("\nShutdown complete.")


if __name__ == "__main__":
    main()