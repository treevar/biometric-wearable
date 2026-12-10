"""Streaming wrist step estimate from elapsed milliseconds and acceleration in g."""
from math import sqrt


class StepCounter:
    def __init__(self):
        self.total_steps = 0
        self._last_time = None
        self._reset_signal()

    def _reset_signal(self):
        self._gravity = None
        self._smooth = 0.0
        self._peak = None
        self._last_peak_time = None
        self._pending = 0
        self._confirmed = False
        self._warmup = 0

    def add_sample(self, timestamp_ms, x_g, y_g, z_g):
        magnitude = sqrt(x_g*x_g + y_g*y_g + z_g*z_g)
        return self.add_sample_mag(timestamp_ms, magnitude)

    def add_sample_mag(self, timestamp_ms, magnitude):
        dt = 0 if self._last_time is None else timestamp_ms - self._last_time
        self._last_time = timestamp_ms
        if dt > 250:
            self._reset_signal()
            dt = 0
        if self._gravity is None:
            self._gravity = magnitude
            return self.total_steps
        self._gravity += dt / (750.0 + dt) * (magnitude - self._gravity)
        self._smooth += dt / (60.0 + dt) * (magnitude - self._gravity - self._smooth)
        self._warmup += dt
        if self._warmup < 1000:
            return self.total_steps
        if self._smooth >= 0.08 and (self._peak is None or self._smooth > self._peak[1]):
            self._peak = (timestamp_ms, self._smooth)
        if self._peak is None or self._smooth > 0.02:
            return self.total_steps
        peak_time = self._peak[0]
        self._peak = None
        if self._last_peak_time is not None:
            interval = peak_time - self._last_peak_time
            if interval < 300:
                return self.total_steps
            if interval > 1500:
                self._pending = 0
                self._confirmed = False
        self._last_peak_time = peak_time
        if self._confirmed:
            self.total_steps += 1
        else:
            self._pending += 1
            if self._pending == 3:
                self.total_steps += self._pending
                self._pending = 0
                self._confirmed = True
        return self.total_steps