from machine import Pin, SoftI2C
import net
import network
from webserver import WebServer
from config import Config, netCfg, genCfg
import time
import ntptime

wifiConnected = False

net.initNetCfg(pswd="12345678")

if(netCfg.get("ssid") != None): # try connecting to saved wifi creds
    conStat = net.connectToWifi(netCfg.get("ssid"), netCfg.get("pswd", ""))
    if(conStat == network.STAT_GOT_IP):
        print("Connected with ip: ", network.WLAN(network.STA_IF).ipconfig("addr4"))
        wifiConnected = True
    else:
        print(f"Failed with status {conStat}")

if(not wifiConnected): #Start own AP and webserver if not connected to wifi
    apCreds = net.startAP()
    print(f"Started AP with ssid: '{apCreds[0]}', pswd: '{apCreds[1]}'")
    server = WebServer()
    server.start()
    print("Started Server")

while(not net.staInt.isconnected()): #Wait for connection to wifi
    time.sleep_ms(100)

ntptime.settime()

while(True):
    time.sleep_ms(1000)

#Send data to server
