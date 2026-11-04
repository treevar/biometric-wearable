import micropython
from machine import I2C, Pin
import time
import max30102
from bandpass import CascadedPPGFilter
from peakdetector import PPGPeakDetector, HeartRateTracker

micropython.alloc_emergency_exception_buf(128)

DEF_IR_AMP = 63  # [0-255] ~12.5 mA baseline

class SuperMax:
    def __init__(self, sda_pin, scl_pin, int_pin):
        self.i2c = I2C(0, scl=Pin(scl_pin), sda=Pin(sda_pin), freq=400_000)
        devices = self.i2c.scan()
        if max30102.MAX3010X_I2C_ADDRESS not in devices:
            raise RuntimeError(f"MAX30102 ({hex(max30102.MAX3010X_I2C_ADDRESS)}) not responding. Check wiring.")
            
        self.sensor = max30102.MAX30102(i2c=self.i2c)
        self.int_pin = Pin(int_pin, Pin.IN, Pin.PULL_UP)

        self._ref_process_fifo = self._process_fifo

        self._buffers = [
            {
                "bpm": None, "instant_bpm": None, "beat": False, 
                "raw_ibi_ms": None, "ir_raw": 0, "ir_amp": DEF_IR_AMP, 
                "coasting": False, "filtered": 0.0, "skin": False
            },
            {
                "bpm": None, "instant_bpm": None, "beat": False, 
                "raw_ibi_ms": None, "ir_raw": 0, "ir_amp": DEF_IR_AMP, 
                "coasting": False, "filtered": 0.0, "skin": False
            }
        ]
        
        self._write_idx = 0
        self._seq = 0
        self._is_processing = False

    def setup(self, sample_rate=400, sample_avg=8, 
                    min_bpm=40, max_bpm=200, 
                    skin_thresh=30000, 
                    tracker_alpha=0.15, tracker_beta=0.01, 
                    target_raw_low=80000, target_raw_high=100000,
                    auto_recal_ms=3000):
        
        # 1. Reset chip and wait for full hardware power-cycle
        self.sensor.soft_reset()
        time.sleep_ms(50)

        # 2. Force wake-up and configure SpO2 Mode (Red + IR)
        # Register 0x09: Bit 7 = 0 (Wake), Bits [2:0] = 0b011 (SpO2) -> 0x03
        self.sensor.i2c_set_register(0x09, 0x03)
        time.sleep_ms(10)

        # 3. Particle sensing config (0x0A):
        # ADC range 16384 (0x60), Sample Rate 400Hz (0x0C), LED Pulse Width 411us (0x03) -> 0x6F
        self.sensor.i2c_set_register(0x0A, 0x6F)

        # 4. FIFO configuration (0x08):
        # Sample average 8 (0x60), FIFO Rollover Enable (0x10), Almost Full 15 samples (0x0F) -> 0x7F
        self.sensor.i2c_set_register(0x08, 0x7F)

        # 5. Inform n-elia driver of sample frame structure (critical for check())
        self.sensor._active_leds = 2
        self.sensor._multi_led_read_mode = 6  # 3 bytes Red + 3 bytes IR
        self.sensor._pulse_width = 3          # 411us unpacked mask

        # 6. Set LED drive currents
        self.current_ir_amp = DEF_IR_AMP
        self.sensor.i2c_set_register(0x0C, DEF_IR_AMP) # Red LED
        self.sensor.i2c_set_register(0x0D, DEF_IR_AMP) # IR LED

        # 7. Clear FIFO hardware pointers
        self.sensor.clear_fifo()

        # 8. Filter / Tracker setup
        self.sample_freq = sample_rate / sample_avg
        self.sample_period_ms = int(1000 // self.sample_freq)

        self.ppg_filter = CascadedPPGFilter(self.sample_freq, min_bpm, max_bpm)
        self.peak_detector = PPGPeakDetector(self.sample_freq, min_bpm, max_bpm)
        self.tracker = HeartRateTracker(tracker_alpha, tracker_beta, min_bpm, max_bpm)

        self.target_raw_low = target_raw_low
        self.target_raw_high = target_raw_high
        self.skin_threshold = skin_thresh
        self.auto_recal_ms = auto_recal_ms

        self.reset()

        # 9. Attach hardware IRQ on GPIO 4
        self.int_pin.irq(trigger=Pin.IRQ_FALLING, handler=self._on_gpio_irq)

        # 10. Enable A_FULL + DATA_RDY interrupts in 0x02
        self.sensor.i2c_set_register(0x02, 0xC0)

        # 11. Clear interrupt latch to arm the pin
        _ = self.sensor.i2c_read_register(0x00)
        _ = self.sensor.i2c_read_register(0x01)

        # 12. If asserted during setup, prime immediately
        if self.int_pin.value() == 0:
            micropython.schedule(self._ref_process_fifo, 0)

    def _set_ir_amp(self, amp):
        self.current_ir_amp = amp
        self.sensor.i2c_set_register(0x0D, amp)

    def reset(self):
        self.ppg_filter.reset()
        self.peak_detector.reset()
        self.tracker.reset()
        self.skin_present = False
        self.sample_count = 0
        self.last_beat_clock = time.ticks_ms()
        self.warmup_beats_remaining = 3
        self._set_ir_amp(DEF_IR_AMP)

        self._seq += 1
        for buf in self._buffers:
            buf["bpm"] = None
            buf["instant_bpm"] = None
            buf["beat"] = False
            buf["raw_ibi_ms"] = None
            buf["coasting"] = False
            buf["filtered"] = 0.0
            buf["skin"] = False
        self._seq += 1

    def do_agc(self, ir_raw):
        if ir_raw < self.skin_threshold:
            if self.current_ir_amp != DEF_IR_AMP:
                self._set_ir_amp(DEF_IR_AMP)
        elif ir_raw < self.target_raw_low and self.current_ir_amp < 240:
            self._set_ir_amp(self.current_ir_amp + 2)
        elif ir_raw > self.target_raw_high and self.current_ir_amp > 15:
            self._set_ir_amp(self.current_ir_amp - 2)

    def check_skin_present(self, ir_raw, cur_time):
        if ir_raw < self.skin_threshold:
            if self.skin_present:
                self.skin_present = False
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

    def _on_gpio_irq(self, pin):
        if self._is_processing:
            return
        try:
            micropython.schedule(self._ref_process_fifo, 0)
        except RuntimeError:
            pass

    def _process_fifo(self, _):
        self._is_processing = True
        try:
            # Clear latch
            _ = self.sensor.i2c_read_register(0x00)
            self.sensor.check()
            
            sample_count = self.sensor.available()
            if sample_count == 0:
                return

            drain_finish_time = time.ticks_ms()
            batch_start_time = time.ticks_add(
                drain_finish_time, -((sample_count - 1) * self.sample_period_ms)
            )

            read_samples = 0

            while self.sensor.available():
                _ = self.sensor.pop_red_from_storage()
                ir_raw = self.sensor.pop_ir_from_storage()

                current_time = time.ticks_add(
                    batch_start_time, read_samples * self.sample_period_ms
                )
                read_samples += 1
                self.sample_count += 1

                self.do_agc(ir_raw)
                skin_ok = self.check_skin_present(ir_raw, current_time)

                clean_val = 0.0
                beat_detected_this_sample = False
                last_raw_ibi = None

                if skin_ok:
                    self.do_watchdog(current_time)
                    clean_val = self.ppg_filter.process(-ir_raw)
                    is_beat = self.peak_detector.process(clean_val)

                    if is_beat:
                        self.last_beat_clock = current_time

                        if self.warmup_beats_remaining > 0:
                            self.warmup_beats_remaining -= 1
                        elif self.peak_detector.recent_ibis_ms:
                            raw_ibi = self.peak_detector.recent_ibis_ms[-1]
                            if self.peak_detector.min_ibi_ms <= raw_ibi <= self.peak_detector.max_ibi_ms:
                                beat_detected_this_sample = True
                                last_raw_ibi = raw_ibi
                                self.tracker.update(True, current_time, raw_ibi)

                # Publish sample to Seqlock dual-buffer
                self._seq += 1

                target_buf = self._buffers[self._write_idx]
                target_buf["ir_raw"] = ir_raw
                target_buf["filtered"] = clean_val
                target_buf["ir_amp"] = self.current_ir_amp
                target_buf["skin"] = skin_ok
                target_buf["beat"] = beat_detected_this_sample
                target_buf["bpm"] = round(self.tracker.estimated_bpm, 1) if self.tracker.estimated_bpm is not None else None
                target_buf["instant_bpm"] = round(60000.0 / last_raw_ibi, 1) if last_raw_ibi else None
                target_buf["raw_ibi_ms"] = round(last_raw_ibi, 1) if last_raw_ibi else None

                self._write_idx = 1 - self._write_idx
                self._seq += 1

        finally:
            self._is_processing = False
            # If INT line re-asserted while processing, schedule drain immediately
            if self.int_pin.value() == 0:
                try:
                    micropython.schedule(self._ref_process_fifo, 0)
                except RuntimeError:
                    pass

    def get_latest(self):
        while True:
            seq_before = self._seq
            if seq_before & 1:
                continue

            read_idx = 1 - self._write_idx
            result = self._buffers[read_idx]

            seq_after = self._seq
            if seq_before == seq_after:
                return result, seq_after