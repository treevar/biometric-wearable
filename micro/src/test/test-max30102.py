""" BASIC USAGE EXAMPLE
This example shows how to use the MAX30102 sensor to collect data from the RED and IR channels.

The sensor is connected to the I2C bus, and the I2C bus is scanned to ensure that the sensor is connected.
The sensor is also checked to ensure that it is a MAX30102 or MAX30105 sensor.

The sensor is set up with the following parameters:
- Sample rate: 400 Hz
- Averaged samples: 8
- LED brightness: medium
- Pulse width: 411 µs
- Led mode: 2 (RED + IR)

The temperature is read at the beginning of the acquisition.

Then, in a loop the data is printed to the serial port, so that it can be plotted with a Serial Plotter.
Also the real acquisition frequency (i.e. the rate at which samples are collected from the sensor) is computed
and printed to the serial port. It differs from the sample rate, because the sensor processed the data and
averages the samples before putting them into the FIFO queue (by default, 8 samples are averaged).

Author: n-elia
"""

# Some ports need to import 'sleep' from 'time' module
from machine import I2C, Pin, RTC
from time import sleep_ms, ticks_add, ticks_ms, ticks_us, ticks_diff
import max30102
from typing import List, Dict


Record = List[Dict[str, int]]

def sample_ready(event_pin: Pin):
    global compute_frequency
    global sensor
    global t_start
    global samples_n
    global samples
    read_pointer = ord(sensor.get_read_pointer())
    write_pointer = ord(sensor.get_write_pointer())
    # Do we have new data?
    if read_pointer != write_pointer:
        # Calculate the number of readings we need to get from sensor
        number_of_samples = write_pointer - read_pointer
        if number_of_samples < 0:
            number_of_samples += 32
        print("before: ", number_of_samples)
    
    fifo_bytes = sensor.i2c_read_register(max30102.MAX30105_FIFO_DATA, 12)

    read_pointer = ord(sensor.get_read_pointer())
    write_pointer = ord(sensor.get_write_pointer())
        # Calculate the number of readings we need to get from sensor
    number_of_samples = write_pointer - read_pointer
    if number_of_samples < 0:
        number_of_samples += 32
    print("After: ", number_of_samples)
    
    # Convert the readings from bytes to integers, depending
    # on the number of active LEDs
    temp_dict = dict()
    temp_dict["time"] = ticks_ms()
    temp_dict["red"] = sensor.fifo_bytes_to_int(fifo_bytes[0:3])
    
    temp_dict["ir"] = sensor.fifo_bytes_to_int(fifo_bytes[3:6])
    
    temp_dict["green"] = sensor.fifo_bytes_to_int(fifo_bytes[6:9])
    temp_dict["add"] = sensor.fifo_bytes_to_int(fifo_bytes[9:12]) 

    # if number_of_samples > 0:
    #     temp_dict["red"] = sensor.fifo_bytes_to_int(fifo_bytes[0:3])

    # if number_of_samples > 1:
    #     temp_dict["ir"] = sensor.fifo_bytes_to_int(fifo_bytes[3:6])

    # if number_of_samples > 2:
    #     temp_dict["green"] = sensor.fifo_bytes_to_int(fifo_bytes[6:9])

    samples.append(temp_dict)


    # ---------------------------- #
    # Snippet from library example #
    # ---------------------------- #

    # sensor.check()
    
    # # Drain all queued samples from the queue
    # while sensor.available():
    #     # Access the storage FIFO and gather the readings (integers)
    #     time_stamp = ticks_ms()
    #     red_reading = sensor.pop_red_from_storage()
    #     ir_reading = sensor.pop_ir_from_storage()

    #     # Print the acquired data (so that it can be plotted with a Serial Plotter)
    #     print(red_reading, ", ", ir_reading)
    #     reading_count = reading_count + 1

    #     # Compute the real frequency at which we receive data
    #     if compute_frequency:
    #         if ticks_diff(ticks_us(), t_start) >= 999999:
    #             f_HZ = samples_n
    #             samples_n = 0
    #             print("acquisition frequency = ", f_HZ)
    #             t_start = ticks_us()
    #         else:
    #             samples_n = samples_n + 1

def main():
    print("-------------------------------------------------------------------")

    # global vars
    global compute_frequency 
    global sensor 
    global t_start
    global samples_n
    global samples
    

    # Initialize pulse-ox interrupt read pin
    ready_pin = Pin(8, mode=Pin.IN, pull=Pin.PULL_UP)
    # ready_pin.irq(handler=sample_ready, trigger=Pin.IRQ_FALLING)

    # I2C software instance
    print("init i2c")
    i2c = I2C(sda=Pin(6), scl=Pin(7), freq=800000)

    print("init max30102")
    # Sensor instance
    sensor = max30102.MAX30102(i2c=i2c)  # An I2C instance is required

    # Scan I2C bus to ensure that the sensor is connected
    if sensor.i2c_address not in i2c.scan():
        print("Sensor not found.")
        return
    elif not (sensor.check_part_id()):
        print(i2c.readfrom_mem(sensor.i2c_address, 0xFE, 1))
        # Check that the targeted sensor is compatible
        print("I2C device ID not corresponding to MAX30102 or MAX30105.")
        return
    else:
        print("Sensor connected and recognized.")

    # It's possible to set up the sensor at once with the setup_sensor() method.
    # If no parameters are supplied, the default config is loaded:
    # Led mode: 2 (RED + IR)
    # ADC range: 16384
    # Sample rate: 400 Hz
    # Led power: maximum (50.0mA - Presence detection of ~12 inch)
    # Averaged samples: 8
    # pulse width: 411
    print("Setting up sensor with default configuration.", '\n')
    sensor.setup_sensor(led_mode=3)
    sensor.enable_slot(1, max30102.SLOT_RED_LED)
    sensor.enable_slot(2, max30102.SLOT_IR_LED)
    sensor.enable_slot(3, max30102.SLOT_IR_LED)
    sensor.enable_slot(4, max30102.SLOT_IR_LED)
    sensor.set_adc_range(16384)

    # It is also possible to tune the configuration parameters one by one.
    # Set the sample rate to 400: 400 samples/s are collected by the sensor
    sensor.set_sample_rate(50)
    # Set the number of samples to be averaged per each reading
    sensor.set_fifo_average(32)
    # Set LED brightness to a medium value
    sensor.set_active_leds_amplitude(max30102.MAX30105_PULSE_AMP_MEDIUM)
    # Enable data ready interupt pin 
    sensor.enable_data_rdy()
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
    samples: Record = list()
    t_start = ticks_us()  # Starting time of the acquisition    
    end_tick = ticks_add(t_start, 5000000)

    # light sleep wakeup event setup
    # enable_irq(iqr_state)
    sensor.clear_fifo()
    sensor.wakeup()

    while ticks_diff(end_tick, ticks_us()) > 0:
        print(ready_pin.value())
        
        sample_ready(ready_pin)
        sleep_ms(30)
        
            
    sensor.shutdown()
    times = list()
    red_vals = list()
    ir_vals = list()
    
    for target in samples:
        print("time: %d | %d, %d, %d, %d" % (target['time'], target['red'], target['ir'], target['green'], target['add']))
        times.append(target['time'])

    for i in range(0, len(times) - 1):
        print("Diff %d: %d" % (i, times[i+1] - times[i]))


main()