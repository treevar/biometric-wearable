import os
import gc
from config import genCfg
from batchmanager.sequence import SequenceTracker
from util import format_iso8601_from_ms, get_ms_since_epoch, dir_has_files

def normalize_quality(q):
    return round(q / 100.0, 2) if q > 1.0 else round(q, 2)

RECORD_PPG = 0
RECORD_IMU = 1

#Size on Flash:
# Base (No readings): ~210 Bytes
# Each reading: ~85-90 Bytes (Varies depending on data)
# Each file takes up atleast one block (4KB)
# 4096 - 210 = 3886
# 3886 / 90 = 43
# Max readings at 42 leaves a decent safety buffer and utilizes ~90% of the flash block

class BatchManager:
    def __init__(
        self,
        device_id=None,
        firmware_version=None,
        storage_dir="/batches",
        max_readings=42,
        min_free_kb=100
    ):
        self.device_id = device_id if device_id is not None else genCfg.get("id", "1337")
        self.firmware_version = firmware_version if firmware_version is not None else genCfg.get("firm_ver", "0.1.0")
        self.dir = storage_dir
        self.max_readings = max_readings
        self.min_free_kb = min_free_kb
        self.seqTracker = SequenceTracker()

        try:
            os.mkdir(self.dir)
        except OSError:
            pass

        self.start_ts = 0
        self.ppg_data = []
        self.imu_data = []
        self.battery_pct = 0

    def _set_time(self, timestamp=None):
        self.start_ts = timestamp if timestamp else get_ms_since_epoch()

    def _verify_time_set(self, timestamp=None):
        if not self.start_ts:
            self._set_time(timestamp)

    def _get_offset(self, timestamp=None):
        now = timestamp if timestamp else get_ms_since_epoch()
        offset_ms = int(now - self.start_ts)
        return offset_ms

    def _get_free_kb(self):
        s = os.statvfs('/')
        return (s[0] * s[3]) / 1024

    def _commit_if_full(self):
        if len(self.ppg_data) + len(self.imu_data) >= self.max_readings:
            self.commit_batch()

    def _add_record(self, rec_type, data0, data1, quality_score, timestamp=None):
        timestamp = timestamp if timestamp else get_ms_since_epoch()
        self._verify_time_set(timestamp)
        offset_ms = self._get_offset(timestamp)
        sqi = normalize_quality(quality_score)
        if(rec_type == RECORD_PPG):
            self.ppg_data.append((round(data0, 1), int(data1), sqi, offset_ms))
        elif(rec_type == RECORD_IMU):
            self.imu_data.append((round(data0, 2), int(data1), sqi, offset_ms))
        self._commit_if_full()

    def batch_has_data(self):
        return self.ppg_data or self.imu_data

    def has_saved_data(self):
        return dir_has_files(self.dir)

    def add_ppg_record(self, bpm, rr_interval, quality_score, timestamp=None):
        self._add_record(RECORD_PPG, bpm, rr_interval, quality_score, timestamp)

    def add_imu_record(self, mvmt_level, mvmt_cnt, quality_score, timestamp=None):
        self._add_record(RECORD_IMU, mvmt_level, mvmt_cnt, quality_score, timestamp)

    def commit_batch(self, battery_percent=None, steps=None):
        """Flushes in-memory readings to flash strictly adhering to the upload contract."""
        if not self.batch_has_data():
            return None

        # Check flash headroom, purge oldest if full
        while self._get_free_kb() < self.min_free_kb:
            earliest = self.get_earliest()
            if earliest:
                print(f"[Storage Full] Purging oldest batch: {earliest}")
                #print("free mem now: ", self._get_free_kb())
                self.rm_earliest()
            else:
                break

        # Acquire strictly monotonic batch ID
        batch_num = self.seqTracker.next_id() # returns current and increments
        batch_str_id = f"{self.device_id}-{batch_num:06d}"
        filename = f"{self.dir}/{batch_num:08d}.json"
        iso_recorded_at = format_iso8601_from_ms(int(self.start_ts))
        battery_percent = battery_percent if battery_percent is not None else self.battery_pct

        # Stream directly into JSON upload format
        with open(filename, "w") as f:
            # Header metadata
            f.write(
                '{"schema_version":"1.0",'
                '"device_id":"%s",'
                '"batch_id":"%s",'
                '"recorded_at":"%s",'
                '"battery_percent":%.1f,'
                '"firmware_version":"%s"'
                % (
                    self.device_id,
                    batch_str_id,
                    iso_recorded_at,
                    battery_percent,
                    self.firmware_version,
                )
            )
            if steps is not None:
                f.write(',"steps":%d' % steps)
            if(self.ppg_data):
                f.write(",\n")
                f.write('"heart_readings":[')
                # Heart readings array
                for i, (bpm, rr, sqi, off) in enumerate(self.ppg_data):
                    if i > 0:
                        f.write(",")
                    f.write(
                        '{"offset_ms":%d,"heart_rate_bpm":%s,"rr_interval_ms":%d,"quality_score":%.2f}'
                        % (off, bpm, rr, sqi)
                    )
                f.write("]")

            # Movement summaries array
            if(self.imu_data):
                f.write(",\n")
                f.write('"movement_summaries":[')
                for i, (lvl, cnt, sqi, off) in enumerate(self.imu_data):
                    if i > 0:
                        f.write(",")
                    f.write(
                        '{"offset_ms":%d,"movement_level":%.2f,"movement_count":%d,"quality_score":%.2f}'
                        % (off, lvl, cnt, sqi)
                    )
                f.write("]")
            f.write('}')

        # Clear RAM buffers
        self.ppg_data.clear()
        self.imu_data.clear()
        self.start_ts = 0
        self.battery_pct = 0
        gc.collect()

        return filename

    def get_earliest(self):
        """Returns the full path to the oldest batch ready for upload, or None."""
        try:
            files = [f for f in os.listdir(self.dir) if f.endswith(".json")]
            if not files:
                return None
            files.sort()
            return f"{self.dir}/{files[0]}"
        except Exception:
            return None

    def rm_earliest(self):
        """Deletes the oldest uploaded batch."""
        earliest = self.get_earliest()
        if earliest:
            try:
                os.remove(earliest)
                return True
            except OSError:
                pass
        return False
