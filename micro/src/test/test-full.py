import net
import network
from supermax import SuperMax, DEF_LED_AMP
from netsender import NetSender
import util
import time
from config import netCfg
from webserver import WebServer
from batchmanager import BatchManager
from motion import MotionTracker
from mpu6050 import MPU6050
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
REJECTION_G_FORCE = 0.11
HOLDOFF_MS = 400
MAX_OPTICAL_SLEW = 1500

MPU_INTERVAL=50
MPU_THRESH=0.11
MPU_MAX=0.5
MPU_HOLDOFF=1500

# Net Sending Config
READINGS_PER=10
READING_TIME=60000
READING_INTERVAL=60000
LIVE_INTERVAL = 30000

WIFI_CONNECT_WAIT = 60000 
WIFI_RETRY_TIME = 300000


gc.threshold(4096)
# Make sure cfgs are configured
util.initGenCfg()
net.initNetCfg()
super_max = SuperMax(SDA_PIN, SCL_PIN, INT_PIN)
batch_man = BatchManager()
net_sender = NetSender(batch_man)
web_server = WebServer()
mpu = MPU6050(super_max.i2c)
motion_tracker = MotionTracker(mpu, period_ms=MPU_INTERVAL, max_g=MPU_MAX, event_thresh_g=MPU_THRESH, event_cooldown_ms=MPU_HOLDOFF)

def start_captive_wifi_getter() -> bool:
    connected = False
    if(netCfg.get("ssid")):
        connected = net.connectToSavedWifi() == network.STAT_GOT_IP
    if(not connected):
        netCfg.set("ssid", "")
        apCreds = net.startAP()
        print(f"Started AP with ssid: '{apCreds[0]}', pswd: '{apCreds[1]}'")
        web_server.start()
        print("Started Server")
    return connected

def end_web_server():
    web_server.stop()
    net.apInt.active(False)

def do_reading():
    bpm_sum = 0
    ibi_sum = 0
    readings_cnt = 0
    last_seen_seq = -1
    any_beat = False
    raw_ir = 0
    ir_amp = 0
    # Drain fifo READING_PER times, avg readings
    while readings_cnt < READINGS_PER:
        data, seq = super_max.get_latest()
        raw_ir = data.ir_raw
        ir_amp = data.ir_amp
        # Process print output only on beat or cadence
        is_beat = (seq != last_seen_seq) and data.beat
        if is_beat:
            any_beat = True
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
    print(f"IR: {raw_ir} | AMP: {ir_amp} | BPM: {avg_bpm} | IBI: {avg_ibi} {"[BEAT]" if any_beat else ""}")
    batch_man.add_ppg_record(avg_bpm, avg_ibi, 1)

def enter_light_sleep(ms):
    super_max._set_led_amp(0, 0)
    super_max.sensor.shutdown()
    super_max._rm_irq_handler()
    net_sender._close_sock()
    disable_radio()
    print(f"sleeping for {ms}ms")
    machine.lightsleep(ms)

def wakeup():
    print("wakeup")
    super_max._set_irq_handler()
    super_max._set_led_amp(0, DEF_LED_AMP)
    super_max.sensor.wakeup()

def disable_radio():
    net_sender._close_sock()
    try:
        if net.staInt.isconnected():
            net.staInt.disconnect()
            time.sleep_ms(100)
        net.staInt.active(False)
        end_web_server()
    except Exception:
        pass

def wait_for_wifi(ms):
    start_time = time.ticks_ms()
    while(time.ticks_diff(time.ticks_ms(), start_time) < ms):
        if(net.staInt.status() == network.STAT_GOT_IP):
            return True
        time.sleep_ms(100)
    return False

# Make sure we are connected to internet

# Wifi
# Async need to start connect
# Fn to check if connected
# Fn 


def send_live_bpm():
    bpm = super_max.bpm_tracker.estimated_bpm
    if(bpm != None):
        if(not net_sender.send_live_bpm(bpm)):
            print("Couldnt send live bpm")


#1 Prompt user for wifi and pswd if cant connect to wifi
#2 Disconnect and disable radio to save power
#3 Conduct readings
#4 Connect to wifi (Prompt user for creds if cant connect)
#5 Send data to server
#6 Disconnect wifi and disable radio
#7 Enter light sleep
#8 Repeat from step 3

def main():
    #1
    start_captive_wifi_getter()

    # Wait for wifi connection
    if(not net.syncTime()):
        print("Couldn't sync time")
    else:
        print(f"Current time: {util.format_iso8601(time.time())}")

    if(net_sender.check_health()):
        print("Backend up")
    else:
        print("backend down")
        return
    #2
    disable_radio()
    print("radio off")

    start_time = time.ticks_ms()
    send_batch_start = start_time

    super_max.setup(SAMPLE_RATE, SAMPLE_AVG, 
                MIN_BPM, MAX_BPM, 
                SKIN_THRESHOLD, 
                TRACKER_ALPHA, TRACKER_BETA, 
                TARGET_RAW_LOW, TARGET_RAW_HIGH, 
                AUTO_RECAL_MS, 
                FIFO_ALMOST_FULL, 
                MAX_BPM_JUMP, MAX_CONSECUTIVE_REJECTS,
                REJECTION_G_FORCE, HOLDOFF_MS,
                MAX_OPTICAL_SLEW)
    super_max.attach_imu(motion_tracker)
    motion_tracker.start()
    #8
    net_disabled_until = 0
    has_data = batch_man.has_saved_data()
    send_live = False
    can_sleep = False
    last_live_send_ts = 0
    try:
        while True:
                # Reading done
                if(time.ticks_diff(time.ticks_ms(), start_time) >= READING_TIME):
                    lvl, cnt = motion_tracker.pop_epoch()
                    batch_man.add_imu_record(lvl, cnt, 1)
                    send_batch_start = time.ticks_ms()
                    has_data = batch_man.has_saved_data() or batch_man.commit_batch() != None
                    if(net_disabled_until and time.ticks_diff(net_disabled_until, time.ticks_ms()) <= 0):
                        net_disabled_until = 0
                    if(has_data and not net_disabled_until):
                        start_captive_wifi_getter()
                        if(wait_for_wifi(WIFI_CONNECT_WAIT)):
                            net_sender.send_batches()
                        else: # Wifi connect failed, disable for a period
                            net_disabled_until = time.ticks_add(time.ticks_ms(), WIFI_RETRY_TIME)
                            print(f"Net connect failed, disabled net for {WIFI_RETRY_TIME}ms")
                    can_sleep = True
                    # Runs after we wake back up
                else: #3
                    do_reading()
                    time.sleep_ms(100)
                if(can_sleep and not send_live):
                    sleep_time = READING_INTERVAL - time.ticks_diff(time.ticks_ms(), send_batch_start)
                    if(sleep_time > 0):
                        enter_light_sleep(sleep_time)
                    wakeup()
                    start_time = time.ticks_ms()
                    can_sleep = False
                if(send_live):
                    if(time.ticks_diff(time.ticks_ms(), last_live_send_ts) >= LIVE_INTERVAL):
                        send_live_bpm()
                        last_live_send_ts = time.ticks_ms()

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
main()