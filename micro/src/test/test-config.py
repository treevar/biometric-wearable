import _thread
import time
import gc
from config import Config

TEST_NS = "test_cfg"


def test_missing_and_oversized_keys():
    print("[RUNNING] Test missing keys and oversized key behavior...")
    cfg = Config(TEST_NS)

    # 1. Missing key returns default
    assert cfg.get("missing_key") is None, "Expected None for missing key without default"
    assert cfg.get("missing_key", default="fallback") == "fallback", "Expected explicit default fallback"
    assert cfg.get("missing_num", default=42) == 42, "Expected integer default fallback"

    # 2. Key > 15 chars returns default immediately without throwing
    long_key = "a_very_long_key_exceeding_15"
    assert cfg.get(long_key, default="safe") == "safe", "Keys > 15 chars must return default"

    print("[PASS] Missing and oversized key lookups handled correctly.")


def test_integer_storage():
    print("[RUNNING] Test integer (i32) storage and retrieval...")
    cfg = Config(TEST_NS)

    cfg.set("port", 8080)
    cfg.set("zero", 0)
    cfg.set("negative", -42)

    assert cfg.get("port") == 8080, f"Expected 8080, got {cfg.get('port')}"
    assert cfg.get("zero") == 0, f"Expected 0, got {cfg.get('zero')}"
    assert cfg.get("negative") == -42, f"Expected -42, got {cfg.get('negative')}"

    # Overwrite integer with updated value
    cfg.set("port", 80)
    assert cfg.get("port") == 80, f"Expected updated port 80, got {cfg.get('port')}"

    print("[PASS] Integer storage and overwrites verified.")


def test_string_storage():
    print("[RUNNING] Test string (blob) storage and retrieval...")
    cfg = Config(TEST_NS)

    cfg.set("ssid", "Lab-AP")
    cfg.set("pass", "SecretKey123!")
    cfg.set("empty_str", "")

    assert cfg.get("ssid") == "Lab-AP", f"Expected 'Lab-AP', got '{cfg.get('ssid')}'"
    assert cfg.get("pass") == "SecretKey123!", f"Expected 'SecretKey123!', got '{cfg.get('pass')}'"
    assert cfg.get("empty_str") == "", f"Expected empty string, got '{cfg.get('empty_str')}'"

    # Overwrite string with a new value
    cfg.set("ssid", "Home-Wi-Fi")
    assert cfg.get("ssid") == "Home-Wi-Fi", f"Expected 'Home-Wi-Fi', got '{cfg.get('ssid')}'"

    print("[PASS] String storage and overwrites verified.")


def test_type_overwrite():
    print("[RUNNING] Test overwriting key across types (int <-> str)...")
    cfg = Config(TEST_NS)

    # Int -> String
    cfg.set("dynamic_key", 1234)
    assert cfg.get("dynamic_key") == 1234
    cfg.set("dynamic_key", "now_a_string")
    assert cfg.get("dynamic_key") == "now_a_string", "Failed to read string after overwriting integer"

    # String -> Int
    cfg.set("dynamic_key", 5678)
    assert cfg.get("dynamic_key") == 5678, "Failed to read integer after overwriting string"

    print("[PASS] Type mutation on identical key verified.")


def test_persistence_across_instances():
    print("[RUNNING] Test NVS persistence across new Config instances...")
    cfg1 = Config(TEST_NS)
    cfg1.set("persist_int", 9999, save=True)
    cfg1.set("persist_str", "reboot_ready", save=True)

    # Drop reference to simulate garbage collection / reload
    del cfg1
    gc.collect()

    # Re-initialize handle to same namespace (simulating reboot)
    cfg2 = Config(TEST_NS)
    assert cfg2.get("persist_int") == 9999, "Integer value was not persisted to NVS"
    assert cfg2.get("persist_str") == "reboot_ready", "String value was not persisted to NVS"

    print("[PASS] NVS persistence verified across separate instances.")


def test_staged_save():
    print("[RUNNING] Test save=False staging and manual save()...")
    cfg = Config(TEST_NS)

    # Write without immediate commit
    cfg.set("staged_val", "temp_state", save=False)

    # In-memory NVS active page still allows reading before commit
    assert cfg.get("staged_val") == "temp_state", "Failed to retrieve uncommitted in-memory value"

    # Explicitly commit to flash
    cfg.save()

    # Verify persistence after manual commit
    cfg_verify = Config(TEST_NS)
    assert cfg_verify.get("staged_val") == "temp_state", "Manual save() failed to persist to flash"

    print("[PASS] Staged writes and explicit save() verified.")


def test_set_key_length_exception():
    print("[RUNNING] Test set() raises OSError when key > 15 chars...")
    cfg = Config(TEST_NS)
    oversized_key = "exceeds_15_chars"

    caught = False
    try:
        cfg.set(oversized_key, "data")
    except OSError:
        caught = True

    assert caught, "Expected set() to raise OSError on key > 15 characters"
    print("[PASS] OSError properly raised and caught on invalid key length.")


def test_concurrent_thread_access():
    print("[RUNNING] Test concurrent multi-threaded read/write safety...")
    cfg = Config(TEST_NS)
    cfg.set("counter", 0)

    stop_flag = False
    read_errors = 0

    def background_reader():
        nonlocal read_errors
        while not stop_flag:
            val = cfg.get("counter")
            if val is not None and not isinstance(val, int):
                read_errors += 1
            time.sleep_ms(2)

    # Start reader thread simulating web server or sensor task
    _thread.start_new_thread(background_reader, ())

    # Main thread rapidly writes updates
    for i in range(1, 25):
        cfg.set("counter", i)
        cfg.set("sync_token", f"token_{i}")
        time.sleep_ms(3)

    stop_flag = True
    time.sleep_ms(30)  # Wait for worker thread to exit

    assert read_errors == 0, f"Encountered {read_errors} corrupted reads during concurrent execution"
    assert cfg.get("counter") == 24, f"Final counter mismatch: {cfg.get('counter')}"
    print("[PASS] Multi-threaded concurrent access verified without lock corruption.")


def run_tests():
    print("\n--- Starting NVS Config Test Suite ---")
    try:
        test_missing_and_oversized_keys()
        test_integer_storage()
        test_string_storage()
        test_type_overwrite()
        test_persistence_across_instances()
        test_staged_save()
        test_set_key_length_exception()
        test_concurrent_thread_access()
        print("\n=== ALL CONFIG TESTS PASSED ===")
    finally:
        gc.collect()


if __name__ == "__main__":
    run_tests()