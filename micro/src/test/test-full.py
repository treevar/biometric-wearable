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
import machine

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
READING_TIME=60000
READING_INTERVAL=60000


# Make sure cfgs are configured
util.initGenCfg()
net.initNetCfg()
super_max = SuperMax(SDA_PIN, SCL_PIN, INT_PIN)
batch_man = BatchManager()
net_sender = NetSender(batch_man)

def start_captive_wifi_getter() -> bool:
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
    return connected

def do_reading():
    bpm_sum = 0
    ibi_sum = 0
    readings_cnt = 0
    last_seen_seq = -1
    # Drain fifo READING_PER times, avg readings
    while readings_cnt < READINGS_PER:
        data, seq = super_max.get_latest()

        # Process print output only on beat or cadence
        is_beat = (seq != last_seen_seq) and data.beat
        if is_beat:
            last_seen_seq = seq
            gc.collect()

        # Store
        if data.bpm and data.skin and not data.motion:
            readings_cnt += 1
            bpm_sum += data.bpm
            ibi_sum += data.raw_ibi_ms
            
        time.sleep_ms(10)

    avg_bpm = bpm_sum / readings_cnt
    avg_ibi = ibi_sum / readings_cnt
    batch_man.add_ppg_record(avg_bpm, avg_ibi, 1)

def enter_light_sleep(ms):
    super_max._set_led_amp(0, 0)
    super_max.sensor.shutdown()
    net_sender._close_sock()
    disable_radio()
    machine.lightsleep(ms)

def disable_radio():
    net.staInt.disconnect()
    net.staInt.active(False)

# Make sure we are connected to internet
super_max.setup(SAMPLE_RATE, SAMPLE_AVG, 
                MIN_BPM, MAX_BPM, 
                SKIN_THRESHOLD, 
                TRACKER_ALPHA, TRACKER_BETA, 
                TARGET_RAW_LOW, TARGET_RAW_HIGH, 
                AUTO_RECAL_MS, 
                FIFO_ALMOST_FULL, 
                MAX_BPM_JUMP, MAX_CONSECUTIVE_REJECTS)


#1 Prompt user for wifi and pswd if cant connect to wifi
#2 Disconnect and disable radio to save power
#3 Conduct readings
#4 Connect to wifi (Prompt user for creds if cant connect)
#5 Send data to server
#6 Disconnect wifi and disable radio
#7 Enter light sleep
#8 Repeat from step 3

#1
start_captive_wifi_getter()

# Wait for wifi connection
while(not netCfg.get("ssid")):
    time.sleep_ms(100)

if(not net.syncTime()):
    print("Couldn't sync time")
else:
    print(f"Current time: {util.format_iso8601(time.time())}")

#2
disable_radio()

start_time = time.ticks_ms()

#8
while True:
    try:
        if(time.ticks_diff(time.ticks_ms(), start_time) >= READING_TIME):
            send_batch_start = time.ticks_ms()
            batch_man.commit_batch()
            #4
            if(not start_captive_wifi_getter()):
                while(net.staInt.status() != network.STAT_GOT_IP):
                    time.sleep_ms(100)
            #5
            net_sender.send_batches()
            #6 & 7
            enter_light_sleep(READING_INTERVAL - time.ticks_diff(time.ticks_ms(), send_batch_start))
            # Runs after we wake back up
            start_time = time.ticks_ms()
        else: #3
            do_reading()




    except KeyboardInterrupt:
            print("\nStopping monitor and closing network sockets...")
            super_max._rm_irq_handler()
            super_max._set_led_amp(0, 0)
            super_max.sensor.shutdown()
            
            net_sender._close_sock()
    
            try:
                net.staInt.active(False)
            except Exception:
                pass
                
            print("Cleanup complete.")