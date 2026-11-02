from machine import I2C, Pin
import time
from max30102 import MAX30102, MAX30105_PULSE_AMP_MEDIUM, MAX3010X_I2C_ADDRESS
from bandpass import CascadedPPGFilter
from peakdetector import PPGPeakDetector

SDA_PIN = 6
SCL_PIN = 7

# 1. Hardware I2C Initialization at 100 kHz
i2c = I2C(0, scl=Pin(SCL_PIN), sda=Pin(SDA_PIN), freq=100_000)

devices = i2c.scan()
print("I2C devices found:", [hex(d) for d in devices])

if MAX3010X_I2C_ADDRESS not in devices:
    raise RuntimeError(f"MAX30102 ({MAX3010X_I2C_ADDRESS}) not responding. Check wiring.")

def write_reg(reg, val, addr=MAX3010X_I2C_ADDRESS):
    i2c.writeto_mem(addr, reg, bytes([val]))
def setup_sensor():
    print("Resetting max30102 (bypassing soft_reset)...")

    # Clear FIFO pointers
    write_reg(0x04, 0x00)  # FIFO_WR_PTR
    write_reg(0x05, 0x00)  # OVF_COUNTER
    write_reg(0x06, 0x00)  # FIFO_RD_PTR

    # Clear initial interrupt flag
    i2c.readfrom_mem(MAX3010X_I2C_ADDRESS, 0x00, 2)

setup_sensor()
# (Paste or import CascadedPPGFilter and PPGPeakDetector here)

# 1. Setup I2C and Active-Low Interrupt Pin (Change GPIO numbers to match your wiring)
int_pin = Pin(4, Pin.IN, Pin.PULL_UP)

# 2. Initialize n-elia MAX30102 Driver for Exact 50 Hz IR Acquisition
sensor = MAX30102(i2c=i2c)

# led_mode=2 enables Red + IR slots; 400 Hz / 8 sample averaging = 50 Hz output rate
sensor.setup_sensor(
    led_mode=3,
    adc_range=16384,
    sample_rate=400,
    led_power=MAX30105_PULSE_AMP_MEDIUM,
    sample_avg=8,
    pulse_width=411
)

# 3. Enable Hardware Interrupt on MAX30102
sensor.enable_data_rdy()  # Fires INT on every new 50 Hz sample (use enable_a_full() for batch mode)
sensor.get_int_1()        # Clear initial power-ready interrupt latch so INT line goes high

# 4. Initialize 50 Hz Bandpass Filter & Peak Detector
FS = 50.0
ppg_filter = CascadedPPGFilter(sampling_rate_hz=FS, low_cutoff_hz=0.5, high_cutoff_hz=4.0)
peak_detector = PPGPeakDetector(sampling_rate_hz=FS)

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

while True:
    sensor.check()
    
    while sensor.available():
        _ = sensor.pop_red_from_storage()
        raw_ir = sensor.pop_ir_from_storage()
        
        if raw_ir < SKIN_ON_THRESHOLD:
            if skin_present:
                skin_present = False
                print("Finger removed")
            continue
        else:
            if not skin_present:
                ppg_filter.reset()
                peak_detector.reset()
                warmup_beats_remaining = 3  # Reset warm-up filter guard
                last_beat_clock = time.ticks_ms()
                skin_present = True
                print("Finger detected! Stabilizing...")

        # 3-second auto-reset watchdog if signal drifts
        if time.ticks_diff(time.ticks_ms(), last_beat_clock) > AUTO_RESET_TIMEOUT_MS:
            print("Signal drifted. Re-stabilizing...")
            ppg_filter.reset()
            peak_detector.reset()
            warmup_beats_remaining = 3
            last_beat_clock = time.ticks_ms()

        # Process through filter & peak detector
        clean_val = ppg_filter.process(-raw_ir)
        is_beat = peak_detector.process(clean_val)
        
        if is_beat:
            # Always update the watchdog clock on any detected peak
            last_beat_clock = time.ticks_ms()
            
            # Discard the first few transient peaks after a reset
            if warmup_beats_remaining > 0:
                warmup_beats_remaining -= 1
                continue
                
            bpm = peak_detector.current_bpm
            ibi = peak_detector.recent_ibis_ms[-1]
            
            if 40 <= bpm <= 170:
                print(f"♥ Beat!  -->  BPM: {bpm:.1f}  |  IBI: {ibi:.0f} ms")
            
    time.sleep_ms(2)