from machine import Pin, I2C, RTC
from mpu6050 import MPU6050
from time import sleep_ms, gmtime

i2c = I2C(scl=Pin(7), sda=Pin(6))

motion = MPU6050(i2c=i2c)
rtc = RTC()
rtc.init((2026, 10, 7, 4, 26, 0, 0, 0))
start_time = rtc.datetime()
while rtc.datetime()[6] < start_time[6] + 10:
    
    # Accelerometer data
    accel = motion.read_accel_data() # read the accelerometer [ms^-2]
    aX = accel["x"]
    aY = accel["y"]
    aZ = accel["z"]
    print("x:" + str(aX) + " y:" + str(aY) + " z:" + str(aZ))
    
    # Gyroscope Data
#     gyro = motion.read_gyro_data()   # read the gyro [deg/s]
#     gX = gyro["x"]
#     gY = gyro["y"]
#     gZ = gyro["z"]
#     print("x:" + str(gX) + " y:" + str(gY) + " z:" + str(gZ))
    
    # Rough temperature
#     temp = motion.read_temperature()   # read the device temperature [degC]
#     print("Temperature: " + str(temp) + "°C")

    # G-Force
#     gforce = motion.read_accel_abs(g=True) # read the absolute acceleration magnitude
#     print("G-Force: " + str(gforce))
    
    sleep_ms(100)