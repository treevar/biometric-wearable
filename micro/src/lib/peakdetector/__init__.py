import micropython
import time

class PPGPeakDetector:
    def __init__(self, sampling_rate_hz=50.0, min_bpm=40.0, max_bpm=180.0):
        self.sample_period_ms = 1000.0 / sampling_rate_hz
        self.min_ibi_ms = 60000.0 / max_bpm  # ~333 ms refractory period
        self.max_ibi_ms = 60000.0 / min_bpm  # 1500 ms max gap
        
        self.threshold_decay = 1.0 - (1.2 / sampling_rate_hz)
        self.min_threshold_floor = 3.0
        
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
        
        # Decay threshold toward floor
        self.adaptive_threshold = max(
            self.min_threshold_floor,
            self.adaptive_threshold * self.threshold_decay
        )
        
        peak_detected = False
        
        # Trigger immediately when sample_prev1 is higher than its neighbors AND above threshold
        if (self.sample_prev1 > self.sample_prev2 and 
            self.sample_prev1 > current_val and 
            self.sample_prev1 > self.adaptive_threshold):
            
            peak_time_ms = (self.sample_count - 1) * self.sample_period_ms
            
            if self.last_peak_time_ms is None:
                self.last_peak_time_ms = peak_time_ms
                self.adaptive_threshold = self.sample_prev1 * 0.40
            else:
                ibi_ms = peak_time_ms - self.last_peak_time_ms
                
                if ibi_ms >= self.min_ibi_ms and ibi_ms <= self.max_ibi_ms:
                    self.last_peak_time_ms = peak_time_ms
                    self.adaptive_threshold = self.sample_prev1 * 0.40
                    
                    peak_detected = True
                    self.recent_ibis_ms.append(ibi_ms)
                    if len(self.recent_ibis_ms) > 5:
                        self.recent_ibis_ms.pop(0)
                        
                    mean_ibi = sum(self.recent_ibis_ms) / len(self.recent_ibis_ms)
                    self.current_bpm = 60000.0 / mean_ibi
                else:
                    # Refractory violation -> absorb into threshold
                    self.adaptive_threshold = max(self.adaptive_threshold, self.sample_prev1 * 0.70)

        self.sample_prev2 = self.sample_prev1
        self.sample_prev1 = current_val
        
        return peak_detected

    def pop_epoch_ibis(self):
        """Call every 30 seconds to grab IBIs for ClassicalSleepStager and clear the list."""
        ibis = self.epoch_ibis_ms
        self.epoch_ibis_ms = []
        return ibis

class HeartRateTracker:
    def __init__(self, alpha=0.15, beta=0.01, min_bpm=40, max_bpm=200):
        self.estimated_bpm = None  # No hardcoded value; waits for real beats
        self.alpha = alpha
        self.beta = beta
        self.last_update_ms = None
        self.coasting = False
        self.min_bpm = min_bpm
        self.max_bpm = max_bpm

    def reset(self):
        self.estimated_bpm = None
        self.last_update_ms = None
        self.coasting = False

    def update(self, detected_beat, current_time_ms, raw_peak_ibi_ms=None):
        # 1. State: Uninitialized — wait for the first valid IBI
        if self.estimated_bpm is None:
            if detected_beat and raw_peak_ibi_ms is not None:
                initial_bpm = 60000.0 / raw_peak_ibi_ms
                if self.min_bpm <= initial_bpm <= self.max_bpm:
                    self.estimated_bpm = initial_bpm
                    self.last_update_ms = current_time_ms
                    self.coasting = False
            return self.estimated_bpm

        elapsed_ms = time.ticks_diff(current_time_ms, self.last_update_ms)

        # 2. State: Locked & Tracking
        if detected_beat and raw_peak_ibi_ms is not None:
            measured_bpm = 60000.0 / raw_peak_ibi_ms
            
            # Reject gross outliers before updating state
            if self.min_bpm <= measured_bpm <= self.max_bpm:
                residual = measured_bpm - self.estimated_bpm
                self.estimated_bpm += self.alpha * residual
                self.last_update_ms = current_time_ms
                self.coasting = False
        else:
            # 3. State: Coasting across brief dropouts
            expected_ibi_ms = 60000.0 / self.estimated_bpm
            if elapsed_ms > (expected_ibi_ms * 1.5):
                self.coasting = True

        return self.estimated_bpm