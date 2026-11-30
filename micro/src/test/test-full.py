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

CAPTIVE_WAIT = 60000 
WIFI_CONNECT_TIME = 10000
WIFI_RETRY_TIME = 300000


#gc.threshold(4096)
# Make sure cfgs are configured
util.initGenCfg()
net.initNetCfg()
super_max = SuperMax(SDA_PIN, SCL_PIN, INT_PIN)
batch_man = BatchManager()
net_sender = NetSender(batch_man)
web_server = WebServer()
mpu = MPU6050(super_max.i2c)
motion_tracker = MotionTracker(mpu, period_ms=MPU_INTERVAL, max_g=MPU_MAX, event_thresh_g=MPU_THRESH, event_cooldown_ms=MPU_HOLDOFF)
skin_contact = False

def log_except(fn_name, e):
    print(f"[!] Exception in {fn_name}(): {e}")

def connectedToWifi():
    return net.staInt.status() == network.STAT_GOT_IP

CONN_GOOD = 0       # Has a wifi connection
CONN_WAIT = 1       # Waiting to connect
CONN_AP = 2         # Started captive portal
CONN_TIMEOUT = 3    # CAPTIVE_WAIT reached (Will be on timeout for WIFI_RETRY_TIME ms)
wifi_connect_start = 0
ap_start_time = 0
last_conn_state = CONN_WAIT
def get_connection() -> int:
    global wifi_connect_start, ap_start_time, last_conn_state

    if(connectedToWifi()):
        wifi_connect_start = 0
        last_conn_state = CONN_GOOD

    elif(netCfg.get("ssid") and wifi_connect_start == 0):
        wifi_connect_start = time.ticks_ms()
        net.connectToSavedWifiAsync()
        last_conn_state = CONN_WAIT

    elif((not web_server._active and (tick_diff_reached(wifi_connect_start, WIFI_CONNECT_TIME) or not netCfg.get("ssid")))):
        net.stopSta()
        apCreds = net.startAP()
        print(f"[+] Started AP with ssid: '{apCreds[0]}', pswd: '{apCreds[1]}'")
        web_server.start()
        print("[+] Started Server")
        ap_start_time = time.ticks_ms()
        last_conn_state = CONN_AP

    elif(web_server._active and tick_diff_reached(ap_start_time, CAPTIVE_WAIT)):
        end_web_server()
        last_conn_state = CONN_TIMEOUT

    return last_conn_state

def end_web_server():
    global ap_start_time
    net.stopAp()
    ap_start_time = 0
    if(web_server._active):
        web_server.stop()

def disable_radio():
    global wifi_connect_start
    try:
        wifi_connect_start = 0
        net_sender._close_sock()
        net.stopSta()
        end_web_server()
    except Exception as e:
        log_except("disable_radio", e)
    print("[-] Disabled Radio")

def send_live_bpm():
    global skin_contact
    bpm = super_max.bpm_tracker.estimated_bpm
    if(bpm != None and skin_contact):
        if(not net_sender.send_live_bpm(bpm)):
            print("[!] Failed sending live bpm")
        else:
            print("[+] Sent live bpm")
    else:
        print("[!] No bpm to send")

net_actions = {
    "live":0, # Send live BPM
    "batch":0,# Send batches
    "reqs":0  # Sum of total reqs
}

def add_net_action(action):
    global net_actions
    net_actions[action] += 1
    net_actions["reqs"] += 1

def clear_net_action(action):
    global net_actions
    net_actions["reqs"] -= net_actions[action]
    net_actions[action] = 0

def do_reading():
    global skin_contact
    bpm_sum = 0
    ibi_sum = 0
    readings_cnt = 0
    last_seen_seq = -1
    any_beat = False
    raw_ir = 0
    ir_amp = 0
    # Drain fifo READING_PER times, avg readings
    start_ticks = time.ticks_ms()
    skin_in_sample = False
    while readings_cnt < READINGS_PER and not tick_diff_reached(start_ticks, 1000):
        data, seq = super_max.get_latest()
        raw_ir = data.ir_raw
        ir_amp = data.ir_amp
        # Process print output only on beat or cadence
        is_beat = (seq != last_seen_seq) and data.beat
        if is_beat:
            any_beat = True
            last_seen_seq = seq

        # Store
        if(data.skin):
            skin_in_sample = True
        if data.bpm and data.skin and not data.motion:
            readings_cnt += 1
            bpm_sum += data.bpm
            ibi_sum += data.raw_ibi_ms
            
        time.sleep_ms(10)
    skin_contact = skin_in_sample

    if(readings_cnt):
        avg_bpm = bpm_sum / readings_cnt
        avg_ibi = ibi_sum / readings_cnt
        print(f"[*] IR: {raw_ir} | AMP: {ir_amp} | BPM: {avg_bpm:.1f} | IBI: {avg_ibi:.1f} {"[BEAT]" if any_beat else ""}")
        batch_man.add_ppg_record(avg_bpm, avg_ibi, 1)
    gc.collect()

def shutdown_sensors():
    super_max._set_led_amp(0, 0)
    super_max.sensor.shutdown()
    super_max._rm_irq_handler()
    if(super_max.is_setup):
        super_max.reset()
    motion_tracker.reset()
    mpu.sleep()
    print("[-] Sensors shutdown")

# Use as little power as possible
def enter_light_sleep(ms):
    shutdown_sensors()
    disable_radio()
    print(f"[-] Sleeping for {ms}ms")
    machine.lightsleep(ms)

def wakeup():
    print("[+] Awoke")
    super_max._set_irq_handler()
    super_max._set_led_amp(0, DEF_LED_AMP)
    super_max.sensor.wakeup()
    mpu.awaken()

# Has to be called at script end
def safely_close():
    try:
        disable_radio()
        shutdown_sensors()
    except Exception as e:
        log_except("safely_close", e)

def tick_diff_reached(ticks, goal) -> bool:
    return time.ticks_diff(time.ticks_ms(), ticks) >= goal if ticks else False

def main():
    global wifi_connect_start
    net_disabled_until = 0
    has_data = batch_man.has_saved_data()
    send_batch = True
    send_live = True
    can_sleep = False

    # Need to wait for for connection because our time has to be synced
    print("[*] Getting initial connection")
    get_connection()
    while(not connectedToWifi()):
        time.sleep_ms(100)
    if(not net.syncTime()):
        raise RuntimeError("Couldn't sync time")
    else:
        print(f"[*] Current time: {util.format_iso8601(time.time())}")

    if(net_sender.check_health()):
        print("[+] Backend up")
    else:
        print("[!] Backend down")
    if(not send_live):
        disable_radio()
    #netCfg.set("ssid", "")
    # Time HAS to be synced before we can start recording batches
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

    start_time = time.ticks_ms() # Start time of current cycle
    last_live_send_ts = start_time
    send_batch_start = start_time # Time when batches were reguested to send


    loop_sleep = 100
    while True:
        do_reading()
        if(net_disabled_until and time.ticks_diff(net_disabled_until, time.ticks_ms()) <= 0):
            net_disabled_until = 0
        # Reading done
        if(send_batch and tick_diff_reached(start_time, READING_TIME)):
            lvl, cnt = motion_tracker.pop_epoch()
            batch_man.add_imu_record(lvl, cnt, 1)
            send_batch_start = time.ticks_ms()
            batch_name = batch_man.commit_batch()
            has_data = batch_man.has_saved_data() or batch_name != None
            if(has_data):
                if(batch_name):
                    print(f"[*] At batch {batch_name}")
                add_net_action("batch")
            can_sleep = True
            start_time = time.ticks_ms()
        if(send_live and tick_diff_reached(last_live_send_ts, LIVE_INTERVAL)):
            add_net_action("live")
            last_live_send_ts = time.ticks_ms()
        # Net action has been requested and network is enabled
        if(net_actions["reqs"] > 0 and not net_disabled_until):
            conn_stat = get_connection()
            if(conn_stat == CONN_GOOD):
                if(net_actions["live"]):
                    send_live_bpm()
                    clear_net_action("live")
                if(net_actions["batch"]):
                    print("[+] Uploading batches")
                    net_sender.send_batches()
                    clear_net_action("batch")
                super_max._clear_int()
            elif(conn_stat == CONN_TIMEOUT):
                print(f"[!] Failed getting internet connection. Retrying in {WIFI_RETRY_TIME/1000} s")
                net_disabled_until = time.ticks_add(time.ticks_ms(), WIFI_RETRY_TIME)

        elif(can_sleep and not send_live):
            sleep_time = READING_INTERVAL - time.ticks_diff(time.ticks_ms(), send_batch_start)
            if(sleep_time > 0):
                enter_light_sleep(sleep_time)
            wakeup()
            start_time = time.ticks_ms()
            can_sleep = False
        time.sleep_ms(loop_sleep)
try:
    main()
except KeyboardInterrupt:
    print("[!] Keyboard INT")
    safely_close()
        
except Exception as e:
    log_except("main", e)
    safely_close()