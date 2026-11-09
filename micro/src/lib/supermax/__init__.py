import micropython
from machine import I2C, Pin
import time
import max30102
from bandpass import CascadedPPGFilter
from peakdetector import PPGPeakDetector, HeartRateTracker

micropython.alloc_emergency_exception_buf(128)

DEF_LED_AMP = 20  # [0-255]
LED_IR = 0
LED_RED = 1

class MaxReading:
    __slots__ = (
        "bpm",
        "instant_bpm",
        "beat",
        "raw_ibi_ms",
        "rr",
        "instant_rr",
        "breath",
        "raw_ibi_breath_ms",
        "ir_raw",
        "red_raw",
        "ir_filtered",
        "rr_filtered",
        "ir_amp",
        "red_amp",
        "coasting",
        "skin",
    )

    def __init__(
        self,
        bpm=None,
        instant_bpm=None,
        beat=False,
        raw_ibi_ms=None,
        rr=None,
        instant_rr=None,
        breath=False,
        raw_ibi_breath_ms=None,
        ir_raw=0,
        red_raw=0,
        ir_filtered=0.0,
        rr_filtered=0.0,
        ir_amp=DEF_LED_AMP,
        red_amp=DEF_LED_AMP,
        coasting=False,
        skin=False,
    ):
        self.bpm = bpm
        self.instant_bpm = instant_bpm
        self.beat = beat
        self.raw_ibi_ms = raw_ibi_ms
        self.rr = rr
        self.instant_rr = instant_rr
        self.breath = breath
        self.raw_ibi_breath_ms = raw_ibi_breath_ms
        self.ir_raw = ir_raw
        self.red_raw = red_raw
        self.ir_filtered = ir_filtered
        self.rr_filtered = rr_filtered
        self.ir_amp = ir_amp
        self.red_amp = red_amp
        self.coasting = coasting
        self.skin = skin

    def copy_from(self, other):
        for slot in self.__slots__:
            setattr(self, slot, getattr(other, slot))


class SuperMax:
    def __init__(self, sda_pin, scl_pin, int_pin):
        self.i2c = I2C(0, scl=Pin(scl_pin), sda=Pin(sda_pin), freq=400_000)
        devices = self.i2c.scan()
        if max30102.MAX3010X_I2C_ADDRESS not in devices:
            raise RuntimeError(
                f"MAX30102 ({hex(max30102.MAX3010X_I2C_ADDRESS)}) not responding. Check wiring."
            )

        self.sensor = max30102.MAX30102(i2c=self.i2c)
        self.int_pin = Pin(int_pin, Pin.IN, Pin.PULL_UP)

        self._ref_process_fifo = self._process_fifo

        self._last_beat_buffer = MaxReading()
        self._write_buffer = MaxReading()
        self._read_buffer = MaxReading()

        self._seq = 0
        self._is_processing = False
        self._consecutive_rejected_beats = 0
        self._consecutive_rejected_breaths = 0

    def setup(self, sample_rate=400, sample_avg=8,
              min_bpm=40, max_bpm=200,
              skin_thresh=30000,
              tracker_alpha=0.3, tracker_beta=0.02,
              target_raw_low=80000, target_raw_high=100000,
              auto_recal_ms=10000,
              auto_recal_rr_ms=30000,
              fifo_samples=16,
              max_bpm_jump=30.0,
              max_rr_jump=8.0,
              max_consecutive_rejects=3,
              min_breaths=6, max_breaths=30):

        # --- 1. Reset and Idle ---
        self.sensor.soft_reset()
        time.sleep_ms(100)
        self.sensor.shutdown()
        time.sleep_ms(20)

        # --- 2. FIFO & Sampling Configuration ---
        self.fifo_samples = fifo_samples
        self.sensor.set_fifo_average(sample_avg)
        self.sensor.enable_fifo_rollover()

        # Watermark register: 0x0F means trigger when 17 samples remain empty (15 full)
        self.sensor.i2c_set_register(max30102.MAX30105_FIFO_CONFIG, 
                                     (0x03 << 5) | (0x01 << 4) | 0x0F)

        self.sensor.set_pulse_width(215)
        self.sensor.set_sample_rate(sample_rate)

        # --- 3. Mode: Native SpO2 (Dual Red + IR) ---
        # 0x02 = HeartRate (IR only), 0x03 = SpO2 (Red + IR)
        self.sensor.set_bitmask(
            max30102.MAX30105_MODE_CONFIG,
            max30102.MAX30105_MODE_MASK,
            max30102.MAX30105_MODE_RED_IR_ONLY
        )

        # Drive currents for both channels (DEF_LED_AMP = 20)
        self._set_led_amp(LED_IR, DEF_LED_AMP)
        self._set_led_amp(LED_RED, DEF_LED_AMP)

        # --- 4. Interrupts & Clear Status ---
        self.sensor.i2c_set_register(max30102.MAX30105_INT_ENABLE_1, 0x80)  # A_FULL_EN
        self.sensor.i2c_set_register(max30102.MAX30105_INT_ENABLE_2, 0x00)

        self.sensor.clear_fifo()
        _ = self.sensor.get_int_1()
        _ = self.sensor.get_int_2()

        # --- 5. DSP Pipeline ---
        self.sample_freq = sample_rate / sample_avg
        self.sample_period_ms = int(1000 // self.sample_freq)

        # IR -> Cardiac (BPM)
        self.ppg_filter = CascadedPPGFilter(
            self.sample_freq, min_bpm, max_bpm, dc_tau_seconds=2.0
        )
        self.peak_detector = PPGPeakDetector(
            sampling_rate_hz=self.sample_freq,
            min_bpm=min_bpm,
            max_bpm=max_bpm,
            decay_time_constant_sec=0.83,
            threshold_fraction=0.40,
            min_threshold_floor=3.0,
            max_threshold_ceiling=5000.0,
            recent_buffer_size=5,
        )
        self.bpm_tracker = HeartRateTracker(
            alpha=tracker_alpha, beta=tracker_beta,
            min_bpm=min_bpm, max_bpm=max_bpm, max_trend=5.0
        )

        # Red -> Respiration (RR)
        # dc_tau_seconds=20.0 prevents baseline removal from erasing the 0.1-0.3 Hz breath wave
        self.rr_filter = CascadedPPGFilter(
            self.sample_freq, min_breaths, max_breaths, dc_tau_seconds=20.0
        )
        # Cardiac detector maintains full fast-response default

        # Respiration detector gets the breath-specific envelope tracking
        self.rr_peak_detector = PPGPeakDetector(
            sampling_rate_hz=self.sample_freq,
            min_bpm=min_breaths,
            max_bpm=max_breaths,
            decay_time_constant_sec=2.5,
            threshold_fraction=0.30,
            min_threshold_floor=2.0,
            max_threshold_ceiling=250.0,
            recent_buffer_size=3,
        )
        self.rr_tracker = HeartRateTracker(
            alpha=0.2, beta=0.01,
            min_bpm=min_breaths, max_bpm=max_breaths, max_trend=0.5
        )

        self.target_raw_low = target_raw_low
        self.target_raw_high = target_raw_high
        self.skin_threshold = skin_thresh
        self.auto_recal_ms = auto_recal_ms
        self.auto_recal_rr_ms = auto_recal_rr_ms
        self.max_bpm_jump = max_bpm_jump
        self.max_rr_jump = max_rr_jump
        self.max_consecutive_rejects = max_consecutive_rejects

        self.skin_present = False
        self.sample_count = 0
        self.last_beat_clock = time.ticks_ms()
        self.last_breath_clock = time.ticks_ms()
        self.warmup_beats_remaining = 2
        self.warmup_breaths_remaining = 1

        self.sensor.wakeup()
        self._set_irq_handler()

    def _set_irq_handler(self):
        self.int_pin.irq(trigger=Pin.IRQ_FALLING, handler=self._on_gpio_irq)
        if self.int_pin.value() == 0:
            micropython.schedule(self._ref_process_fifo, 0)

    def _rm_irq_handler(self):
        self.int_pin.irq(handler=None)

    def _set_led_amp(self, led, amp):
        if(led == LED_IR):
            self.led_amp_ir = amp
            self.sensor.set_pulse_amplitude_ir(amp)
        elif(led == LED_RED):
            self.led_amp_red = amp
            self.sensor.set_pulse_amplitude_red(amp)

    def reset(self):
        self.ppg_filter.reset()
        self.peak_detector.reset()
        self.bpm_tracker.reset()
        self.last_beat_clock = time.ticks_ms()
        self.warmup_beats_remaining = 2
        self._consecutive_rejected_beats = 0

        self.rr_filter.reset()
        self.rr_peak_detector.reset()
        self.rr_tracker.reset()
        self.last_breath_clock = time.ticks_ms()
        self.warmup_breaths_remaining = 1
        self._consecutive_rejected_breaths = 0

        self.skin_present = False
        self.sample_count = 0
        self._set_led_amp(LED_RED, DEF_LED_AMP)
        self._set_led_amp(LED_IR, DEF_LED_AMP)

        self._seq += 1
        for buf in (self._last_beat_buffer, self._write_buffer, self._read_buffer):
            buf.__init__()
        self._seq += 1

    def do_agc(self, led, raw):
        error = 0
        led_amp = self.led_amp_ir if led == LED_IR else self.led_amp_red
        if raw < self.skin_threshold:
            if led_amp != DEF_LED_AMP:
                self._set_led_amp(led, DEF_LED_AMP)
                return
        elif raw < self.target_raw_low and led_amp < 240:
            error = self.target_raw_low - raw
        elif raw > self.target_raw_high and led_amp > 15:
            error = self.target_raw_high - raw
        else:
            return
        new_amp = min(240, max(10, int(led_amp + error * 0.0005)))
        self._set_led_amp(led, new_amp)

    def check_skin_present(self, ir_raw, cur_time):
        if ir_raw < self.skin_threshold:
            if self.skin_present:
                self.skin_present = False
        else:
            if not self.skin_present:
                self.ppg_filter.reset()
                self.peak_detector.reset()
                self.bpm_tracker.reset()
                self.last_beat_clock = cur_time
                self.warmup_beats_remaining = 2
                self._consecutive_rejected_beats = 0

                self.rr_filter.reset()
                self.rr_peak_detector.reset()
                self.rr_tracker.reset()
                self.last_breath_clock = cur_time
                self.warmup_breaths_remaining = 1
                self._consecutive_rejected_breaths = 0

                self.skin_present = True
        return self.skin_present

    def check_delta_change(self, candidate_ibi, current_time):
        accept_beat = True
        if self.bpm_tracker.estimated_bpm is not None:
            candidate_bpm = 60000.0 / candidate_ibi
            delta_bpm = abs(candidate_bpm - self.bpm_tracker.estimated_bpm)
            if delta_bpm > self.max_bpm_jump:
                self._consecutive_rejected_beats += 1
                if self._consecutive_rejected_beats < self.max_consecutive_rejects:
                    accept_beat = False
                else:
                    self._consecutive_rejected_beats = 0
            else:
                self._consecutive_rejected_beats = 0
        if accept_beat:
            self.bpm_tracker.update(True, current_time, candidate_ibi)
        return accept_beat

    def check_good_beat_and_get_ibi(self, ir_filtered, current_time):
        is_beat = self.peak_detector.process(ir_filtered)
        if is_beat:
            self.last_beat_clock = current_time
            if self.warmup_beats_remaining > 0:
                self.warmup_beats_remaining -= 1
                return None
            if self.peak_detector.recent_ibis_ms:
                candidate_ibi = self.peak_detector.recent_ibis_ms[-1]
                if self.peak_detector.min_ibi_ms <= candidate_ibi <= self.peak_detector.max_ibi_ms:
                    if self.check_delta_change(candidate_ibi, current_time):
                        return candidate_ibi
        return None

    def check_rr_delta_change(self, candidate_breath_ibi, current_time):
        accept_breath = True
        if self.rr_tracker.estimated_bpm is not None:
            candidate_rr = 60000.0 / candidate_breath_ibi
            delta_rr = abs(candidate_rr - self.rr_tracker.estimated_bpm)
            if delta_rr > self.max_rr_jump:
                self._consecutive_rejected_breaths += 1
                if self._consecutive_rejected_breaths < self.max_consecutive_rejects:
                    accept_breath = False
                else:
                    self._consecutive_rejected_breaths = 0
            else:
                self._consecutive_rejected_breaths = 0
        if accept_breath:
            self.rr_tracker.update(True, current_time, candidate_breath_ibi)
        return accept_breath

    def check_good_breath_and_get_ibi(self, rr_filtered, current_time):
        is_breath = self.rr_peak_detector.process(rr_filtered)
        if is_breath:
            self.last_breath_clock = current_time
            if self.warmup_breaths_remaining > 0:
                self.warmup_breaths_remaining -= 1
                return None
            if self.rr_peak_detector.recent_ibis_ms:
                candidate_breath_ibi = self.rr_peak_detector.recent_ibis_ms[-1]
                if (self.rr_peak_detector.min_ibi_ms <= candidate_breath_ibi <= self.rr_peak_detector.max_ibi_ms):
                    if self.check_rr_delta_change(candidate_breath_ibi, current_time):
                        return candidate_breath_ibi
        return None

    def do_watchdog(self, cur_time):
        if time.ticks_diff(cur_time, self.last_beat_clock) > self.auto_recal_ms:
            self.peak_detector.reset()
            self.warmup_beats_remaining = 2
            self._consecutive_rejected_beats = 0
            self.last_beat_clock = cur_time

        if time.ticks_diff(cur_time, self.last_breath_clock) > self.auto_recal_rr_ms:
            self.rr_peak_detector.reset()
            self.warmup_breaths_remaining = 1
            self._consecutive_rejected_breaths = 0
            self.last_breath_clock = cur_time

    def _on_gpio_irq(self, pin):
        if not self._is_processing:
            try:
                micropython.schedule(self._ref_process_fifo, 0)
            except RuntimeError:
                pass

    def _get_dual_sample(self, raw_data, i):
        # In Multi-LED (Slot 1: Red, Slot 2: IR), each frame is 6 bytes
        base = i * 6
        red = self.sensor.fifo_bytes_to_int(raw_data[base: base + 3])
        ir = self.sensor.fifo_bytes_to_int(raw_data[base + 3: base + 6])
        return red, ir

    def _process_fifo(self, _):
        self._is_processing = True
        try:
            # 1. Snapshot FIFO pointers and overflow status
            wr = ord(self.sensor.get_write_pointer()) & 0x1F
            rd = ord(self.sensor.get_read_pointer()) & 0x1F
            ovf = ord(self.sensor.i2c_read_register(max30102.MAX30105_FIFO_OVERFLOW))

            available_samples = (wr - rd) if wr >= rd else ((wr + 32) - rd)
            if available_samples == 0 and ovf > 0:
                available_samples = 32

            if available_samples == 0:
                return

            # SpO2 mode: 6 bytes per sample (Red [0:3], IR [3:6])
            raw_bytes = self.sensor.i2c_read_register(
                max30102.MAX30105_FIFO_DATA, available_samples * 6
            )
            if not raw_bytes:
                return

            drained_samples = len(raw_bytes) // 6
            if drained_samples == 0:
                return

            drain_finish_time = time.ticks_ms()
            batch_start_time = time.ticks_add(
                drain_finish_time, -((drained_samples - 1) * self.sample_period_ms)
            )

            current_time = batch_start_time
            ir_raw = 0
            red_raw = 0
            ir_filtered = 0.0
            rr_filtered = 0.0
            skin_ok = False

            # Sticky event latches for this entire FIFO burst
            batch_has_beat = False
            batch_has_breath = False
            latest_ibi = None
            latest_breath_ibi = None

            # 2. Iterate through each sample frame
            for i in range(drained_samples):
                red_raw, ir_raw = self._get_dual_sample(raw_bytes, i)
                current_time = time.ticks_add(batch_start_time, i * self.sample_period_ms)
                self.sample_count += 1

                skin_ok = self.check_skin_present(ir_raw, current_time)
                ir_filtered = 0.0
                rr_filtered = 0.0

                if skin_ok:
                    # IR -> Cardiac Pulse
                    ir_filtered = self.ppg_filter.process(-ir_raw)
                    raw_ibi = self.check_good_beat_and_get_ibi(ir_filtered, current_time)
                    if raw_ibi is not None:
                        batch_has_beat = True
                        latest_ibi = raw_ibi

                    # Red -> Thoracic Pressure / Respiration Modulation
                    rr_filtered = self.rr_filter.process(-red_raw)
                    raw_breath_ibi = self.check_good_breath_and_get_ibi(rr_filtered, current_time)
                    if raw_breath_ibi is not None:
                        batch_has_breath = True
                        latest_breath_ibi = raw_breath_ibi

            # 3. Latch latest batch metrics and events into staging buffer
            buf = self._last_beat_buffer
            buf.ir_raw = ir_raw
            buf.red_raw = red_raw
            buf.ir_filtered = ir_filtered
            buf.rr_filtered = rr_filtered
            buf.ir_amp = self.led_amp_ir
            buf.red_amp = self.led_amp_red
            buf.skin = skin_ok

            # Latch beat state
            buf.beat = batch_has_beat
            if latest_ibi is not None:
                buf.instant_bpm = round(60000.0 / latest_ibi, 1)
                buf.raw_ibi_ms = round(latest_ibi, 1)
            buf.bpm = (
                round(self.bpm_tracker.estimated_bpm, 1)
                if self.bpm_tracker.estimated_bpm is not None
                else None
            )

            # Latch breath state
            buf.breath = batch_has_breath
            if latest_breath_ibi is not None:
                buf.instant_rr = round(60000.0 / latest_breath_ibi, 1)
                buf.raw_ibi_breath_ms = round(latest_breath_ibi, 1)
            buf.rr = (
                round(self.rr_tracker.estimated_bpm, 1)
                if self.rr_tracker.estimated_bpm is not None
                else None
            )

            # Housekeeping
            self.do_agc(LED_IR, ir_raw)
            self.do_agc(LED_RED, red_raw)
            self.do_watchdog(current_time)

            # 4. Atomic seqlock transfer to reader buffer
            self._seq += 1
            self._write_buffer.copy_from(self._last_beat_buffer)
            self._seq += 1

        finally:
            # 5. Clear interrupt status registers to unlatch open-drain INT pin
            _ = ord(self.sensor.get_int_1())
            _ = ord(self.sensor.get_int_2())
            self._is_processing = False

            # Check if new samples accumulated while processing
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

            self._read_buffer.copy_from(self._write_buffer)

            seq_after = self._seq
            if seq_before == seq_after:
                return self._read_buffer, seq_after