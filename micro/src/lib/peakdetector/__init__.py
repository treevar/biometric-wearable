import micropython
import time


import micropython
import time

class PPGPeakDetector:
    def __init__(
        self,
        sampling_rate_hz=50.0,
        min_bpm=40.0,
        max_bpm=180.0,
        decay_time_constant_sec=0.83,  # Defaults to 1.2 Hz decay for cardiac
        threshold_fraction=0.40,
        min_threshold_floor=3.0,
        max_threshold_ceiling=5000.0,  # Unclamped for cardiac dynamic range
        recent_buffer_size=5,
    ):
        self.sample_period_ms = 1000.0 / sampling_rate_hz
        self.min_ibi_ms = 60000.0 / max_bpm   # e.g. 2000 ms @ 30 BrPM
        self.max_ibi_ms = 60000.0 / min_bpm   # e.g. 10000 ms @ 6 BrPM

        # Exponential decay factor: threshold *= exp(-dt / tau)
        # At 50 Hz and tau = 2.5s: 1.0 - (1.0 / (50 * 2.5)) = 0.992
        self.threshold_decay = 1.0 - (1.0 / (sampling_rate_hz * decay_time_constant_sec))
        self.min_threshold_floor = min_threshold_floor
        self.max_threshold_ceiling = max_threshold_ceiling
        self.threshold_fraction = threshold_fraction
        self.recent_buffer_size = recent_buffer_size

        self.reset()

    def reset(self):
        self.sample_prev2 = 0.0
        self.sample_prev1 = 0.0
        self.sample_count = 0
        self.adaptive_threshold = self.min_threshold_floor
        self.last_peak_time_ms = None
        self.recent_ibis_ms = []
        self.epoch_ibis_ms = []
        self.current_bpm = 0.0

    @micropython.native
    def process(self, filtered_sample):
        self.sample_count += 1
        current_val = float(filtered_sample)

        # Decay threshold steadily toward floor
        self.adaptive_threshold = max(
            self.min_threshold_floor,
            self.adaptive_threshold * self.threshold_decay
        )

        peak_detected = False

        # Local maximum above threshold
        if (self.sample_prev1 > self.sample_prev2 and 
            self.sample_prev1 > current_val and 
            self.sample_prev1 > self.adaptive_threshold):

            peak_time_ms = (self.sample_count - 1) * self.sample_period_ms

            if self.last_peak_time_ms is None:
                self.last_peak_time_ms = peak_time_ms
                new_thr = self.sample_prev1 * self.threshold_fraction
                self.adaptive_threshold = min(self.max_threshold_ceiling, max(self.min_threshold_floor, new_thr))
            else:
                ibi_ms = peak_time_ms - self.last_peak_time_ms

                if self.min_ibi_ms <= ibi_ms <= self.max_ibi_ms:
                    self.last_peak_time_ms = peak_time_ms
                    new_thr = self.sample_prev1 * self.threshold_fraction
                    self.adaptive_threshold = min(self.max_threshold_ceiling, max(self.min_threshold_floor, new_thr))

                    peak_detected = True
                    self.recent_ibis_ms.append(ibi_ms)
                    if len(self.recent_ibis_ms) > self.recent_buffer_size:
                        self.recent_ibis_ms.pop(0)

                    self.epoch_ibis_ms.append(ibi_ms)
                    mean_ibi = sum(self.recent_ibis_ms) / len(self.recent_ibis_ms)
                    self.current_bpm = 60000.0 / mean_ibi
                else:
                    # Refractory violation: damp slightly without pegging to extreme heights
                    refr_thr = self.sample_prev1 * 0.50
                    self.adaptive_threshold = min(self.max_threshold_ceiling, max(self.adaptive_threshold, refr_thr))

        self.sample_prev2 = self.sample_prev1
        self.sample_prev1 = current_val

        return peak_detected

    def pop_epoch_ibis(self):
        ibis = self.epoch_ibis_ms
        self.epoch_ibis_ms = []
        return ibis


class HeartRateTracker:
    def __init__(self, alpha=0.15, beta=0.01, min_bpm=40, max_bpm=200, max_trend=5.0):
        self.estimated_bpm = None
        self.trend_bpm_per_sec = 0.0
        self.alpha = alpha
        self.beta = beta
        self.max_trend = max_trend
        self.last_update_ms = None
        self.coasting = False
        self.min_bpm = min_bpm
        self.max_bpm = max_bpm

    def reset(self):
        self.estimated_bpm = None
        self.trend_bpm_per_sec = 0.0
        self.last_update_ms = None
        self.coasting = False

    def update(self, detected_beat, current_time_ms, raw_peak_ibi_ms=None):
        if self.estimated_bpm is None:
            if detected_beat and raw_peak_ibi_ms is not None:
                initial_bpm = 60000.0 / raw_peak_ibi_ms
                if self.min_bpm <= initial_bpm <= self.max_bpm:
                    self.estimated_bpm = initial_bpm
                    self.trend_bpm_per_sec = 0.0
                    self.last_update_ms = current_time_ms
                    self.coasting = False
            return self.estimated_bpm

        elapsed_ms = time.ticks_diff(current_time_ms, self.last_update_ms)
        dt = elapsed_ms / 1000.0

        if dt <= 0.0:
            return self.estimated_bpm

        if detected_beat and raw_peak_ibi_ms is not None:
            measured_bpm = 60000.0 / raw_peak_ibi_ms

            if self.min_bpm <= measured_bpm <= self.max_bpm:
                predicted_bpm = self.estimated_bpm + (self.trend_bpm_per_sec * dt)
                residual = measured_bpm - predicted_bpm

                self.estimated_bpm = predicted_bpm + (self.alpha * residual)
                self.trend_bpm_per_sec += (self.beta / dt) * residual

                if self.trend_bpm_per_sec > self.max_trend:
                    self.trend_bpm_per_sec = self.max_trend
                elif self.trend_bpm_per_sec < -self.max_trend:
                    self.trend_bpm_per_sec = -self.max_trend

                if self.estimated_bpm > self.max_bpm:
                    self.estimated_bpm = float(self.max_bpm)
                elif self.estimated_bpm < self.min_bpm:
                    self.estimated_bpm = float(self.min_bpm)

                self.last_update_ms = current_time_ms
                self.coasting = False
        else:
            expected_ibi_ms = 60000.0 / self.estimated_bpm
            if elapsed_ms > (expected_ibi_ms * 1.5):
                self.coasting = True
                self.trend_bpm_per_sec *= 0.95

        return self.estimated_bpm