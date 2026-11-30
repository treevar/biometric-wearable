import network
import time
import sys
import ubinascii
from util import randStr
from config import netCfg
from util import randStr
from dns import MicroDNSSrv as DNSServer
import ntptime
#Network Related Functions

# Add fn to turn on radio, send data, and shutoff radio
DEF_SSID = "BioWear{}"

HTTP_VER = "1.0"
HTTP_RES_OK = "200 OK"
HTTP_FOUND = "302 Found"
HTTP_RES_NOT_FOUND = "404 Not Found"
HTTP_RES_BAD_REQ = "400 Bad Request"
HTTP_CONTENT_TEXT = "text/plain"
HTTP_CONTENT_HTML = "text/html"
HTTP_CONTENT_JSON = "application/json"

apInt = network.WLAN(network.AP_IF)
staInt = network.WLAN(network.STA_IF)

dnsServer = DNSServer()

# Initialize net cfg with default values
def initNetCfg(pswd: str | None = None):
    if(not netCfg.get("ap_ssid")):
        netCfg.set("ap_ssid", DEF_SSID.format(getLast4Mac(network.AP_IF)), False)
    if(not netCfg.get("ap_pswd")):
        netCfg.set("ap_pswd", pswd if pswd else randStr(8), False)
    if(not netCfg.get("ap_ip")):
        netCfg.set("ap_ip", "192.168.1.1", False)
    if(not netCfg.get("srv_host")):
       netCfg.set("srv_host", "https://biowear-api-ehdvaddmdgd3bxa8.canadacentral-01.azurewebsites.net")
    if(not netCfg.get("srv_port")):
        netCfg.set("srv_port", 443, False)
    netCfg.save()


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

def getMac(interface: int) -> str:
    inter = network.WLAN(interface)
    macBytes = inter.config('mac')
    macStr = ubinascii.hexlify(macBytes).decode()
    return macStr

def getLast4Mac(interface: int) -> str:
    return getMac(interface)[-4:].upper()

#Start own AP
def startAP(ssid: str | None = None, pswd: str | None = None) -> tuple[str, str]:
    if(ssid == None):
        ssid = netCfg.get("ap_ssid")
        if(not ssid):
            ssid = DEF_SSID.format(getLast4Mac(network.AP_IF))
            netCfg.set('ap_ssid', ssid)
    if(pswd == None):
        pswd = netCfg.get("ap_pswd")
        if(not pswd):
            pswd = randStr(8)
            netCfg.set('ap_pswd', pswd)
    ipaddr = netCfg.get("ap_ip")
    if(not ipaddr):
        netCfg.set("ap_ip", "192.168.1.1")
        ipaddr = "192.168.1.1"
    apInt.active(True)
    apInt.config(ssid=ssid, key=pswd, security=network.AUTH_WPA2_WPA3_PSK)
    apInt.ifconfig((ipaddr, "255.255.255.0", ipaddr, ipaddr))
    return (ssid, pswd)

def stopAp():
    apInt.active(False)

#Starts connecting to ssid but does not wait
#DNS can't be set here bcs DHCP overwrites it
def connectToWifiAsync(ssid: str, paswd: str) -> None:
    #Already connected
    if(staInt.active()):
        staInt.disconnect()
        staInt.active(False)
        time.sleep_ms(100)
    staInt.active(True)
    staInt.connect(ssid, paswd)

#Connects to ssid and blocks until either a connection is made ot timeout is reached
def connectToWifi(ssid: str, paswd: str, timeout: int = 10000, dns: str | None="1.1.1.1") -> int:
    connectToWifiAsync(ssid, paswd,)
    startTime = time.ticks_ms()
    sys.stdout.write(f"[*] Connecting to {ssid}...")
    while(not staInt.isconnected() and time.ticks_diff(time.ticks_ms(), startTime) <= timeout):
        sys.stdout.write('.')
        time.sleep_ms(500)
    print()
    if(staInt.isconnected() and dns):
        network.ipconfig(dns=dns)
    return staInt.status()

def connectToSavedWifi(timeout:int=10000) -> int:
    if(not netCfg.get("ssid")):
        return network.STAT_NO_AP_FOUND
    conStat = connectToWifi(netCfg.get("ssid"), netCfg.get("pswd", ""), timeout)
    return conStat

def connectToSavedWifiAsync():
    if(not netCfg.get("ssid")):
        return network.STAT_NO_AP_FOUND
    connectToWifiAsync(netCfg.get("ssid"), netCfg.get("pswd", ""))

def stopSta():
    if staInt.active():
        if staInt.isconnected():
            try:
                staInt.disconnect()
            except OSError:
                pass
        staInt.active(False)

def startCaptiveDNS() -> bool:
    ipaddr = netCfg.get("ap_ip", "192.168.1.1")
    if(not dnsServer._domList):
        dnsServer.SetDomainsList({"*" : ipaddr})
    return dnsServer.Start()

#sync time wth ntp server
def syncTime():
    try:
        ntptime.settime()
        return True
    except:
        return False