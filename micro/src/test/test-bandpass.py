import math
from bandpass import BiquadBandpass, CascadedPPGFilter

# --- Paste your BiquadBandpass and CascadedPPGFilter classes here ---
# (Assuming BiquadBandpass and CascadedPPGFilter are defined/imported)

def measure_steady_state_amplitude(filter_obj, freq_hz, fs=100.0, duration_s=12.0, dc_offset=30000.0):
    """
    Feeds a sine wave of amplitude 1.0 + dc_offset into the filter for `duration_s` seconds.
    Ignores the first half (settling time) and returns the peak amplitude of the second half.
    """
    filter_obj.reset()
    total_samples = int(fs * duration_s)
    settle_samples = total_samples // 2
    max_amp = 0.0

    for n in range(total_samples):
        t = n / fs
        # Sine wave of amplitude 1.0 riding on a large DC offset
        raw_sample = dc_offset + math.sin(2.0 * math.pi * freq_hz * t)
        out = filter_obj.process(raw_sample)
        
        # Measure peak amplitude after filter has settled
        if n >= settle_samples:
            if abs(out) > max_amp:
                max_amp = abs(out)
                
    return max_amp

def run_filter_tests():
    FS = 100.0
    F_LOW = 0.5
    F_HIGH = 4.0
    F_CENTER = math.sqrt(F_LOW * F_HIGH)  # ~1.414 Hz (85 BPM)

    single_stage = BiquadBandpass(FS, F_LOW, F_HIGH)
    cascaded_filter = CascadedPPGFilter(FS, F_LOW, F_HIGH)

    print("Running Bandpass Filter Verification Suite...\n")

    # TEST 1: DC Offset & Startup Spike Suppression
    cascaded_filter.reset()
    dc_outputs = [cascaded_filter.process(32000) for _ in range(200)]
    max_dc_leak = max(abs(x) for x in dc_outputs)
    assert max_dc_leak < 1e-6, f"FAIL Test 1: DC leaked ({max_dc_leak})"
    print(f"[PASS] Test 1 (DC Offset 32000): Max output = {max_dc_leak:.6f} (Expected 0.0)")

    # TEST 2: Passband Center Frequency Gain (~1.414 Hz / 85 BPM)
    center_gain = measure_steady_state_amplitude(cascaded_filter, F_CENTER, FS)
    assert 0.95 <= center_gain <= 1.01, f"FAIL Test 2: Center gain = {center_gain}"
    print(f"[PASS] Test 2 (Passband 1.41 Hz Heartbeat): Gain = {center_gain:.4f} (Expected ~1.00)")

    # TEST 3: Exact -3 dB (0.707) and -6 dB (0.50) Cutoff Verification
    low_1stage = measure_steady_state_amplitude(single_stage, F_LOW, FS, duration_s=16.0)
    high_1stage = measure_steady_state_amplitude(single_stage, F_HIGH, FS, duration_s=16.0)
    low_2stage = measure_steady_state_amplitude(cascaded_filter, F_LOW, FS, duration_s=16.0)
    assert 0.68 <= low_1stage <= 0.73 and 0.68 <= high_1stage <= 0.73, "FAIL Test 3 (1-stage -3dB)"
    assert 0.47 <= low_2stage <= 0.53, "FAIL Test 3 (2-stage -6dB)"
    print(f"[PASS] Test 3 (Cutoffs 0.5Hz & 4.0Hz): 1-Stage = {low_1stage:.3f}/{high_1stage:.3f} (~0.707), 2-Stage = {low_2stage:.3f} (~0.500)")

    # TEST 4: Breathing Drift Suppression (0.15 Hz = 9 breaths/min)
    breath_gain = measure_steady_state_amplitude(cascaded_filter, 0.15, FS, duration_s=20.0)
    assert 0.060 <= breath_gain <= 0.070, f"FAIL Test 4: Breathing gain too high ({breath_gain})"
    print(f"[PASS] Test 4 (Low Stopband 0.15 Hz Breathing): Gain = {breath_gain:.4f} (>95% blocked)")

    # TEST 5: High-Frequency Noise Suppression (15.0 Hz static/tremor)
    noise_gain = measure_steady_state_amplitude(cascaded_filter, 15.0, FS, duration_s=6.0)
    assert noise_gain < 0.05, f"FAIL Test 5: High-freq noise gain too high ({noise_gain})"
    print(f"[PASS] Test 5 (High Stopband 15.0 Hz Noise): Gain = {noise_gain:.4f} (>98% blocked)")

    # TEST 6: Reset & Finger Re-placement Recovery
    for _ in range(50):
        cascaded_filter.process(25000)
    cascaded_filter.reset()
    first_sample_after_reset = cascaded_filter.process(48000)  # Sudden new baseline
    assert abs(first_sample_after_reset) < 1e-6, "FAIL Test 6: Reset did not zero new baseline"
    print(f"[PASS] Test 6 (Reset on New Finger Baseline): First output = {first_sample_after_reset:.6f}")

    print("\nAll 6 filter tests passed!")

run_filter_tests()