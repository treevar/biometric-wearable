import net
import network
import _thread
from micropyserver import MicroPyServer
from config import netCfg
from net import urlDecode, apInt, staInt
import time

HTML_CONFIG_PAGE = """<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ESP32 Setup</title>
<style>
body{font-family:sans-serif;margin:0;padding:20px;background:#f4f4f4;text-align:center}
form{background:#fff;padding:20px;border-radius:8px;max-width:300px;margin:auto;box-shadow:0 2px 4px rgba(0,0,0,.1)}
input{width:100%;padding:10px;margin:10px 0;box-sizing:border-box;border:1px solid #ccc;border-radius:4px}
button{background:#007BFF;color:#fff;border:0;padding:10px;width:100%;border-radius:4px;font-size:16px;cursor:pointer}
</style>
</head>
<body>
<form action="/submit" method="POST">
<h3>Wi-Fi Setup</h3>
<input type="text" name="ssid" placeholder="Network SSID" required>
<input type="password" name="pswd" placeholder="Password" required>
<button type="submit">Connect</button>
</form>
</body>
</html>"""

HTTP_VER = "1.0"
HTTP_RES_OK = "200 OK"
HTTP_FOUND = "302 Found"
HTTP_RES_NOT_FOUND = "404 Not Found"
HTTP_RES_BAD_REQ = "400 Bad Request"
HTTP_CONTENT_TEXT = "text/plain"
HTTP_CONTENT_JSON = "text/json"
HTTP_CONTENT_HTML = "text/html"

#Used with devices captives portal checks to redir to our server
REDIRECT_RESP = (
    "HTTP/1.1 302 Found\r\n"
    "Location: http://192.168.1.1/\r\n"
    "Content-Length: 0\r\n"
    "Connection: close\r\n\r\n"
)

class WebServer:
    def __init__(self, port=80):
        self.server = MicroPyServer(port=port)
        self.server.add_route("/", lambda req: self.rootHandler(req))
        self.server.add_route("/submit", lambda req: self.submitHandler(req), "POST")
        self.server.add_route("*", lambda req: self.defHandler(req)) # default route for redirect to our server
        self._active = False
    def _createResHeader(self, status:str=HTTP_RES_OK, contentType:str=HTTP_CONTENT_TEXT) -> str:
        return "HTTP/{} {}\r\nContent-Type: {}\r\n\r\n".format(HTTP_VER, status, contentType)
    def _startServerWithDNS(self):
        if( not net.startCaptiveDNS()):
            print("Error starting DNS")
        self.server.start()
    def start(self):
        if(self._active): return
        try:
            _thread.start_new_thread(self._startServerWithDNS, ())
            self._active = True
        except Exception as e:
            print("Failed starting web server: {}".format(e))
    def stop(self):
        self._active = False
        self.server.stop()
        net.dnsServer.Stop()
    def rootHandler(self, req):
        header = self._createResHeader(contentType=HTTP_CONTENT_HTML)
        self.server.send(header)
        self.server.send(HTML_CONFIG_PAGE)
    def submitHandler(self, req: str):
        parts = req.split("\r\n\r\n") #Header and body seperated by \r\n\r\n
        body = parts[1] if len(parts) > 1 else ""
        if(len(body) == 0): #Empty body
            header = self._createResHeader(HTTP_RES_BAD_REQ)
            self.server.send(header)
            self.server.send("No body data provided")
            return        
        params = {}
        for pair in body.split("&"):
            if "=" in pair:
                key, val = pair.split("=", 1)
                try:
                    val = urlDecode(val, allowedNonPrintables=None)
                except ValueError as e:
                    print(f"Error decoding: {e}")
                params[key] = val
        ssid = params.get("ssid")
        pswd = params.get("pswd")
        if(ssid == None):
            header = self._createResHeader(HTTP_RES_BAD_REQ)
            self.server.send(header)
            self.server.send("Must provide an ssid")
            return  

        header = self._createResHeader()
        self.server.send(header)
        self.server.send("Trying to connect to interface...") 
        self.stop() #Close connection as connecting to wifi can take a bit
        net.stopAp()
        if(pswd == None): #Could be an open network
            pswd = ""
        print("Connecting to ssid: '{}', paswd: '{}'".format(ssid, pswd))
        conStat = net.connectToWifi(ssid, pswd)
        if(conStat != network.STAT_GOT_IP):
            print("Failed connecting to wifi, restarting AP")
            net.stopSta()
            net.startAP(pswd="12345678")
            self.server.start()
        else:
            netCfg.set("ssid", ssid, save=False)
            netCfg.set("pswd", pswd)
            print("Connected to wifi with ip: ", staInt.ipconfig("addr4"))
    def defHandler(self, req: str):
        self.server.send(REDIRECT_RESP)
        
