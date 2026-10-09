# This just imports all of the external libs to make sure that
# they were properly uploaded to the new ESP32c3s
print("Making sure libs were installed properly...")

from machine import Pin, SoftI2C
import time
from mpu6050 import MPU6050
from max30102 import MAX30102
import net
import network
from webserver import WebServer
import config

print("Done")
