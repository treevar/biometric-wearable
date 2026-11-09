import math
import micropython


class BiquadBandpass:
    __slots__ = (
        "input_gain_current",     # b0
        "input_gain_prev1",       # b1
        "input_gain_prev2",       # b2
        "feedback_weight_prev1",  # a1
        "feedback_weight_prev2",  # a2
        "delay_state_1",          # z1
        "delay_state_2",          # z2
    )

    def __init__(self, sampling_rate_hz=50.0, low_cutoff_bpm=40.0, high_cutoff_bpm=200.0):
        f_low = low_cutoff_bpm / 60.0
        f_high = high_cutoff_bpm / 60.0

        nyquist = sampling_rate_hz * 0.5
        f_high = min(f_high, nyquist - 0.5)
        f_low = max(0.01, f_low)

        # Standard constant 0 dB peak gain bandpass
        center_frequency_hz = math.sqrt(f_low * f_high)
        angular_center_freq = 2.0 * math.pi * center_frequency_hz / sampling_rate_hz
        q = center_frequency_hz / (f_high - f_low)

        sin_w0 = math.sin(angular_center_freq)
        cos_w0 = math.cos(angular_center_freq)
        alpha = sin_w0 / (2.0 * q)

        normalization_factor = 1.0 + alpha

        self.input_gain_current = alpha / normalization_factor
        self.input_gain_prev1 = 0.0
        self.input_gain_prev2 = -alpha / normalization_factor

        self.feedback_weight_prev1 = (-2.0 * cos_w0) / normalization_factor
        self.feedback_weight_prev2 = (1.0 - alpha) / normalization_factor

        self.reset()

    def reset(self):
        self.delay_state_1 = 0.0
        self.delay_state_2 = 0.0

    @micropython.native
    def process(self, x):
        input_sample = float(x)

        filtered_output = (self.input_gain_current * input_sample) + self.delay_state_1

        self.delay_state_1 = (
            (self.input_gain_prev1 * input_sample)
            - (self.feedback_weight_prev1 * filtered_output)
            + self.delay_state_2
        )

        self.delay_state_2 = (
            (self.input_gain_prev2 * input_sample)
            - (self.feedback_weight_prev2 * filtered_output)
        )

        return filtered_output


class CascadedPPGFilter:
    __slots__ = ("stage1", "stage2", "dc_estimate", "dc_tracking_alpha")

    def __init__(self, sampling_rate_hz=50.0, low_cutoff_bpm=40.0, high_cutoff_bpm=200.0, dc_tau_seconds=2.0):
        self.stage1 = BiquadBandpass(sampling_rate_hz, low_cutoff_bpm, high_cutoff_bpm)
        self.stage2 = BiquadBandpass(sampling_rate_hz, low_cutoff_bpm, high_cutoff_bpm)

        # Tau defines the high-pass leak. For RR, tau MUST be ~15-20s so breaths aren't zeroed out.
        self.dc_tracking_alpha = 1.0 - math.exp(-1.0 / (sampling_rate_hz * dc_tau_seconds))
        self.reset()

    def reset(self):
        self.stage1.reset()
        self.stage2.reset()
        self.dc_estimate = None

    @micropython.native
    def process(self, raw_reading):
        current_sample = float(raw_reading)

        if self.dc_estimate is None:
            self.dc_estimate = current_sample

        self.dc_estimate += self.dc_tracking_alpha * (current_sample - self.dc_estimate)
        ac_coupled_signal = current_sample - self.dc_estimate

        stage1_output = self.stage1.process(ac_coupled_signal)
        return self.stage2.process(stage1_output)