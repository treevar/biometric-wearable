from machine import Pin, I2C, RTC
from mpu6050 import MPU6050
from time import sleep_ms, ticks_ms, ticks_add, ticks_diff

i2c = I2C(scl=Pin(7), sda=Pin(6), freq=600000)

motion = MPU6050(i2c=i2c)

# # Rough temperature
# temp = motion.read_temperature()   # read the device temperature [degC]
# print("Temperature: " + str(temp) + "°C")



end_time = ticks_add(ticks_ms(), 10000)
while ticks_diff(end_time, ticks_ms()) > 0:
    
    # Accelerometer data
    accel = motion.read_accel_data() # read the accelerometer [ms^-2]
    aX = accel["x"]
    aY = accel["y"]
    aZ = accel["z"]
    print("dx:" + str(aX) + " dy:" + str(aY) + " dz:" + str(aZ))
    
    # Gyroscope Data
    gyro = motion.read_gyro_data()   # read the gyro [deg/s]
    gX = gyro["x"]
    gY = gyro["y"]
    gZ = gyro["z"]
    print("gx:" + str(gX) + " gy:" + str(gY) + " gz:" + str(gZ))
    

    # G-Force
    gforce = motion.read_accel_abs(g=True) # read the absolute acceleration magnitude
    print("G-Force: " + str(gforce))
    
    sleep_ms(100)