import network
import time
import json
import sys
import asyncio

WIFI_CRED_FILE = "wifi_creds.json"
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

#Start own AP
def startAP(ssid, pswd):
    apInt = network.WLAN(network.AP_IF)
    apInt.config(ssid=ssid, password=pswd)
    apInt.ifconfig(("192.168.1.1", "255.255.255.0", "192.168.1.1", "192.168.1.1"))
    apInt.active(True)

def stopAp():
    network.WLAN(network.AP_IF).active(False)

#Starts connecting to ssid but does not wait
def connectToWifiAsync(ssid: str, paswd: str, timeout: int=10000) -> None:
    staInt = network.WLAN(network.STA_IF)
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
    staInt = network.WLAN(network.STA_IF)
    startTime = time.ticks_ms()
    sys.stdout.write("Connecting to {}...".format(ssid))
    while(not staInt.isconnected() and time.ticks_diff(time.ticks_ms(), startTime) <= timeout):
        sys.stdout.write('.')
        time.sleep_ms(500)
    print()
    return staInt.status()

def disconnectFromWifi():
    network.WLAN(network.STA_IF).disconnect()