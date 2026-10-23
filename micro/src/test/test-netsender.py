from netsender import NetSender
from batchmanager import BatchManager, SequenceTracker
import time
import network
import net
from util import format_iso8601, clean_dir

TEST_DIR = "/test-batches"
TEST_SEQ_KEY = "seq-test"

bm = BatchManager(
        device_id="wearable-mock-001",
        firmware_version="0.1.0",
        storage_dir=TEST_DIR,
        max_readings=10,
        min_free_kb=50
    )
bm.seqTracker = SequenceTracker(key=TEST_SEQ_KEY)

ns = NetSender(bm)

assert net.connectToSavedWifi() == network.STAT_GOT_IP, "Failed to connect to wifi"
network.ipconfig(dns="1.1.1.1") #Bypass any DNS filtering
assert net.syncTime(), "Failed syncing time"
print(f"Synced time, {format_iso8601(time.time())}")

def test_good_upload():
    # 1. Add readings without passing a manual timestamp -> uses live RTC
    bm.add_ppg_record(bpm=72.4, rr_interval=830, quality_score=95)
    time.sleep_ms(150)
    bm.add_ppg_record(bpm=73.0, rr_interval=822, quality_score=94)
    time.sleep_ms(100)
    bm.add_imu_record(mvmt_level=0.15, mvmt_cnt=2, quality_score=98)

    # 2. Flush to disk
    bm.commit_batch(battery_percent=88.0)

    if(ns.send_batches()):
        print("Sent batches")

def test_health_check():
    assert ns.check_health(), "Health check failed"

def test_bad_upload():
    bm.add_ppg_record(1000, 1000, 1000)
    bm.commit_batch()
    assert ns.send_batches() == False, "Bad data upload suceeded and should have failed"

def cleanup():
    clean_dir(TEST_DIR)

test_health_check()
