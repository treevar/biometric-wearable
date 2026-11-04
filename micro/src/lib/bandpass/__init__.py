import math
import micropython

class BiquadBandpass:
    def __init__(self, sampling_rate_hz=100.0, low_cutoff_bpm=40, high_cutoff_bpm=200):
        # 1. Warp cutoff frequencies from analog Hz to digital radians
        warped_low_freq = math.tan(math.pi * (low_cutoff_bpm / 60) / sampling_rate_hz)
        warped_high_freq = math.tan(math.pi * (high_cutoff_bpm / 60) / sampling_rate_hz)
        
        passband_bandwidth = warped_high_freq - warped_low_freq
        center_freq_squared = warped_low_freq * warped_high_freq
        normalization_factor = 1.0 / (1.0 + passband_bandwidth + center_freq_squared)
        
        # 2. Feedforward Input Gains (High-Pass Action: subtracts sample 2 steps ago from current)
        self.input_gain_current = passband_bandwidth * normalization_factor      # was b0
        self.input_gain_prev1 = 0.0                                              # was b1
        self.input_gain_prev2 = -self.input_gain_current                         # was b2
        
        # 3. Feedback Output Weights (Low-Pass Action: adds momentum/smoothing from past outputs)
        self.feedback_weight_prev1 = 2.0 * (center_freq_squared - 1.0) * normalization_factor          # was a1
        self.feedback_weight_prev2 = (1.0 - passband_bandwidth + center_freq_squared) * normalization_factor # was a2
        
        self.reset()

    def reset(self):
        # Rolling memory registers (stores history of 1 step ago and 2 steps ago)
        self.delay_state_1 = 0.0  # was z1
        self.delay_state_2 = 0.0  # was z2
        self.initial_dc_offset = None

    @micropython.native
    def process(self, raw_sensor_reading):
        # Lock onto the very first sensor reading to strip out the huge baseline DC offset
        if self.initial_dc_offset is None:
            self.initial_dc_offset = float(raw_sensor_reading)
        
        centered_input = float(raw_sensor_reading) - self.initial_dc_offset
        
        # Compute current filtered output using current sample + memory from 1 step ago
        filtered_output = (self.input_gain_current * centered_input) + self.delay_state_1
        
        # Update 1-step-ago memory (combines 1-step input, 1-step feedback, and 2-step memory)
        self.delay_state_1 = (
            (self.input_gain_prev1 * centered_input)
            - (self.feedback_weight_prev1 * filtered_output)
            + self.delay_state_2
        )
        
        # Update 2-steps-ago memory (combines 2-step input subtraction and 2-step feedback damping)
        self.delay_state_2 = (
            (self.input_gain_prev2 * centered_input)
            - (self.feedback_weight_prev2 * filtered_output)
        )
        
        return filtered_output


class CascadedPPGFilter:
    """
    Passes the signal through two bandpass stages in series for a steeper 4th-order cutoff.
    """
    def __init__(self, sampling_rate_hz=100.0, low_cutoff_bpm=40, high_cutoff_bpm=200):
        self.first_stage = BiquadBandpass(sampling_rate_hz, low_cutoff_bpm, high_cutoff_bpm)
        self.second_stage = BiquadBandpass(sampling_rate_hz, low_cutoff_bpm, high_cutoff_bpm)

    def reset(self):
        self.first_stage.reset()
        self.second_stage.reset()

    @micropython.native
    def process(self, raw_sensor_reading):
        first_stage_output = self.first_stage.process(raw_sensor_reading)
        
        # Second stage receives already-centered data, so its DC offset is 0.0
        if self.second_stage.initial_dc_offset is None:
            self.second_stage.initial_dc_offset = 0.0
            
        return self.second_stage.process(first_stage_output)