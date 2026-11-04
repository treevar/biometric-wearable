from machine import I2C, Pin
import time
import max30102
from bandpass import CascadedPPGFilter
from peakdetector import PPGPeakDetector, HeartRateTracker

SDA_PIN = 6
SCL_PIN = 7
INT_PIN = 4

MIN_BPM = 40
MAX_BPM = 200

# 1. Hardware I2C Initialization at 100 kHz
i2c = I2C(0, scl=Pin(SCL_PIN), sda=Pin(SDA_PIN), freq=100_000)

devices = i2c.scan()
print("I2C devices found:", [hex(d) for d in devices])

if max30102.MAX3010X_I2C_ADDRESS not in devices:
    raise RuntimeError(f"MAX30102 ({max30102.MAX3010X_I2C_ADDRESS}) not responding. Check wiring.")

# 1. Setup I2C and Active-Low Interrupt Pin (Change GPIO numbers to match your wiring)
int_pin = Pin(INT_PIN, Pin.IN, Pin.PULL_UP)

# 2. Initialize n-elia MAX30102 Driver for Exact 50 Hz IR Acquisition
sensor = max30102.MAX30102(i2c=i2c)

# 3. Enable Hardware Interrupt on MAX30102
sensor.enable_data_rdy()  # Fires INT on every new 50 Hz sample (use enable_a_full() for batch mode)
sensor.get_int_1()        # Clear initial power-ready interrupt latch so INT line goes high

# 4. Initialize 50 Hz Bandpass Filter & Peak Detector
FS = 50.0
ppg_filter = CascadedPPGFilter(FS, MIN_BPM, MAX_BPM)
peak_detector = PPGPeakDetector(FS, MIN_BPM, MAX_BPM)
tracker = HeartRateTracker(0.15, 0.01, MIN_BPM, MAX_BPM)

SKIN_ON_THRESHOLD = 30000  # Raw IR reading threshold when finger/wrist is present
skin_present = False
data_ready = False

# 5. Lightweight Interrupt Handler (Sets flag on falling edge of INT pin)
def _max_irq_handler(pin):
    global data_ready
    data_ready = True

int_pin.irq(trigger=Pin.IRQ_FALLING, handler=_max_irq_handler)

print("MAX30102 initialized at 50 Hz. Waiting for skin contact...")

print("MAX30102 running! Place your finger gently on the sensor...")

last_beat_clock = time.ticks_ms()
AUTO_RESET_TIMEOUT_MS = 3000
warmup_beats_remaining = 3  # Ignore the first 3 peaks after any reset

TARGET_RAW_LOW = 80000   # Lower boundary of sweet spot
TARGET_RAW_HIGH = 100000 # Upper boundary of sweet spot
current_ir_amp = 0x3F    # Start at a moderate default (~25mA)

# led_mode=2 enables Red + IR slots; 400 Hz / 8 sample averaging = 50 Hz output rate
sensor.setup_sensor(
    led_mode=2,
    adc_range=16384,
    sample_rate=400,
    led_power=current_ir_amp,
    sample_avg=8,
    pulse_width=411
)

sensor.set_pulse_amplitude_red(0)

print("MAX30102 with AGC running...")

last_beat_clock = time.ticks_ms()
AUTO_RESET_TIMEOUT_MS = 3000

while True:
    sensor.check()
    sl = sensor.available()
    while sl:
        print(sl)
        _ = sensor.pop_red_from_storage()
        raw_ir = sensor.pop_ir_from_storage()
        sl = sensor.available()
        
        if raw_ir < SKIN_ON_THRESHOLD:
            if skin_present:
                skin_present = False
                print("Finger removed")
            continue
        else:
            if not skin_present:
                ppg_filter.reset()
                peak_detector.reset()
                tracker.reset()
                last_beat_clock = time.ticks_ms()
                skin_present = True
                print("Finger detected! AGC active...")

        # --- AUTOMATIC GAIN CONTROL (AGC) LOGIC ---
        # Adjust LED current dynamically based on raw optical feedback
        if(raw_ir < SKIN_ON_THRESHOLD):
            current_ir_amp = 0x3F
            sensor.set_pulse_amplitude_ir(current_ir_amp)
        elif raw_ir < TARGET_RAW_LOW and current_ir_amp < 240:
            current_ir_amp += 2  # Boost brightness if finger blocks too much light
            sensor.set_pulse_amplitude_ir(current_ir_amp)
        elif raw_ir > TARGET_RAW_HIGH and current_ir_amp > 15:
            current_ir_amp -= 2  # Dim brightness if light is saturating
            sensor.set_pulse_amplitude_ir(current_ir_amp)

        # Watchdog for drifting signal
        current_time = time.ticks_ms()
        if time.ticks_diff(current_time, last_beat_clock) > AUTO_RESET_TIMEOUT_MS:
            print("Signal drifted. Re-locking...")
            ppg_filter.reset()
            peak_detector.reset()
            tracker.reset()
            last_beat_clock = current_time

        # Filter & Peak detection
        clean_val = ppg_filter.process(-raw_ir)
        is_beat = peak_detector.process(clean_val)
        
        raw_ibi = None
        if is_beat:
            last_beat_clock = current_time
            if len(peak_detector.recent_ibis_ms) > 0:
                raw_ibi = peak_detector.recent_ibis_ms[-1]

        # Update tracking filter
        smoothed_bpm = tracker.update(is_beat, current_time, raw_ibi)
        
        if (is_beat and smoothed_bpm):
            #print(f"♥ BPM: {smoothed_bpm:.1f} | IR: {raw_ir} | Current: {current_ir_amp}")
            pass
            
    time.sleep_ms(20)