import network
import time
import json
import sys
import asyncio
import ubinascii
from util import randStr
from micropyserver import MicroPyServer
#Network Related Functions

# Add fn to turn on radio, send data, and shutoff radio
DEF_SSID = "BioWear{}"
WIFI_CRED_FILE = "wifi_creds.json"

apInt = network.WLAN(network.AP_IF)
staInt = network.WLAN(network.STA_IF)

ALLOWED_ENCODINGS = ("ascii", "utf-8")
# Decodes a URL encoded string
# default allowed non printables are Tab, LF, CR
def urlDecode(url: str, maxLength: int = 512, outEncoding:str = "ascii", allowedNonPrintables: "tuple[int, ...] | None" = (9, 10, 13)) -> str:
    if(not url): # Empty str
        return ""
    if(outEncoding not in ALLOWED_ENCODINGS):
        raise ValueError(f"Unsupported encoding type, allowed are {ALLOWED_ENCODINGS}")
    if(len(url) > maxLength):
        raise ValueError(f"Data exceeded the maximum length of {maxLength}")
    
    length = len(url)
    data = bytearray()
    i = 0

    maxVal = 255 if outEncoding == "utf-8" else 127
    
    while(i < length):
        char = url[i]
        
        if(char == '%'):
            try:
                byteVal = int(url[i+1:i+3], 16)
                i += 3
            except (ValueError, IndexError):
                raise ValueError(f"Malformed encoding at index {i}")
        else:
            if char == '+':
                byteVal = 32  # Space
            else:
                byteVal = ord(char)
            i += 1

        # 32 is first printable ascii char (' ')
        if((31 < byteVal <= maxVal) or (allowedNonPrintables and byteVal in allowedNonPrintables)): # Valid printable ascii chars
            data.append(byteVal)
        else: # Invalid data
            raise ValueError(f"Disallowed byteVal ({byteVal}) encountered around index {i-1}")
    try:        
        return data.decode(outEncoding)
    except (UnicodeError, ValueError) as e:
        raise ValueError(f"Error decoding final string as {outEncoding}: {e}")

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

#Start own AP
def startAP(ssid: str | None = None, pswd: str | None = None, timeout_ms:int = 5000) -> tuple[str, str]:
    if(ssid == None):
        ssid = DEF_SSID.format(getLast4Mac(network.AP_IF))
    if(pswd == None):
        pswd = randStr()
    apInt.active(True)
    apInt.config(ssid=ssid, key=pswd, security=network.AUTH_WPA2_WPA3_PSK)
    apInt.ifconfig(("192.168.1.1", "255.255.255.0", "192.168.1.1", "192.168.1.1"))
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

def stopSta():
    if staInt.active():
        if staInt.isconnected():
            try:
                staInt.disconnect()
            except OSError:
                pass
        staInt.active(False)