# This file runs after boot.py
from machine import Pin, SoftI2C
import time
from mpu6050 import MPU6050
from lib.max30102 import MAX30102
import net
import network
from webserver import WebServer
from config import Config, wifiCfg, genCfg

wifiConnected = False

if(wifiCfg.get("ssid") != None): # try connecting to saved wifi creds
    conStat = net.connectToWifi(wifiCfg.get("ssid"), wifiCfg.get("pswd", ""))
    if(conStat == network.STAT_GOT_IP):
        print("Connected with ip: ", network.WLAN(network.STA_IF).ipconfig("addr4"))
        wifiConnected = True
    else:
        print("Failed with status {}".format(conStat))

if(not wifiConnected): #Start own AP and webserver if not connected to wifi
    apCreds = net.startAP(pswd="12345678")
    print("Started AP with ssid: '{}', paswd: '{}'".format(apCreds[0], apCreds[1]))
    server = WebServer()
    server.start()
    print("Started Server")


#wifiCfg = net.getSavedWifiCreds()
#if(wifiCfg != None):
#    conStat = net.connectToWifi(wifiCfg[0], wifiCfg[1])
#    if(conStat == network.STAT_GOT_IP):
#        print("Connected with ip: ", network.WLAN(network.STA_IF).ipconfig("addr4"))
#    else:
#        print("Failed with status {}".format(conStat))


i2c = SoftI2C(scl=Pin(5), sda=Pin(4), freq=400000)
ppgSense = MAX30102(i2c)
mpuSense = None
try:
    mpuSense = MPU6050(i2c)
except Exception as e:
    print(e)
print("Scanning i2c bus...")
i2cScan = i2c.scan()

ppgFound = False

if(ppgSense.i2c_address not in i2cScan):
    print("MAX30102 not found, check wiring")
else:
    print("MAX30102 found at address: 0x{:02X}".format(ppgSense.i2c_address))
    ppgFound = True
print("main.py")

while True:
    if(ppgFound):
        print("PPG IR: {}".format(ppgSense.get_ir()))
    if(mpuSense != None):
        print("MPU: {}".format(mpuSense.read_accel_abs()))
    time.sleep(1)