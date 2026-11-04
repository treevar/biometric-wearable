from supermax import SuperMax
from netsender import NetSender
import net
import network
import time
import gc

SDA_PIN = 6
SCL_PIN = 7
INT_PIN = 8

PRINT_INTERVAL_MS = 500  # Telemetry update cadence when not hitting a beat

def main():

    if(net.connectToSavedWifi() != network.STAT_GOT_IP):
        print("Failed onnecting to wifi")
        return
    if(not net.syncTime()):
        print("Unable to sync time")
        return
    print("Starting IR telemetry monitor...")

    net_sender = NetSender(None)
    
    hr_sensor = SuperMax(sda_pin=SDA_PIN, scl_pin=SCL_PIN, int_pin=INT_PIN)
    hr_sensor.setup(
        sample_rate=400,
        sample_avg=8,
        skin_thresh=30000,
        target_raw_low=80000,
        target_raw_high=100000
    )

    last_seen_seq = 0
    gc.collect()
    try:
        while True:
            data, seq = hr_sensor.get_latest()

            if seq != last_seen_seq:
                last_seen_seq = seq

                # Print instantly on detected beat, or throttle background status
                is_beat = data.get("beat", False)

                if is_beat:
                    bpm = data.get('bpm')
                    if(bpm):
                        bpm = int(bpm)
                        if(net_sender.send_live_bpm(bpm)):
                            print(f"Sent live BPM of {bpm}")
                        else:
                            print("Failed sending live bpm")
                        print(gc.mem_free())
            #gc.collect()
            time.sleep_ms(10)

    except KeyboardInterrupt:
        print("\nStopping monitor...")
        hr_sensor._set_ir_amp(0)
        net_sender._close_sock()
main()



