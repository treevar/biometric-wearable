from machine import I2C, Pin
import time
import max30102
from bandpass import CascadedPPGFilter
from peakdetector import PPGPeakDetector, HeartRateTracker

DEF_IR_AMP = 63 # [0-255]

class SuperMax:
    def __init__(self, sda_pin, scl_pin, int_pin):
        self.i2c = I2C(0, scl=Pin(scl_pin), sda=Pin(sda_pin), freq=100_000)
        devices = self.i2c.scan()
        if max30102.MAX3010X_I2C_ADDRESS not in devices:
            raise RuntimeError(f"MAX30102 ({max30102.MAX3010X_I2C_ADDRESS}) not responding. Check wiring.")
        self.int_pin = Pin(int_pin, Pin.IN, Pin.PULL_UP)
        # 2. Initialize n-elia MAX30102 Driver for Exact 50 Hz IR Acquisition
        self.sensor = max30102.MAX30102(i2c=self.i2c)
        self.sensor.enable_data_rdy()  # Fires INT on every new 50 Hz sample (use enable_a_full() for batch mode)
        self.sensor.get_int_1()        # Clear initial power-ready interrupt latch so INT line goes high

    def setup(self, sample_rate=400, sample_avg=8, 
                    min_bpm=40, max_bpm=200, 
                    skin_thresh=30000, 
                    tracker_alpha=0.15, tracker_beta=0.01, 
                    target_raw_low=80000, target_raw_high=100000,
                    auto_recal_ms=3000):
        
        self.sensor.setup_sensor(
            led_mode=2,
            adc_range=16384,
            sample_rate=sample_rate,
            led_power=0,
            sample_avg=sample_avg,
            pulse_width=411
        )

        self.sample_freq = sample_rate / sample_avg

        self.ppg_filter = CascadedPPGFilter(self.sample_freq, min_bpm, max_bpm)
        self.peak_detector = PPGPeakDetector(self.sample_freq, min_bpm, max_bpm)
        self.tracker = HeartRateTracker(tracker_alpha, tracker_beta, min_bpm, max_bpm)

        self.target_raw_low = target_raw_low
        self.target_raw_high = target_raw_high

        self.skin_threshold = skin_thresh
        self.auto_recal_ms = auto_recal_ms

        self.reset()

    def _set_ir_amp(self, amp):
        self.current_ir_amp = amp
        self.sensor.set_pulse_amplitude_ir(amp)

    def reset(self):
        self.ppg_filter.reset()
        self.peak_detector.reset()
        self.tracker.reset()
        self.skin_present = False
        self.data_ready= False
        self.last_beat_clock = time.ticks_ms()
        self.warmup_beats_remaining = 3  # Ignore the first 3 peaks after any reset
        self._set_ir_amp(63)

    def do_agc(self, ir_raw):
        # Adjust LED current dynamically based on raw optical feedback
        if(ir_raw < self.skin_threshold):
            self._set_ir_amp(DEF_IR_AMP)
        elif ir_raw < self.target_raw_low and self.current_ir_amp < 240:
            self._set_ir_amp(self.current_ir_amp+2)
        elif ir_raw > self.target_raw_high and self.current_ir_amp > 15:
            self._set_ir_amp(self.current_ir_amp-2)

    def check_skin_present(self, ir_raw, cur_time):
        if ir_raw < self.skin_threshold:
            if self.skin_present:
                self.skin_present = False
                print("Finger removed")
        else:
            if not self.skin_present:
                self.ppg_filter.reset()
                self.peak_detector.reset()
                self.tracker.reset()
                self.last_beat_clock = cur_time
                self.warmup_beats_remaining = 3
                self.skin_present = True
        return self.skin_present

    def do_watchdog(self, cur_time):
        if time.ticks_diff(cur_time, self.last_beat_clock) > self.auto_recal_ms:
            self.ppg_filter.reset()
            self.peak_detector.reset()
            self.warmup_beats_remaining = 3
            self.last_beat_clock = cur_time

    def loop(self):
        self.sensor.check()
        current_time = time.ticks_ms()
        beat_detected_this_cycle = False
        last_raw_ibi = None
        ir_raw = None
        read_samples = 0
        if(not self.sensor.available()):
            return None
        while self.sensor.available():  # Drain FIFO
            _ = self.sensor.pop_red_from_storage()
            ir_raw = self.sensor.pop_ir_from_storage()
            current_time = time.ticks_add(current_time, int((1000/self.sample_freq) if (read_samples) else 0))
            read_samples += 1

            # Skin presence check
            if not self.check_skin_present(ir_raw, current_time):
                continue

            # Automatic Gain Control
            self.do_agc(ir_raw)

            # Signal drift / watchdog timeout
            self.do_watchdog(current_time)

            # DSP: Filter and Peak Detector
            clean_val = self.ppg_filter.process(-ir_raw)
            is_beat = self.peak_detector.process(clean_val)

            if is_beat:
                self.last_beat_clock = current_time

                # Discard initial filter ringing peaks
                if self.warmup_beats_remaining > 0:
                    self.warmup_beats_remaining -= 1
                    continue

                if self.peak_detector.recent_ibis_ms:
                    raw_ibi = self.peak_detector.recent_ibis_ms[-1]

                    # Validate within matched physiological bounds
                    if self.peak_detector.min_ibi_ms <= raw_ibi <= self.peak_detector.max_ibi_ms:
                        beat_detected_this_cycle = True
                        last_raw_ibi = raw_ibi
                        # Feed the raw IBI directly into the tracker
                        self.tracker.update(True, current_time, raw_ibi)

        # If finger off or tracker has not captured initial beats yet
        if self.tracker.estimated_bpm is None:
            return None

        instant_bpm = (60000.0 / last_raw_ibi) if last_raw_ibi else None

        return {
            "bpm": round(self.tracker.estimated_bpm, 1),
            "instant_bpm": round(instant_bpm, 1) if instant_bpm else None,
            "beat": beat_detected_this_cycle,
            "raw_ibi_ms": round(last_raw_ibi, 1) if last_raw_ibi else None,
            "coasting": self.tracker.coasting,
            "ir_raw": ir_raw,
            "ir_amp": self.current_ir_amp
        }
        