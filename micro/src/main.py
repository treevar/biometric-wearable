# This file runs after boot.py
from machine import Pin, SoftI2C
import time
from mpu6050 import MPU6050
from lib.max30102 import MAX30102

i2c = SoftI2C(scl=Pin(21), sda=Pin(22), freq=400000)
ppgSense = MAX30102(i2c)
try:
    mpuSense = MPU6050(i2c)
except Exception as e:
    print(e)
print("Scanning i2c bus...")
i2cScan = i2c.scan()

if(ppgSense.i2c_address not in i2cScan):
    print("MAX30102 not found, check wiring")
else:
    print("MAX30102 found at address: 0x{:02X}".format(ppgSense.i2c_address))
#if(mpuSense.addr not in i2cScan):
#    print("MPU6050 not found, check wiring")

print("main.py")

builtInLED = Pin(2, Pin.OUT)
while True:
    builtInLED.on()
    time.sleep(1)
    builtInLED.off()
    time.sleep(1)