from machine import I2C, SoftI2C, Pin, RTC
from time import sleep_ms, ticks_add, ticks_diff, ticks_ms, ticks_us
import max30102
from typing import List, Dict


class HeartRateMonitor:
    """A simple heart rate monitor that uses a moving window to smooth the signal and find peaks."""

    def __init__(self, sample_rate=400, window_size=10, smoothing_window=5):
        self.sample_rate = sample_rate
        self.window_size = window_size
        self.smoothing_window = smoothing_window
        self.samples = []
        self.timestamps = []
        self.filtered_samples = []

    def add_sample(self, sample):
        """Add a new sample to the monitor."""
        timestamp = ticks_ms()
        self.samples.append(sample)
        self.timestamps.append(timestamp)

        # # Apply smoothing
        # if len(self.samples) >= self.smoothing_window:
        #     smoothed_sample = (
        #         sum(self.samples[-self.smoothing_window :]) / self.smoothing_window
        #     )
        #     self.filtered_samples.append(smoothed_sample)
        # else:
        #     self.filtered_samples.append(sample)

        # # Maintain the size of samples and timestamps
        # if len(self.samples) > self.window_size:
        #     self.samples.pop(0)
        #     self.timestamps.pop(0)
        #     self.filtered_samples.pop(0)

    def add_timestamp_sample(self, timestamp, sample):
        """Add a new sample to the monitor."""
        self.samples.append(sample)
        self.timestamps.append(timestamp)

        # Apply smoothing
        if len(self.samples) >= self.smoothing_window:
            smoothed_sample = (
                sum(self.samples[-self.smoothing_window :]) / self.smoothing_window
            )
            self.filtered_samples.append(smoothed_sample)
        else:
            self.filtered_samples.append(sample)

        # Maintain the size of samples and timestamps
        if len(self.samples) > self.window_size:
            self.samples.pop(0)
            self.timestamps.pop(0)
            self.filtered_samples.pop(0)

    def find_peaks(self):
        """Find peaks in the filtered samples."""
        peaks = []

        if len(self.filtered_samples) < 3:  # Need at least three samples to find a peak
            return peaks

        # Calculate dynamic threshold based on the min and max of the recent window of filtered samples
        recent_samples = self.filtered_samples[-self.window_size :]
        min_val = min(recent_samples)
        max_val = max(recent_samples)
        threshold = (
            min_val + (max_val - min_val) * 0.5
        )  # 50% between min and max as a threshold

        for i in range(1, len(self.filtered_samples) - 1):
            if (
                self.filtered_samples[i] > threshold
                and self.filtered_samples[i - 1] < self.filtered_samples[i]
                and self.filtered_samples[i] > self.filtered_samples[i + 1]
            ):
                peak_time = self.timestamps[i]
                peaks.append((peak_time, self.filtered_samples[i]))

        return peaks

    def calculate_heart_rate(self):
        """Calculate the heart rate in beats per minute (BPM)."""
        peaks = self.find_peaks()

        if len(peaks) < 2:
            return None  # Not enough peaks to calculate heart rate

        # Calculate the average interval between peaks in milliseconds
        intervals = []
        for i in range(1, len(peaks)):
            interval = ticks_diff(peaks[i][0], peaks[i - 1][0])
            intervals.append(interval)

        average_interval = sum(intervals) / len(intervals)

        # Convert intervals to heart rate in beats per minute (BPM)
        heart_rate = (
            60000 / average_interval
        )  # 60 seconds per minute * 1000 ms per second

        return heart_rate

def sample_ready(event_pin: Pin):
    global compute_frequency
    global sensor
    global t_start
    global samples_n
    global samples

    fifo_bytes = sensor.i2c_read_register(max30102.MAX30105_FIFO_DATA, sensor._multi_led_read_mode)

    # Convert the readings from bytes to integers, depending
    # on the number of active LEDs
    temp_dict = dict()
    temp_dict["time"] = ticks_us()

    if sensor._active_leds > 0:
        temp_dict["red"] = sensor.fifo_bytes_to_int(fifo_bytes[0:3])

    if sensor._active_leds > 1:
        temp_dict["ir"] = sensor.fifo_bytes_to_int(fifo_bytes[3:6])

    if sensor._active_leds > 2:
        temp_dict["green"] = sensor.fifo_bytes_to_int(fifo_bytes[6:9])


def collect_samples(i2c: I2C | SoftI2C, ready_pin: Pin, time_ms):
    # global vars
    global compute_frequency 
    global sensor 
    global t_start
    global samples_n
    global samples
    

    # Initialize interrupt handler when ready_pin changes from HIGH to LOW
    ready_pin.irq(handler=sample_ready, trigger=Pin.IRQ_FALLING)

    # # I2C software instance
    

    # print("init max30102")
    # # Sensor instance
    # sensor = max30102.MAX30102(i2c=i2c)  # An I2C instance is required

    # # Scan I2C bus to ensure that the sensor is connected
    # if sensor.i2c_address not in i2c.scan():
    #     print("Sensor not found.")
    #     return
    # elif not (sensor.check_part_id()):
    #     # Check that the targeted sensor is compatible
    #     print("I2C device ID not corresponding to MAX30102 or MAX30105.")
    #     return
    # else:
    #     print("Sensor connected and recognized.")

    # It's possible to set up the sensor at once with the setup_sensor() method.
    # If no parameters are supplied, the default config is loaded:
    # Led mode: 2 (RED + IR)
    # ADC range: 16384
    # Sample rate: 400 Hz
    # Led power: maximum (50.0mA - Presence detection of ~12 inch)
    # Averaged samples: 8
    # pulse width: 411
    sleep_ms(1)
    print(sensor.get_int_1())
    # avgs = sensor.i2c_read_register(8, 1)
    # print(avgs)
    # avgs_int = int(avgs.hex(), 16)
    # avgs_bit = bin(avgs_int)
    # print(avgs_bit)

    # The readTemperature() method allows to extract the die temperature in °C    
    # print("Reading temperature in °C.", '\n')
    # print(sensor.read_temperature())

    # Select whether to compute the acquisition frequency or not
    compute_frequency = False

    print("Starting data acquisition from RED & IR registers...", '\n')
    sleep_ms(1)

    samples_n = 0  # Number of samples that have been collected
    t_start = ticks_ms()  # Starting time of the acquisition    
    end_tick = ticks_add(t_start, time_ms)

    # light sleep wakeup event setup
    # enable_irq(iqr_state)
    sensor.wakeup()

    while ticks_diff(end_tick, ticks_ms()) > 0:
        sleep_ms(30)
        
            
    sensor.shutdown()

def get_heartrate(interval_ms: int, reps: int):
    global sensor
    i2c = I2C(scl=Pin(7), sda=Pin(6), freq=1000000)
    ready_pin = Pin(2, mode=Pin.IN, pull=Pin.PULL_UP)

    

    sensor = max30102.MAX30102(i2c)

    # Check to see if sensor is wired correctly and is compatible
    if sensor.i2c_address not in i2c.scan():
        print("Sensor not found: check wiring or I2C config")
        print("I2C addresses: ", i2c.scan())
        print(i2c)
        return
    elif not (sensor.check_part_id()):
        # Check that the targeted sensor is compatible
        print("I2C device ID not corresponding to MAX30102 or MAX30105.")
        print("Looking for ", max30102.MAX3010X_EXPECTED_PART_ID, " | Part found: ", sensor.read_part_id())
        return
    else:
        print("Sensor connected and recognized.")

    # Setup Sensor
    sensor.setup_sensor(led_mode=3)

    # Enable data ready interupt pin 
    sensor.enable_data_rdy()
    # Clear power-on interrupt if there
    sensor.get_int_1()

    


