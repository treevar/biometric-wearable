from machine import Pin, I2C, RTC
import mpu6050 as mpu
from time import sleep_ms, ticks_ms, ticks_add, ticks_diff

i2c = I2C(scl=Pin(7), sda=Pin(6), freq=800000)

sensor = mpu.MPU6050(i2c=i2c)
sensor.enable_accel_only_mode()
sensor.data_ready_int_enable()
sensor.set_accel_only_clk_source(mpu._PWR_MGMT_1_CLK_SELECT_INTERNAL_OSC)

print("Reg 30: ", sensor.read_register_formatted(30))
print("Reg 107: ", sensor.read_register_formatted(107))
print("Reg 108: ", sensor.read_register_formatted(108))
try:
    open("accel_data.csv", "x")
except OSError as e:
    if e.errno == 17:
        print("data file already exists")
    else:
        raise e

accel_data_file = open("accel_data.csv", "w")
accel_data_file.write("time ms, dx, dy, dz\n")
sleep_ms(100)
sensor.awaken()
# while not sensor.is_data_ready():
#     print("Waiting...")
#     sleep_ms(10)
# accel = sensor.read_accel_data()
# print("dx:", accel["x"], " dy:", accel["y"], " dz:", accel["z"])



# # Rough temperature
# temp = motion.read_temperature()   # read the device temperature [degC]
# print("Temperature: " + str(temp) + "°C")

# print("time_ms, x, y, z")
checks = 0
readings = 0
start_time = ticks_ms()
end_time = ticks_add(start_time, 60000)
while ticks_diff(end_time, ticks_ms()) > 0:
    
    
    if sensor.is_data_ready():
        time_stamp = ticks_diff(ticks_ms(), start_time)
        accel = sensor.read_accel_data() # read the accelerometer [ms^-2]
        # gyro = motion.read_gyro_data() # read the gyro [degs/s]

        # # Accelerometer data
        # aX = accel["x"]
        # aY = accel["y"]
        # aZ = accel["z"]
        # data.append("[%d]: dx: %f dy: %f dz: %f" % (time_stamp, accel["x"], accel["y"], accel["z"]))
        accel_data_file.write("%d, %f, %f, %f\n" % (time_stamp, accel["x"], accel["y"], accel["z"]))

        # print(time_stamp, ", ", accel["x"], ", ", accel["y"], ", ", accel["z"])
        
        # # Gyroscope Data
        # gX = gyro["x"]
        # gY = gyro["y"]
        # gZ = gyro["z"]
        # print("[", time_stamp, "]: dx:", accel["x"], 
        #       " dy:", accel["y"], " dz:", accel["z"], 
        #       " | gx:", gyro["x"]," gy:", gyro["y"], 
        #       " gz:", gyro["z"])
        readings = readings + 1

    checks = checks + 1

    # # G-Force
    # gforce = motion.read_accel_abs(g=True) # read the absolute acceleration magnitude
    # print("G-Force: ", gforce)
    
    # sleep_ms(10)

sensor.sleep()
accel_data_file.close()
# accel_data_file = open("accel_data.csv")
# print(accel_data_file.read())

print("checks: ", checks)
print("readings: ", readings)
print("Hz: ", readings / 60)
