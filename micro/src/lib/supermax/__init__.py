import micropython
from machine import I2C, Pin
import time
import max30102
from bandpass import CascadedPPGFilter
from peakdetector import PPGPeakDetector, HeartRateTracker

# Preallocate buffer for emergency exception formatting in ISR contexts
micropython.alloc_emergency_exception_buf(128)

DEF_IR_AMP = 63  # [0-255] ~12.5 mA baseline


class MaxReading:
    __slots__ = (
        "bpm",
        "instant_bpm",
        "beat",
        "raw_ibi_ms",
        "ir_raw",
        "ir_filtered",
        "ir_amp",
        "coasting",
        "skin"
    )

    def __init__(self,
                 bpm=None, instant_bpm=None, beat=False,
                 raw_ibi_ms=None,
                 ir_raw=0, ir_filtered=0.0, ir_amp=DEF_IR_AMP,
                 coasting=False, skin=False):
        self.bpm = bpm
        self.instant_bpm = instant_bpm
        self.beat = beat
        self.raw_ibi_ms = raw_ibi_ms
        self.ir_raw = ir_raw
        self.ir_filtered = ir_filtered
        self.ir_amp = ir_amp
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

        # Fixed preallocated buffers
        self._last_beat_buffer = MaxReading()
        self._write_buffer = MaxReading()
        self._read_buffer = MaxReading()

        self._seq = 0
        self._is_processing = False
        self._consecutive_rejected_beats = 0

    def setup(self, sample_rate=400, sample_avg=8,
                    min_bpm=40, max_bpm=200,
                    skin_thresh=30000,
                    tracker_alpha=0.15, tracker_beta=0.01,
                    target_raw_low=80000, target_raw_high=100000,
                    auto_recal_ms=3000,
                    fifo_samples=17,
                    max_bpm_jump=30.0,
                    max_consecutive_rejects=3):

        # --- 1. Reset and Idle Staging ---
        self.sensor.soft_reset()
        time.sleep_ms(100)

        self.sensor.shutdown()
        time.sleep_ms(20)

        # --- 2. FIFO & Sample Configuration ---
        self.fifo_samples = fifo_samples
        self.sensor.set_fifo_average(sample_avg)
        self.sensor.enable_fifo_rollover()

        # Inverted watermark register: (32 - target_samples)
        safe_samples = max(17, min(32, fifo_samples))
        self.sensor.set_fifo_almost_full(32 - safe_samples)

        # 400 Hz raw, 215us pulse width
        self.sensor.set_pulse_width(215)
        self.sensor.set_sample_rate(sample_rate)

        # --- 3. Mode & Slot Configuration: IR Only ---
        self.sensor.set_bitmask(
            max30102.MAX30105_MODE_CONFIG,
            max30102.MAX30105_MODE_MASK,
            max30102.MAX30105_MODE_MULTI_LED
        )
        self.sensor.disable_slots()
        self.sensor.enable_slot(1, max30102.SLOT_IR_LED)

        # Drive currents
        self.current_ir_amp = DEF_IR_AMP
        self.sensor.set_pulse_amplitude_red(0x00)
        self.sensor.set_pulse_amplitude_ir(self.current_ir_amp)

        # --- 4. Interrupt Configuration ---
        self.sensor.i2c_set_register(max30102.MAX30105_INT_ENABLE_2, 0x00)
        self.sensor.enable_a_full()

        # --- 5. Zero Pointers & Flush Latches ---
        self.sensor.clear_fifo()
        _ = self.sensor.get_int_1()
        _ = self.sensor.get_int_2()
        time.sleep_ms(10)
        _ = self.sensor.get_int_1()
        _ = self.sensor.get_int_2()

        # --- 6. DSP Pipeline & Internal State ---
        self.sample_freq = sample_rate / sample_avg
        self.sample_period_ms = int(1000 // self.sample_freq)

        self.ppg_filter = CascadedPPGFilter(self.sample_freq, min_bpm, max_bpm)
        self.peak_detector = PPGPeakDetector(self.sample_freq, min_bpm, max_bpm)
        self.tracker = HeartRateTracker(tracker_alpha, tracker_beta, min_bpm, max_bpm)

        self.target_raw_low = target_raw_low
        self.target_raw_high = target_raw_high
        self.skin_threshold = skin_thresh
        self.auto_recal_ms = auto_recal_ms
        self.max_bpm_jump = max_bpm_jump
        self.max_consecutive_rejects = max_consecutive_rejects

        self.reset()

        # --- 7. Attach Hardware IRQ ---
        self.int_pin.irq(trigger=Pin.IRQ_FALLING, handler=self._on_gpio_irq)

        # --- 8. Wake Sensor into Sampling Mode ---
        self.sensor.wakeup()

        if self.int_pin.value() == 0:
            micropython.schedule(self._ref_process_fifo, 0)

    def _set_ir_amp(self, amp):
        self.current_ir_amp = amp
        self.sensor.set_pulse_amplitude_ir(amp)

    def reset(self):
        self.ppg_filter.reset()
        self.peak_detector.reset()
        self.tracker.reset()
        self.skin_present = False
        self.sample_count = 0
        self.last_beat_clock = time.ticks_ms()
        self.warmup_beats_remaining = 3
        self._consecutive_rejected_beats = 0
        self._set_ir_amp(DEF_IR_AMP)

        self._seq += 1
        for buf in (self._last_beat_buffer, self._write_buffer, self._read_buffer):
            buf.bpm = None
            buf.instant_bpm = None
            buf.beat = False
            buf.raw_ibi_ms = None
            buf.ir_raw = 0
            buf.ir_filtered = 0.0
            buf.ir_amp = DEF_IR_AMP
            buf.coasting = False
            buf.skin = False
        self._seq += 1

    def do_agc(self, ir_raw):
        if ir_raw < self.skin_threshold:
            if self.current_ir_amp != DEF_IR_AMP:
                self._set_ir_amp(DEF_IR_AMP)
        elif ir_raw < self.target_raw_low and self.current_ir_amp < 240:
            self._set_ir_amp(self.current_ir_amp + self.fifo_samples // 4)
        elif ir_raw > self.target_raw_high and self.current_ir_amp > 15:
            self._set_ir_amp(self.current_ir_amp - self.fifo_samples // 2)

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
                self._consecutive_rejected_beats = 0
                self.skin_present = True
        return self.skin_present

    def check_delta_change(self, candidate_ibi, current_time):
        accept_beat = True
        if self.tracker.estimated_bpm is not None:
            candidate_bpm = 60000.0 / candidate_ibi
            delta_bpm = abs(candidate_bpm - self.tracker.estimated_bpm)
            if delta_bpm > self.max_bpm_jump:
                self._consecutive_rejected_beats += 1
                # If exceeded breakout threshold, force-accept to re-track
                if self._consecutive_rejected_beats < self.max_consecutive_rejects:
                    accept_beat = False
                else:
                    self._consecutive_rejected_beats = 0
            else:
                self._consecutive_rejected_beats = 0
        if accept_beat:
            self.tracker.update(True, current_time, candidate_ibi)
        return accept_beat
    
    def check_good_beat_and_get_ibi(self, ir_filtered, current_time):
        is_beat = self.peak_detector.process(ir_filtered)

        if is_beat:
            self.last_beat_clock = current_time

            if self.warmup_beats_remaining > 0:
                self.warmup_beats_remaining -= 1
            elif self.peak_detector.recent_ibis_ms:
                candidate_ibi = self.peak_detector.recent_ibis_ms[-1]

                # Basic physiological boundary check (40 - 200 BPM)
                if self.peak_detector.min_ibi_ms <= candidate_ibi <= self.peak_detector.max_ibi_ms:
                    if self.check_delta_change(candidate_ibi, current_time):
                        return candidate_ibi
        return None
                    
    def do_watchdog(self, cur_time):
        if time.ticks_diff(cur_time, self.last_beat_clock) > self.auto_recal_ms:
            self.ppg_filter.reset()
            self.peak_detector.reset()
            self.warmup_beats_remaining = 3
            self._consecutive_rejected_beats = 0
            self.last_beat_clock = cur_time

    def _on_gpio_irq(self, pin):
        if not self._is_processing:
            try:
                micropython.schedule(self._ref_process_fifo, 0)
            except RuntimeError:
                pass

    def _get_sample(self, raw_data, i):
        chunk = raw_data[i * 3 : (i + 1) * 3]
        return self.sensor.fifo_bytes_to_int(chunk)

    def _process_fifo(self, _):
        self._is_processing = True
        try:
            # 1. Snapshot pointers
            wr = ord(self.sensor.get_write_pointer()) & 0x1F
            rd = ord(self.sensor.get_read_pointer()) & 0x1F
            ovf = ord(self.sensor.i2c_read_register(max30102.MAX30105_FIFO_OVERFLOW))

            available_samples = (wr - rd) if wr >= rd else ((wr + 32) - rd)
            if available_samples == 0 and ovf > 0:
                available_samples = 32

            if available_samples == 0:
                return

            # 2. Burst read all FIFO bytes (3 bytes per sample)
            raw_bytes = self.sensor.i2c_read_register(
                max30102.MAX30105_FIFO_DATA, available_samples * 3
            )
            drained_samples = len(raw_bytes) // 3

            drain_finish_time = time.ticks_ms()
            batch_start_time = time.ticks_add(
                drain_finish_time, -((drained_samples - 1) * self.sample_period_ms)
            )

            current_time = batch_start_time
            ir_raw = 0
            ir_filtered = 0.0

            # Reset beat marker for current batch
            self._last_beat_buffer.beat = False

            # 3. Process each sample
            for i in range(drained_samples):
                write_beat = False
                raw_ibi = None

                ir_raw = self._get_sample(raw_bytes, i)

                current_time = time.ticks_add(
                    batch_start_time, i * self.sample_period_ms
                )
                self.sample_count += 1

                skin_ok = self.check_skin_present(ir_raw, current_time)
                ir_filtered = 0.0

                if skin_ok:
                    ir_filtered = self.ppg_filter.process(-ir_raw)
                    raw_ibi = self.check_good_beat_and_get_ibi(ir_filtered, current_time)
                    write_beat = raw_ibi != None

                # Latch validated beat, or fallback to the last sample if no beat in batch
                if write_beat or (i == drained_samples - 1 and not self._last_beat_buffer.beat):
                    buf = self._last_beat_buffer
                    buf.ir_raw = ir_raw
                    buf.ir_filtered = ir_filtered
                    buf.ir_amp = self.current_ir_amp
                    buf.skin = skin_ok
                    buf.beat = write_beat
                    buf.bpm = round(self.tracker.estimated_bpm, 1) if self.tracker.estimated_bpm is not None else None
                    buf.instant_bpm = round(60000.0 / raw_ibi, 1) if raw_ibi else None
                    buf.raw_ibi_ms = round(raw_ibi, 1) if raw_ibi else None
            # Run AGC at the end of the burst
            self.do_agc(ir_raw)
            self.do_watchdog(current_time)

            # 4. Atomic Seqlock update to _write_buffer
            self._seq += 1
            self._write_buffer.copy_from(self._last_beat_buffer)
            self._seq += 1

        finally:
            # 5. Clear status registers to release open-drain FET back to 3.3V
            _ = ord(self.sensor.get_int_1())
            _ = ord(self.sensor.get_int_2())
            self._is_processing = False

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