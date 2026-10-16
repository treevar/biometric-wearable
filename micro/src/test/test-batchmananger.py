import os
import time
import json
import gc
from net import connectToWifi
import network
from util import format_iso8601
# ---------------------------------------------------------------------------
# Platform Compatibility & Time Helpers
# ---------------------------------------------------------------------------

if connectToWifi("trevor-laptop", "KaEArRno") != network.STAT_GOT_IP:
    print("Failed wifi connect")


def file_exists(path: str) -> bool:
    """Checks file existence using os.stat instead of os.path."""
    try:
        os.stat(path)
        return True
    except OSError:
        return False


def sync_rtc_ntp(host="10.42.0.1"):
    """Syncs RTC with your laptop's Chrony NTP server."""
    try:
        import ntptime
        ntptime.host = host
        print(f"[NTP] Querying {host}...")
        ntptime.settime()
        t = time.gmtime()
        print("[NTP] Success! RTC UTC Time: %04d-%02d-%02d %02d:%02d:%02d" % (t[0], t[1], t[2], t[3], t[4], t[5]))
        return True
    except ImportError:
        print("[NTP] ntptime module not found (running on PC). Skipping hardware sync.")
        return False
    except OSError as e:
        print(f"[NTP] Sync failed: {e}. Check Wi-Fi connection and Chrony status.")
        return False


# ---------------------------------------------------------------------------
# Module Imports
# ---------------------------------------------------------------------------


from batchmanager.sequence import SequenceTracker
from batchmanager import BatchManager


TEST_DIR = "/test_batches"
TEST_SEQ_FILE = "/test_seq.bin"


def clean_test_environment():
    try:
        files = os.listdir(TEST_DIR)
        for f in files:
            try:
                os.remove(f"{TEST_DIR}/{f}")
            except OSError:
                pass
        os.rmdir(TEST_DIR)
    except OSError:
        pass

    try:
        os.remove(TEST_SEQ_FILE)
    except OSError:
        pass


def test_iso8601_formatter():
    print("[RUNNING] Test ISO 8601 formatting...")
    
    # 845499120 = seconds from 2000-01-01 to 2026-10-16 20:52:00 UTC
    # (If running on a desktop PC with a 1970 epoch, we add 946684800)
    is_micropython = (time.gmtime(0)[0] == 2000)
    test_secs = 845499120 if is_micropython else (845499120 + 946684800)

    formatted = format_iso8601(test_secs)
    expected = "2026-10-16T20:52:00Z"

    assert formatted == expected, f"Expected {expected}, got {formatted}"
    print(f"[PASS] ISO 8601 formatting verified: {formatted}")


def test_sequence_tracker():
    print("[RUNNING] Test SequenceTracker monotonicity...")
    tracker = SequenceTracker(filepath=TEST_SEQ_FILE)
    id1 = tracker.next_id()
    id2 = tracker.next_id()
    assert id1 == 1, f"Expected 1, got {id1}"
    assert id2 == 2, f"Expected 2, got {id2}"

    tracker_reboot = SequenceTracker(filepath=TEST_SEQ_FILE)
    id3 = tracker_reboot.next_id()
    assert id3 == 3, f"Expected 3, got {id3}"
    print("[PASS] SequenceTracker increments monotonically across instances.")


def test_live_ntp_batch_contract():
    print("[RUNNING] Test live batch recording and JSON upload contract...")
    bm = BatchManager(
        device_id="wearable-001",
        firmware_version="0.1.0",
        storage_dir=TEST_DIR,
        max_readings=10,
        min_free_kb=50
    )
    bm.seqTracker = SequenceTracker(filepath=TEST_SEQ_FILE)

    # 1. Add readings without passing a manual timestamp -> uses live RTC
    bm.add_ppg(bpm=72.4, rr_interval=830, quality_score=95)
    time.sleep_ms(150)
    bm.add_ppg(bpm=73.0, rr_interval=822, quality_score=94)
    time.sleep_ms(100)
    bm.add_imu(mvmt_level=0.15, mvmt_cnt=2, quality_score=98)

    # 2. Flush to disk
    batch_file = bm.commit_batch(battery_percent=88.0)
    assert batch_file is not None, "commit_batch returned None"
    assert file_exists(batch_file), f"Batch file missing on disk: {batch_file}"

    # 3. Inspect JSON output
    with open(batch_file, "r") as f:
        data = json.load(f)

    print(f"[VERIFY] Batch recorded_at: {data.get('recorded_at')}")

    # Ensure year matches current calendar year (2026) and not 1970 or 2000
    recorded_at = data.get("recorded_at", "")
    assert recorded_at.startswith("2026-"), f"Expected 2026 timestamp, got: {recorded_at}"

    # Verify PPG array and non-zero hardware tick offsets
    heart_readings = data.get("heart_readings", [])
    assert len(heart_readings) == 2, f"Expected 2 readings, got {len(heart_readings)}"
    assert heart_readings[0]["offset_ms"] == 0, f"First reading offset should be 0, got {heart_readings[0]['offset_ms']}"
    assert heart_readings[1]["offset_ms"] >= 140, f"Expected second reading offset >= 140ms, got {heart_readings[1]['offset_ms']}"

    # Verify IMU array and offset
    imu_readings = data.get("movement_summaries", [])
    assert len(imu_readings) == 1, f"Expected 1 reading, got {len(imu_readings)}"
    assert imu_readings[0]["offset_ms"] >= 240, f"Expected IMU offset >= 240ms, got {imu_readings[0]['offset_ms']}"

    print("[PASS] Live NTP batch contract and sub-second offsets verified.")


def test_auto_commit_on_limit():
    print("[RUNNING] Test automatic flush on reading limit...")
    bm = BatchManager(storage_dir=TEST_DIR, max_readings=3)
    bm.seqTracker = SequenceTracker(filepath=TEST_SEQ_FILE)

    bm.add_ppg(68.0, 880, 90)
    bm.add_ppg(69.0, 870, 90)
    assert len(bm.ppg_data) == 2

    # 3rd reading triggers commit automatically
    bm.add_imu(0.1, 1, 95)
    assert len(bm.ppg_data) == 0, "Buffer not cleared after auto-commit"
    assert len(bm.imu_data) == 0, "Buffer not cleared after auto-commit"
    print("[PASS] Automatic commit on count ceiling verified.")


def test_fifo_get_and_rm_earliest():
    print("[RUNNING] Test FIFO retrieval and deletion...")
    bm = BatchManager(storage_dir=TEST_DIR)

    earliest = bm.get_earliest()
    assert earliest is not None, "Expected earliest file to exist"

    initial_files = len([f for f in os.listdir(TEST_DIR) if f.endswith(".json")])
    assert initial_files >= 2

    bm.rm_earliest()
    new_files = len([f for f in os.listdir(TEST_DIR) if f.endswith(".json")])
    assert new_files == initial_files - 1, "File was not removed from disk"
    print("[PASS] FIFO deletion verified.")

def test_flash_purge_threshold():
    print("\n[RUNNING] Test Flash Purge & FIFO Overflow...")
    
    # Check current free flash
    s = os.statvfs('/')
    current_free_kb = (s[0] * s[3]) / 1024
    print(f"Current free flash: {current_free_kb:.1f} KB")

    # 1. Initialize manager with min_free_kb set 100 KB ABOVE current free space
    # This guarantees the purge condition triggers on commit without wearing flash
    simulated_threshold_kb = int(current_free_kb + 100)
    
    bm = BatchManager(
        storage_dir=TEST_DIR,
        max_readings=10,
        min_free_kb=simulated_threshold_kb
    )
    bm.seqTracker = SequenceTracker(filepath=TEST_SEQ_FILE)

    # 2. Pre-create 3 small batches (IDs 1, 2, 3)
    # Temporarily set min_free_kb low so they write cleanly
    bm.min_free_kb = 10
    
    for i in range(1, 4):
        bm.add_ppg(bpm=70 + i, rr_interval=850, quality_score=95)
        bm.add_imu(mvmt_level=0.1, mvmt_cnt=1, quality_score=95)
        bm.commit_batch()

    files = sorted([f for f in os.listdir(TEST_DIR) if f.endswith(".json")])
    print(f"Pre-created {len(files)} batches: {files}")
    assert len(files) == 3, f"Expected 3 batches, found {len(files)}"
    assert files[0].endswith("00000001.json"), f"Expected first file to be ID 1, got {files[0]}"

    # 3. Now arm the simulated high threshold
    bm.min_free_kb = simulated_threshold_kb
    print(f"Armed min_free_kb threshold to {bm.min_free_kb} KB")

    # 4. Commit a 4th batch (ID 4)
    # This MUST purge the oldest file (00000001.json) before writing 00000004.json
    bm.add_ppg(bpm=75, rr_interval=800, quality_score=98)
    bm.add_imu(mvmt_level=0.2, mvmt_cnt=3, quality_score=98)
    new_file = bm.commit_batch()

    # 5. Verify the filesystem state
    remaining_files = sorted([f for f in os.listdir(TEST_DIR) if f.endswith(".json")])
    print(f"Batches on disk after threshold trigger: {remaining_files}")

    # ID 1 must be gone
    assert "00000001.json" not in remaining_files, "Oldest batch (ID 1) was not purged!"
    # ID 4 must exist
    assert any(f.endswith("00000004.json") for f in remaining_files), "New batch (ID 4) was not created!"
    # Next in line to be uploaded should now be ID 2
    assert bm.get_earliest() == f"{TEST_DIR}/00000002.json", f"Expected earliest to be ID 2, got {bm.get_earliest()}"

    print("[PASS] Flash purge threshold properly pruned the oldest batch.")

def run_tests():
    print("\n--- Starting BatchManager Test Suite (NTP Enabled) ---")
    
    # 1. Sync RTC with laptop NTP server first
    sync_rtc_ntp("10.42.0.1")

    clean_test_environment()
    try:
        test_iso8601_formatter()
        test_sequence_tracker()
        test_live_ntp_batch_contract()
        test_auto_commit_on_limit()
        test_fifo_get_and_rm_earliest()
        clean_test_environment()
        test_flash_purge_threshold()
        print("\n=== ALL TESTS PASSED SUCCESSFULLY ===")
    finally:
        clean_test_environment()
        gc.collect()


if __name__ == "__main__":
    run_tests()