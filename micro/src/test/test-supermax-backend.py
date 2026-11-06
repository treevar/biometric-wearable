import gc
import time
from machine import Pin
import net
import network
from netsender import NetSender

SDA_PIN = 6
SCL_PIN = 7
INT_PIN = 8

SEND_INTERVAL_MS = 10000  # Send live BPM cadence
PRINT_INTERVAL_MS = 500   # Telemetry cadence


def main():
    if net.connectToSavedWifi() != network.STAT_GOT_IP:
        print("Failed connecting to Wi-Fi")
        return

    wlan = network.WLAN(network.STA_IF)
    try:
        wlan.config(pm=1)
    except Exception:
        pass

    if not net.syncTime():
        print("Warning: NTP sync failed")
    else:
        print("NTP time synchronized")

    print("Verifying backend readiness...")
    gc.collect()
    net_sender = NetSender(None)

    if not net_sender.check_health():
        print("Backend unreachable. Halting.")
        return
    print("Backend ready. Persistent TLS socket open.")

    print("Initializing MAX30102 sensor pipeline...")
    from supermax import SuperMax

    # Interrupt remains attached and active at all times
    hr_sensor = SuperMax(sda_pin=SDA_PIN, scl_pin=SCL_PIN, int_pin=INT_PIN)
    hr_sensor.setup(
        sample_rate=400,
        sample_avg=8,
        skin_thresh=30000,
        target_raw_low=80000,
        target_raw_high=100000,
        fifo_samples=17,
    )

    last_seen_seq = 0
    last_send_ticks = time.ticks_ms()
    last_print_ticks = time.ticks_ms()

    gc.collect()
    print("Starting IR telemetry monitor...")

    try:
        while True:
            now = time.ticks_ms()
            data, seq = hr_sensor.get_latest()

            # Process print output only on beat or cadence
            is_beat = (seq != last_seen_seq) and data.beat
            if is_beat:
                last_seen_seq = seq

            if is_beat or (time.ticks_diff(now, last_print_ticks) >= PRINT_INTERVAL_MS):
                last_print_ticks = now
                skin_str = "ON" if data.skin else "OFF"
                bpm_str = f"{data.bpm:>5.1f}" if data.bpm is not None else "  ---"
                ibi_str = f"{data.raw_ibi_ms:>5.1f}ms" if data.raw_ibi_ms is not None else "  ---ms"
                beat_marker = "  [BEAT]" if is_beat else ""

                print(
                    f"IR: {data.ir_raw:>6d} | Amp: {data.ir_amp:>3d} | Skin: {skin_str:<3} | "
                    f"BPM: {bpm_str} | IBI: {ibi_str}{beat_marker} | Free: {gc.mem_free()}"
                )
                gc.collect()

            # Transmit cadence
            if time.ticks_diff(now, last_send_ticks) >= SEND_INTERVAL_MS:
                last_send_ticks = now

                if data.bpm and data.skin:
                    bpm_val = round(data.bpm, 1)
                    print(f"--> Transmitting live BPM ({bpm_val}) to Azure...")

                    try:
                        if net_sender.send_live_bpm(bpm_val):
                            print(f"--> Successfully sent live BPM: {bpm_val}")
                        else:
                            print("--> Failed sending live BPM")
                    except Exception as e:
                        print(f"--> Transmission error: {e}")

                    # If an interrupt triggered during send_live_bpm(), the pin might
                    # still be latched low. Manually clear it once so the next edge can fire.
                    if hr_sensor.int_pin.value() == 0:
                        hr_sensor._process_fifo(0)

            time.sleep_ms(10)

    except KeyboardInterrupt:
        print("\nStopping monitor and closing network sockets...")
        hr_sensor.int_pin.irq(handler=None)
        hr_sensor._set_ir_amp(0)
        hr_sensor.sensor.shutdown()
        
        net_sender._close_sock()

        # Cycling the interface flushes lwIP's PCB state table from the FreeRTOS C-heap
        try:
            wlan = network.WLAN(network.STA_IF)
            wlan.active(False)
            time.sleep_ms(100)
            wlan.active(True)
        except Exception:
            pass
            
        print("Cleanup complete.")


if __name__ == "__main__":
    main()