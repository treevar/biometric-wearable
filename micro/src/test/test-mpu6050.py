from machine import Pin, I2C, RTC
from mpu6050 import MPU6050
from time import sleep_ms, ticks_ms, ticks_add, ticks_diff

i2c = I2C(scl=Pin(7), sda=Pin(6), freq=600000)

motion = MPU6050(i2c=i2c)

# # Rough temperature
# temp = motion.read_temperature()   # read the device temperature [degC]
# print("Temperature: " + str(temp) + "°C")


start_time = ticks_ms()
end_time = ticks_add(start_time, 10000)
while ticks_diff(end_time, ticks_ms()) > 0:
    
    # Accelerometer data
    time_stamp = ticks_diff(ticks_ms(), start_time)
    accel = motion.read_accel_data() # read the accelerometer [ms^-2]
    # gyro = motion.read_gyro_data() # read the gyro [degs/s]
    # aX = accel["x"]
    # aY = accel["y"]
    # aZ = accel["z"]
    
    # # Gyroscope Data
    # gX = gyro["x"]
    # gY = gyro["y"]
    # gZ = gyro["z"]
    # print("[", time_stamp, "]: dx:", accel["x"], 
    #       " dy:", accel["y"], " dz:", accel["z"], 
    #       " | gx:", gyro["x"]," gy:", gyro["y"], 
    #       " gz:", gyro["z"])
    print("[", time_stamp, "]: dx:", accel["x"], " dy:", accel["y"], " dz:", accel["z"])
    

    # # G-Force
    # gforce = motion.read_accel_abs(g=True) # read the absolute acceleration magnitude
    # print("G-Force: ", gforce)
    
    sleep_ms(10)