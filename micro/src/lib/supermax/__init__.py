import micropython
import time
from machine import I2C, Pin
import max30102
from bandpass import CascadedPPGFilter
from peakdetector import HeartRateTracker, PPGPeakDetector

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
        "ir_raw",
        "ir_filtered",
        "ir_amp",
        "coasting",
        "skin",
        "motion",
        "dyn_g",
    )

    def __init__(
        self,
        bpm=None,
        instant_bpm=None,
        beat=False,
        raw_ibi_ms=None,
        ir_raw=0,
        ir_filtered=0.0,
        ir_amp=DEF_LED_AMP,
        coasting=False,
        skin=False,
        motion=False,
        dyn_g=0.0,
    ):
        self.bpm = bpm
        self.instant_bpm = instant_bpm
        self.beat = beat
        self.raw_ibi_ms = raw_ibi_ms
        self.ir_raw = ir_raw
        self.ir_filtered = ir_filtered
        self.ir_amp = ir_amp
        self.coasting = coasting
        self.skin = skin
        self.motion = motion
        self.dyn_g = dyn_g

    def copy_from(self, other):
        for slot in self.__slots__:
            setattr(self, slot, getattr(other, slot))

    def deepcopy(self):
        return MaxReading(self.bpm, self.instant_bpm, self.beat, self.raw_ibi_ms, self.ir_raw, self.ir_filtered, self.ir_amp, self.coasting, self.skin, self.motion, self.dyn_g)

    def __str__(self):
        return {"bpm":self.bpm, 
                "instant_bpm":self.instant_bpm, 
                "is_beat":self.beat, 
                "raw_ibi_ms":self.raw_ibi_ms, 
                "ir_raw":self.ir_raw, 
                "ir_filtered":self.ir_filtered,
                "ir_amp":self.ir_amp,
                "is_coasting":self.coasting,
                "is_contact_skin":self.skin
                }

    def get_values(self):
        return {"bpm":self.bpm, 
                "instant_bpm":self.instant_bpm, 
                "is_beat":self.beat, 
                "raw_ibi_ms":self.raw_ibi_ms, 
                "ir_raw":self.ir_raw, 
                "ir_filtered":self.ir_filtered,
                "ir_amp":self.ir_amp,
                "is_coasting":self.coasting,
                "is_contact_skin":self.skin
                }
    


class SuperMax:

    def __init__(self, sda_pin, scl_pin, int_pin, imu=None, i2c=None):
        if i2c is not None:
            self.i2c = i2c
        else:
            self.i2c = I2C(0, scl=Pin(scl_pin), sda=Pin(sda_pin), freq=400_000)

        devices = self.i2c.scan()
        if max30102.MAX3010X_I2C_ADDRESS not in devices:
            raise RuntimeError(
                f"MAX30102 ({hex(max30102.MAX3010X_I2C_ADDRESS)}) not responding. Check wiring."
            )

        self.sensor = max30102.MAX30102(i2c=self.i2c)
        self.int_pin = Pin(int_pin, Pin.IN, Pin.PULL_UP)
        self.imu = imu
        self.is_setup = False

        self._ref_process_fifo = self._process_fifo

        self._last_beat_buffer = MaxReading()
        self._write_buffer = MaxReading()
        self._read_buffer = MaxReading()

        self._seq = 0
        self._is_processing = False
        self._consecutive_rejected_beats = 0
        self._agc_done = False

    def setup(
        self,
        sample_rate=400,
        sample_avg=8,
        min_bpm=40,
        max_bpm=200,
        skin_thresh=30000,
        tracker_alpha=0.3,
        tracker_beta=0.02,
        target_raw_low=80000,
        target_raw_high=100000,
        auto_recal_ms=10000,
        fifo_samples=16,
        max_bpm_jump=30.0,
        max_consecutive_rejects=3,
        motion_thresh_g=0.11,
        motion_holdoff_ms=400,
        max_optical_slew=1500,
    ):
        self.sensor.soft_reset()
        time.sleep_ms(50)
        self.sensor.shutdown()
        time.sleep_ms(20)

        self.fifo_samples = fifo_samples
        self.sensor.set_fifo_average(sample_avg)
        self.sensor.enable_fifo_rollover()

        self.sensor.i2c_set_register(
            max30102.MAX30105_FIFO_CONFIG, (0x03 << 5) | (0x01 << 4) | 0x0F
        )

        self.sensor.set_pulse_width(215)
        self.sensor.set_sample_rate(sample_rate)

        self.sensor.set_bitmask(
            max30102.MAX30105_MODE_CONFIG,
            max30102.MAX30105_MODE_MASK,
            max30102.MAX30105_MODE_RED_IR_ONLY,
        )

        self._set_led_amp(LED_IR, DEF_LED_AMP)
        self.sensor.set_pulse_amplitude_red(0)

        self.sensor.enable_a_full()
        self.sensor.disable_die_temp_rdy()

        self.sensor.clear_fifo()
        _ = self.sensor.get_int_1()
        _ = self.sensor.get_int_2()

        self.sample_freq = sample_rate / sample_avg
        self.sample_period_ms = int(1000 // self.sample_freq)

        self.ppg_filter = CascadedPPGFilter(
            self.sample_freq, min_bpm, max_bpm, dc_tau_seconds=0.8
        )
        self.peak_detector = PPGPeakDetector(
            sampling_rate_hz=self.sample_freq,
            min_bpm=min_bpm,
            max_bpm=max_bpm,
            decay_time_constant_sec=0.75,
            threshold_fraction=0.35,
            min_threshold_floor=2.5,
            max_threshold_ceiling=5000.0,
            recent_buffer_size=5,
        )
        self.bpm_tracker = HeartRateTracker(
            alpha=tracker_alpha,
            beta=tracker_beta,
            min_bpm=min_bpm,
            max_bpm=max_bpm,
            max_trend=5.0,
        )

        self.target_raw_low = target_raw_low
        self.target_raw_high = target_raw_high
        self.skin_threshold = skin_thresh
        self.auto_recal_ms = auto_recal_ms
        self.max_bpm_jump = max_bpm_jump
        self.max_consecutive_rejects = max_consecutive_rejects

        # Motion Rejection State
        self.motion_thresh_g = motion_thresh_g
        self.motion_holdoff_ms = motion_holdoff_ms
        self.max_optical_slew = max_optical_slew
        self._motion_until_ms = time.ticks_add(time.ticks_ms(), -1000)
        self._prev_clamped_ir = None
        self._last_dyn_g = 0.0

        self.skin_present = False
        self.sample_count = 0
        self.last_beat_clock = time.ticks_ms()
        self.warmup_beats_remaining = 0

        self.is_setup = True

        self.wakeup()

    def _set_irq_handler(self):
        self.int_pin.irq(trigger=Pin.IRQ_FALLING, handler=self._on_gpio_irq)
        if self.int_pin.value() == 0:
            micropython.schedule(self._ref_process_fifo, 0)

    def _rm_irq_handler(self):
        self.int_pin.irq(handler=None)

    def _set_led_amp(self, led, amp):
        if led == LED_IR:
            self.led_amp_ir = amp
            self.sensor.set_pulse_amplitude_ir(amp)
        elif led == LED_RED:
            self.led_amp_red = amp
            self.sensor.set_pulse_amplitude_red(amp)

    def reset(self):
        self.ppg_filter.reset()
        self.peak_detector.reset()
        self.bpm_tracker.reset()
        self.last_beat_clock = time.ticks_ms()
        self.warmup_beats_remaining = 0
        self._consecutive_rejected_beats = 0
        self._prev_clamped_ir = None

        self.skin_present = False
        self.sample_count = 0
        self._set_led_amp(LED_IR, DEF_LED_AMP)

        self._seq += 1
        for buf in (
            self._last_beat_buffer,
            self._write_buffer,
            self._read_buffer,
        ):
            buf.__init__()
        self._seq += 1

    def attach_imu(self, motion_tracker, motion_thresh_g=0.11, motion_holdoff_ms=1500):
        """Attach a MotionTracker instance (reads cached dyn_g, no I2C)."""
        self.imu = motion_tracker
        self.motion_thresh_g = motion_thresh_g
        self.motion_holdoff_ms = motion_holdoff_ms

    def _poll_imu(self, now_ms):
        """Check cached dynamic g from MotionTracker and update motion holdoff."""
        if self.imu is None:
            return False

        dyn_g = self.imu.dyn_g
        self._last_dyn_g = dyn_g

        if dyn_g > self.motion_thresh_g:
            self._motion_until_ms = time.ticks_add(
                now_ms, self.motion_holdoff_ms
            )

        return time.ticks_diff(self._motion_until_ms, now_ms) > 0

    def do_agc(self, led, raw):
        if(self._agc_done and raw < self.target_raw_high):
            return
        led_amp = self.led_amp_ir
        if raw < self.skin_threshold:
            if led_amp != DEF_LED_AMP:
                self._set_led_amp(led, DEF_LED_AMP)
            return

        #if raw < (self.target_raw_low - 30000) and led_amp < 180:
        #    new_amp = min(240, led_amp + 15)
        #    self._set_led_amp(led, new_amp)
        #    return

        error = 0
        if raw < self.target_raw_low and led_amp < 240:
            error = self.target_raw_low - raw
        elif raw > self.target_raw_high and led_amp > 15:
            error = self.target_raw_high - raw
        else:
            self._agc_done = True
            return

        new_amp = min(240, max(10, int(led_amp + error * 0.0005)))
        self._set_led_amp(led, new_amp)
        self.warmup_beats_remaining = 2

    def check_skin_present(self, ir_raw, cur_time):
        ir_raw = abs(ir_raw)
        if ir_raw < self.skin_threshold:
            if self.skin_present:
                self.skin_present = False
                self._prev_clamped_ir = None
                self._agc_done = False
        else:
            if not self.skin_present:
                self.ppg_filter.reset()
                self.peak_detector.reset()
                self.bpm_tracker.reset()
                self.last_beat_clock = cur_time
                self.warmup_beats_remaining = 3
                self._consecutive_rejected_beats = 0
                self.skin_present = True
                self._prev_clamped_ir = ir_raw

        return self.skin_present

    def check_delta_change(self, candidate_ibi, current_time):
        accept_beat = True
        if self.bpm_tracker.estimated_bpm is not None:
            candidate_bpm = 60000.0 / candidate_ibi
            delta_bpm = abs(candidate_bpm - self.bpm_tracker.estimated_bpm)
            if delta_bpm > self.max_bpm_jump:
                self._consecutive_rejected_beats += 1
                if (
                    self._consecutive_rejected_beats
                    < self.max_consecutive_rejects
                ):
                    accept_beat = False
                else:
                    self._consecutive_rejected_beats = 0
            else:
                self._consecutive_rejected_beats = 0

        if accept_beat:
            self.bpm_tracker.update(True, current_time, candidate_ibi)
        return accept_beat

    def check_good_beat_and_get_ibi(
        self, ir_filtered, current_time, is_moving
    ):
        if is_moving:
            self.bpm_tracker.update(False, current_time, None)
            return None

        is_beat = self.peak_detector.process(ir_filtered)
        if is_beat:
            self.last_beat_clock = current_time
            if self.warmup_beats_remaining > 0:
                self.warmup_beats_remaining -= 1
                return None
            if self.peak_detector.recent_ibis_ms:
                candidate_ibi = self.peak_detector.recent_ibis_ms[-1]
                if (
                    self.peak_detector.min_ibi_ms
                    <= candidate_ibi
                    <= self.peak_detector.max_ibi_ms
                ):
                    if self.check_delta_change(candidate_ibi, current_time):
                        return candidate_ibi
        return None

    def do_watchdog(self, cur_time):
        if time.ticks_diff(cur_time, self.last_beat_clock) > self.auto_recal_ms:
            self.peak_detector.reset()
            self.warmup_beats_remaining = 0
            self._consecutive_rejected_beats = 0
            self.last_beat_clock = cur_time

    def _on_gpio_irq(self, pin):
        if not self._is_processing:
            try:
                #print(time.ticks_ms())
                micropython.schedule(self._ref_process_fifo, 0)
            except RuntimeError:
                pass

    def _get_dual_sample(self, raw_data, i):
        base = i * 6
        ir = self.sensor.fifo_bytes_to_int(raw_data[base + 3 : base + 6])
        return ir

    def _ir_is_in_good_range(self, ir_raw):
        return ir_raw > self.target_raw_low and ir_raw < self.target_raw_high

    def _process_fifo(self, _):
        try:
            wr = ord(self.sensor.get_write_pointer()) & 0x1F
            rd = ord(self.sensor.get_read_pointer()) & 0x1F
            ovf = ord(
                self.sensor.i2c_read_register(max30102.MAX30105_FIFO_OVERFLOW)
            )

            available_samples = (wr - rd) if wr >= rd else ((wr + 32) - rd)
            if available_samples == 0 and ovf > 0:
                available_samples = 32

            if available_samples == 0:
                return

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
                drain_finish_time,
                -((drained_samples - 1) * self.sample_period_ms),
            )

            is_moving = self._poll_imu(drain_finish_time)

            ir_raw = 0
            ir_filtered = 0.0
            skin_ok = False
            batch_has_beat = False
            latest_ibi = None
            current_time = False

            for i in range(drained_samples):
                ir_raw = self._get_dual_sample(raw_bytes, i)
                current_time = time.ticks_add(
                    batch_start_time, i * self.sample_period_ms
                )

                skin_ok = self.check_skin_present(ir_raw, current_time)
                # Skip reading if its not in good range, agc still needs to process it
                if(not self._ir_is_in_good_range(ir_raw)):
                    self._prev_clamped_ir = None
                    continue
                self.sample_count += 1
                if skin_ok:
                    inv_ir = -ir_raw
                    if self._prev_clamped_ir is None:
                        self._prev_clamped_ir = inv_ir
                    else:
                        delta = inv_ir - self._prev_clamped_ir
                        limit = (
                            self.max_optical_slew * 0.25
                            if is_moving
                            else self.max_optical_slew
                        )
                        if delta > limit:
                            inv_ir = self._prev_clamped_ir + limit
                        elif delta < -limit:
                            inv_ir = self._prev_clamped_ir - limit
                        self._prev_clamped_ir = inv_ir
                    ir_filtered = self.ppg_filter.process(inv_ir)
                    raw_ibi = self.check_good_beat_and_get_ibi(
                        ir_filtered, current_time, is_moving
                    )
                    if raw_ibi is not None:
                        batch_has_beat = True
                        latest_ibi = raw_ibi

            buf = self._last_beat_buffer
            buf.ir_raw = ir_raw
            buf.ir_filtered = ir_filtered
            buf.ir_amp = self.led_amp_ir
            buf.skin = skin_ok
            buf.motion = is_moving
            buf.coasting = is_moving and (
                self.bpm_tracker.estimated_bpm is not None
            )
            buf.dyn_g = round(self._last_dyn_g, 3)

            buf.beat = batch_has_beat
            if latest_ibi is not None:
                buf.instant_bpm = round(60000.0 / latest_ibi, 1)
                buf.raw_ibi_ms = round(latest_ibi, 1)
                self._prev_clamped_ir = -ir_raw

            buf.bpm = (
                round(self.bpm_tracker.estimated_bpm, 1)
                if self.bpm_tracker.estimated_bpm is not None
                else None
            )

            if not is_moving:
                self.do_agc(LED_IR, ir_raw)
            else:
                self.last_beat_clock = current_time

            self.do_watchdog(current_time)

            self._seq += 1
            self._write_buffer.copy_from(self._last_beat_buffer)
            self._seq += 1

        finally:    
            _ = ord(self.sensor.get_int_1())
            _ = ord(self.sensor.get_int_2())
            self._is_processing = False
            self._clear_int()
            
    def _clear_int(self):
        if self.int_pin.value() == 0:
            try:
                self._is_processing = True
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

    def wakeup(self):
        self.sensor.get_int_1() # Clearing interrupt register
        self._set_irq_handler()
        self.sensor.wakeup()

    def shutdown(self):
        self._set_led_amp(LED_IR, 0)
        self._set_led_amp(LED_RED, 0)
        self.sensor.shutdown()