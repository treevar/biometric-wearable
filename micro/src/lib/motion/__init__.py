import time
import micropython
from machine import Timer

class MotionTracker:
    __slots__ = (
        "imu",
        "period_ms",
        "max_g",
        "noise_floor_g",
        "event_thresh_g",
        "event_cooldown_ms",
        "dyn_g",
        "counts",
        "_sum_g",
        "_samples",
        "_in_motion",
        "_last_evt_ms",
        "_timer",
        "_busy",
        "_ref_sample",
        "_tap_ts",
        "_tap_cooldown_ms"
        "_taps",
        "_tap_jerk_g",
        "_tap_debounce_ms",
        "_prev_dyn"
    )

    def __init__(
        self,
        imu,
        period_ms=50,
        max_g=0.2,
        noise_floor_g=0.03,
        event_thresh_g=0.11,
        event_cooldown_ms=400,
        tap_jerk_g=0.35,
        tap_debounce_ms=120,
        tap_cooldown_ms=150
    ):
        """
        imu:               Initialized MPU6050 instance (with read_accel_abs).
        period_ms:         Sampling interval in ms (50 ms = 20 Hz).
        max_g:             Average dynamic g over the epoch that maps to 1.0.
        noise_floor_g:     Resting accelerometer jitter ignored below this threshold.
        event_thresh_g:    dyn_g threshold to register a discrete movement event.
        event_cooldown_ms: Minimum ms between consecutive counted events.
        """
        self.imu = imu
        self.period_ms = period_ms
        self.max_g = max_g
        self.noise_floor_g = noise_floor_g
        self.event_thresh_g = event_thresh_g
        self.event_cooldown_ms = event_cooldown_ms

        self.dyn_g = 0.0
        self.counts = 0
        self._sum_g = 0.0
        self._samples = 0

        self._in_motion = False
        self._last_evt_ms = time.ticks_add(time.ticks_ms(), -event_cooldown_ms)

        self._timer = None
        self._busy = False
        self._ref_sample = self.sample

        self._tap_ts = 0
        self._last_tap_ts = 0
        self._tap_cooldown_ms = tap_cooldown_ms
        self.taps = 0
        self._tap_jerk_g = tap_jerk_g
        self._tap_debounce_ms = tap_debounce_ms
        self._prev_dyn = 0.0

    def start(self, timer_id=0):
        """Start background polling via hardware timer + micropython.schedule."""
        self.stop()
        self.imu.awaken()
        self._timer = Timer(timer_id)
        self._timer.init(
            period=self.period_ms,
            mode=Timer.PERIODIC,
            callback=self._on_timer,
        )

    def stop(self):
        if self._timer is not None:
            self._timer.deinit()
            self._timer = None
        self.imu.sleep()

    def reset(self):
        self.dyn_g = 0.0
        self.counts = 0
        self._sum_g = 0.0
        self._samples = 0
        self._in_motion = False
        self._last_evt_ms = time.ticks_add(
            time.ticks_ms(), -self.event_cooldown_ms
        )

    def _on_timer(self, _):
        if not self._busy:
            try:
                self._busy = True
                micropython.schedule(self._ref_sample, 0)
            except RuntimeError:
                self._busy = False

    def _detect_tap(self, dyn, now):
        jerk = dyn - self._prev_dyn
        self._prev_dyn = dyn

        if jerk >= self._tap_jerk_g and time.ticks_diff(now, self._tap_ts) >= self._tap_debounce_ms:
            self._tap_ts = now
            return True

        return False

    def sample(self, _=0):
        """Read IMU once and update epoch accumulators."""
        try:
            mag = self.imu.read_accel_abs(g=True)
            dyn = abs(mag - 1.0)
            self.dyn_g = dyn
            now = time.ticks_ms()
            tap = self._detect_tap(dyn, now)
            if(tap):
                dt = time.ticks_diff(now, self._last_tap_ts)
                print("TAP dt=", dt, "taps=", self.taps)
                if(not self.taps or time.ticks_diff(now, self._last_tap_ts) >= self._tap_cooldown_ms):
                    self.taps = 1
                else:
                    self.taps += 1
                self._last_tap_ts = now
            val = dyn - self.noise_floor_g
            if val > 0.0:
                self._sum_g += val
            self._samples += 1

            if dyn >= self.event_thresh_g:
                if not self._in_motion:
                    if (
                        time.ticks_diff(now, self._last_evt_ms)
                        >= self.event_cooldown_ms
                    ):
                        self.counts += 1
                        self._last_evt_ms = now
                    self._in_motion = True
            elif dyn < (self.event_thresh_g * 0.7):
                self._in_motion = False
        except Exception:
            pass
        finally:
            self._busy = False

    @property
    def level(self):
        """Current normalized movement level [0.0, 1.0] for the active epoch."""
        if self._samples == 0:
            return 0.0
        lvl = (self._sum_g / self._samples) / self.max_g
        return 1.0 if lvl > 1.0 else lvl


    def check_taps(self):
        if (
            self.taps
            and time.ticks_diff(time.ticks_ms(), self._last_tap_ts) >= self._tap_cooldown_ms
        ):
            taps = self.taps
            self.taps = 0
            return taps
        return 0

    def pop_epoch(self):
        """Return (level, counts) for the elapsed epoch and reset accumulators."""
        s = self._sum_g
        n = self._samples
        c = self.counts
        self._sum_g = 0.0
        self._samples = 0
        self.counts = 0
        if n == 0:
            return 0.0, c
        lvl = (s / n) / self.max_g
        return (1.0 if lvl > 1.0 else lvl), c