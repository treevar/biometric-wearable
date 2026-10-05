import network
import time
import json
import sys
import asyncio
import ubinascii
import random
from micropyserver import MicroPyServer
#Network Related Functions

# Add fn to turn on radio, send data, and shutoff radio
DEF_SSID = "BioWear{}"
WIFI_CRED_FILE = "wifi_creds.json"

apInt = network.WLAN(network.AP_IF)
staInt = network.WLAN(network.STA_IF)

def getSavedWifiCreds() -> tuple[str, str] | None:
    try:
        with open(WIFI_CRED_FILE, "r") as f:
            config = json.load(f)
            return config.get("ssid"), config.get("paswd")
    except (OSError, ValueError):
        # File doesn't exist or is corrupted
        return None

def saveWifiCred(ssid, password):
    config = {
        "ssid": ssid,
        "paswd": password
    }
    with open(WIFI_CRED_FILE, "w") as f:
        json.dump(config, f)
    print("Wi-Fi credentials saved successfully.")

def getMac(interface: int) -> str:
    inter = network.WLAN(interface)
    macBytes = inter.config('mac')
    macStr = ubinascii.hexlify(macBytes).decode()
    return macStr

def getLast4Mac(interface: int) -> str:
    return getMac(interface)[-4:].upper()


def randStr(length=8):
    alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    return ''.join(random.choice(alphabet) for _ in range(length))

#Start own AP
def startAP(ssid: str | None = None, pswd: str | None = None) -> tuple[str, str]:
    if(ssid == None):
        ssid = DEF_SSID.format(getLast4Mac(network.AP_IF))
    if(pswd == None):
        pswd = randStr()
    apInt.config(ssid=ssid, key=pswd, security=network.AUTH_WPA2_WPA3_PSK)
    apInt.ifconfig(("192.168.1.1", "255.255.255.0", "192.168.1.1", "192.168.1.1"))
    apInt.active(True)
    return (ssid, pswd)

def stopAp():
    apInt.active(False)

#Starts connecting to ssid but does not wait
def connectToWifiAsync(ssid: str, paswd: str, timeout: int=10000) -> None:
    #Already connected
    if(staInt.active()):
        staInt.disconnect()
        staInt.active(False)
        time.sleep_ms(100)
    staInt.active(True)
    staInt.connect(ssid, paswd)

#Connects to ssid and blocks until either a connection is made ot timeout is reached
def connectToWifi(ssid: str, paswd: str, timeout: int = 10000) -> int:
    connectToWifiAsync(ssid, paswd)
    startTime = time.ticks_ms()
    sys.stdout.write("Connecting to {}...".format(ssid))
    while(not staInt.isconnected() and time.ticks_diff(time.ticks_ms(), startTime) <= timeout):
        sys.stdout.write('.')
        time.sleep_ms(500)
    print()
    return staInt.status()

def disconnectFromWifi():
    staInt.disconnect()