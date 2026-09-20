# This file runs after boot.py
from machine import Pin
import time

print("main.py")

builtInLED = Pin(2, Pin.OUT)
while True:
    builtInLED.on()
    time.sleep(1)
    builtInLED.off()
    time.sleep(1)