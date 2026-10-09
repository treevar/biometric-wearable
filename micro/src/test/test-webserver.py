from machine import Pin, SoftI2C
import net
import network
from webserver import WebServer
from config import Config, netCfg, genCfg
import time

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

while(1):
    time.sleep_ms(100)
#netCfg = net.getSavedWifiCreds()
#if(netCfg != None):
#    conStat = net.connectToWifi(netCfg[0], netCfg[1])
#    if(conStat == network.STAT_GOT_IP):
#        print("Connected with ip: ", network.WLAN(network.STA_IF).ipconfig("addr4"))
#    else:
#        print("Failed with status {}".format(conStat))
