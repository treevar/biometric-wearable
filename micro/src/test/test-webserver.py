from machine import Pin, SoftI2C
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
