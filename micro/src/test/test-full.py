import net
import network
from supermax import SuperMax
from netsender import NetSender
import util
import time
from config import netCfg, genCfg
from webserver import WebServer
from batchmanager import BatchManager
import gc

SDA_PIN = 6
SCL_PIN = 7
INT_PIN = 8

# Sensor Config
SAMPLE_RATE = 400
SAMPLE_AVG = 8
MIN_BPM = 40
MAX_BPM = 200
SKIN_THRESHOLD = 30000
TARGET_RAW_LOW = 80000
TARGET_RAW_HIGH = 100000
TRACKER_ALPHA = 0.3
TRACKER_BETA = 0.02
AUTO_RECAL_MS = 3000
FIFO_ALMOST_FULL = 17
MAX_BPM_JUMP = 25
MAX_CONSECUTIVE_REJECTS = 3

# Net Sending Config
READINGS_PER=10
READING_INTERVAL=60000


def start_captive_wifi_getter():
    connected = False
    if(netCfg.get("ssid")):
        connected = net.connectToSavedWifi() == network.STAT_GOT_IP
    if(not connected):
        netCfg.set("ssid", "")
        apCreds = net.startAP()
        print(f"Started AP with ssid: '{apCreds[0]}', pswd: '{apCreds[1]}'")
        server = WebServer()
        server.start()
        print("Started Server")

def do_reading():
    last_seen_seq = -1
    cur_read_samples = 0
    try:
        while cur_read_samples < READINGS_PER:
            now = time.ticks_ms()
            data, seq = super_max.get_latest()

            # Process print output only on beat or cadence
            is_beat = (seq != last_seen_seq) and data.beat
            if is_beat:
                last_seen_seq = seq

            if is_beat:
                gc.collect()

            # Transmit cadence
            if data.bpm and data.skin:
                bpm_val = round(data.bpm, 1)
                print("Saving Bpm to batch man")

                batch_man.add_ppg_record(data.bpm, )

                # If an interrupt triggered during send_live_bpm(), the pin might
                # still be latched low. Manually clear it once so the next edge can fire.
                if super_max.int_pin.value() == 0:
                    super_max._process_fifo(0)

            time.sleep_ms(10)

    except KeyboardInterrupt:
        print("\nStopping monitor and closing network sockets...")
        super_max._rm_irq_handler()
        super_max._set_ir_amp(0)
        super_max.sensor.shutdown()
        
        net_sender._close_sock()

        try:
            net.staInt.active(False)
        except Exception:
            pass
            
        print("Cleanup complete.")

super_max = SuperMax(SDA_PIN, SCL_PIN, INT_PIN)
batch_man = BatchManager()
net_sender = NetSender(batch_man)
# Make sure cfgs are configured
util.initGenCfg()
net.initNetCfg()
# Make sure we are connected to internet
start_captive_wifi_getter()
super_max.setup(SAMPLE_RATE, SAMPLE_AVG, 
                MIN_BPM, MAX_BPM, 
                SKIN_THRESHOLD, 
                TRACKER_ALPHA, TRACKER_BETA, 
                TARGET_RAW_LOW, TARGET_RAW_HIGH, 
                AUTO_RECAL_MS, 
                FIFO_ALMOST_FULL, 
                MAX_BPM_JUMP, MAX_CONSECUTIVE_REJECTS)

# Wait for wifi connection
while(not netCfg.get("ssid")):
    time.sleep_ms(100)

if(not net.syncTime()):
    print("Couldn't sync time")
else:
    print(f"Current time: {util.format_iso8601(time.time())}")

