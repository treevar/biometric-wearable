import os
import gc
from config import genCfg
from batchmanager.sequence import SequenceTracker
from util import format_iso8601_from_ms, get_ms_since_epoch

class BatchManager:
    def __init__(
        self,
        device_id=genCfg.get("id", "1337"),
        firmware_version=genCfg.get("firm_ver", "0.1.0"),
        storage_dir="/batches",
        max_readings=120,
        min_free_kb=100
    ):
        self.device_id = device_id
        self.firmware_version = firmware_version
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

    def _get_free_kb(self):
        s = os.statvfs('/')
        return (s[0] * s[3]) / 1024

    def add_ppg(self, bpm, rr_interval, quality_score, timestamp=None):
        if not self.ppg_data and not self.imu_data:
            self.start_ts = timestamp if timestamp else get_ms_since_epoch()

        now = timestamp if timestamp else get_ms_since_epoch()
        offset_ms = int((now - self.start_ts) * 1000)

        # Normalize quality score to 0.0 - 1.0 if passed as 0 - 100
        sqi = round(quality_score / 100.0, 2) if quality_score > 1.0 else round(quality_score, 2)

        self.ppg_data.append((round(bpm, 1), int(rr_interval), sqi, offset_ms))

        if len(self.ppg_data) + len(self.imu_data) >= self.max_readings:
            self.commit_batch()

    def add_imu(self, mvmt_level, mvmt_cnt, quality_score, timestamp=None):
        if not self.ppg_data and not self.imu_data:
            self.start_ts = timestamp if timestamp else get_ms_since_epoch()

        now = timestamp if timestamp else get_ms_since_epoch()
        offset_ms = int((now - self.start_ts) * 1000)

        sqi = round(quality_score / 100.0, 2) if quality_score > 1.0 else round(quality_score, 2)

        self.imu_data.append((round(mvmt_level, 2), int(mvmt_cnt), sqi, offset_ms))

        if len(self.ppg_data) + len(self.imu_data) >= self.max_readings:
            self.commit_batch()

    def commit_batch(self, battery_percent=100.0):
        """Flushes in-memory readings to flash strictly adhering to the upload contract."""
        if not self.ppg_data and not self.imu_data:
            return None

        # Check flash headroom, purge oldest if full
        while self._get_free_kb() < self.min_free_kb:
            earliest = self.get_earliest()
            if earliest:
                print(f"[Storage Full] Purging oldest batch: {earliest}")
                print("free mem now", self._get_free_kb())
                self.rm_earliest()
            else:
                break

        # Acquire strictly monotonic batch ID
        batch_num = self.seqTracker.next_id() # returns current and increments
        batch_str_id = f"{self.device_id}-{batch_num:06d}"
        filename = f"{self.dir}/{batch_num:08d}.json"
        iso_recorded_at = format_iso8601_from_ms(int(self.start_ts))

        # Stream directly into JSON upload format
        with open(filename, "w") as f:
            # Header metadata
            f.write(
                '{"schema_version":"1.0",'
                '"device_id":"%s",'
                '"batch_id":"%s",'
                '"recorded_at":"%s",'
                '"battery_percent":%.1f,'
                '"firmware_version":"%s",'
                '"heart_readings":['
                % (
                    self.device_id,
                    batch_str_id,
                    iso_recorded_at,
                    battery_percent,
                    self.firmware_version,
                )
            )

            # Heart readings array
            for i, (bpm, rr, sqi, off) in enumerate(self.ppg_data):
                if i > 0:
                    f.write(",")
                f.write(
                    '{"offset_ms":%d,"heart_rate_bpm":%s,"rr_interval_ms":%d,"quality_score":%.2f}'
                    % (off, bpm, rr, sqi)
                )

            # Movement summaries array
            f.write('],"movement_summaries":[')
            for i, (lvl, cnt, sqi, off) in enumerate(self.imu_data):
                if i > 0:
                    f.write(",")
                f.write(
                    '{"offset_ms":%d,"movement_level":%.2f,"movement_count":%d,"quality_score":%.2f}'
                    % (off, lvl, cnt, sqi)
                )

            f.write(']}')

        # Clear RAM buffers
        self.ppg_data.clear()
        self.imu_data.clear()
        self.start_ts = 0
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