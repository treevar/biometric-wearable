import net
import network
import _thread
from micropyserver import MicroPyServer
from config import netCfg, genCfg
import net

HTML_CONFIG_PAGE = b"""<!DOCTYPE html>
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
<footer><p>Device ID: <span style="font-weight:bold;">{{ID}}</span></p></footer>
</html>"""

HTML_PAGE_MV = memoryview(HTML_CONFIG_PAGE)
HTML_CONFIG_ID_POS = HTML_CONFIG_PAGE.find(b"{{ID}}")
HTML_CONFIG_BEFORE_ID = HTML_PAGE_MV[:HTML_CONFIG_ID_POS]
HTML_CONFIG_AFTER_ID = HTML_PAGE_MV[HTML_CONFIG_ID_POS+6:]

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

    def _createResHeader(self, status:str=net.HTTP_RES_OK, contentType:str=net.HTTP_CONTENT_TEXT, contentLength:int=0) -> str:
        return (
            f"HTTP/{net.HTTP_VER} {status}\r\n"
            f"Content-Type: {contentType}\r\n"
            f"Content-Length: {contentLength}\r\n"
            "Connection: close\r\n\r\n"
        )
    
    def _startServerWithDNS(self):
        if( not net.startCaptiveDNS()):
            print("[!] Error starting DNS")
        self.server.start()

    def start(self):
        if(self._active): return
        try:
            _thread.start_new_thread(self._startServerWithDNS, ())
            self._active = True
        except Exception as e:
            print(f"[!] Failed starting web server: {e}")

    def stop(self):
        self._active = False
        self.server.stop()
        net.dnsServer.Stop()

    # For sending static content, calcs content length for you
    def _send_static_res(self, status, content_type, data):
        data_enc = data.encode()
        header = self._createResHeader(status=status, contentType=content_type, contentLength=len(data_enc))
        self.server.send(header)
        self.server.send(data_enc)

    def _send_text_res(self, status=net.HTTP_RES_OK, msg="OK"):
        self._send_static_res(status, net.HTTP_CONTENT_TEXT, msg)

    def _send_bad_req(self, err_msg: str):
        self._send_static_res(net.HTTP_RES_BAD_REQ, net.HTTP_CONTENT_TEXT, err_msg)

    def rootHandler(self, req):
        dev_id = genCfg.get("id").encode()
        length = len(HTML_CONFIG_BEFORE_ID) + len(dev_id) + len(HTML_CONFIG_AFTER_ID)
        header = self._createResHeader(contentType=net.HTTP_CONTENT_HTML, contentLength=length)
        self.server.send(header)
        self.server.send(HTML_CONFIG_BEFORE_ID)
        self.server.send(dev_id)
        self.server.send(HTML_CONFIG_AFTER_ID)

    def submitHandler(self, req: str):
        parts = req.split("\r\n\r\n") #Header and body seperated by \r\n\r\n
        body = parts[1] if len(parts) > 1 else ""
        if(len(body) == 0): #Empty body
            self._send_bad_req("No body data provided")
            return        
        params = {}
        for pair in body.split("&"):
            if "=" in pair:
                key, val = pair.split("=", 1)
                try:
                    val = net.urlDecode(val, allowedNonPrintables=None)
                except ValueError as e:
                    print(f"[!] WebServer.submitHandler() | Error decoding: {e}")
                params[key] = val
        ssid = params.get("ssid")
        pswd = params.get("pswd")
        if(ssid == None):
            self._send_bad_req("Must provide an SSID")
            return  

        self._send_text_res(msg="Trying to connect to interface (Connection will be lost)")
        self.server.stop() #Close connection as connecting to wifi can take a bit
        if(pswd == None): #Could be an open network
            pswd = ""
        print(f"[*] WebServer.submitHandler() | Connecting to ssid: '{ssid}', pswd: '{pswd}'")
        conStat = net.connectToWifi(ssid, pswd)
        if(conStat != network.STAT_GOT_IP):
            print("[!] WebServer.submitHandler() | Failed connecting to wifi, restarting AP")
            net.stopSta()
            self.server.start()
        else:
            net.stopAp()
            netCfg.set("ssid", ssid, save=False)
            netCfg.set("pswd", pswd)
            print("[+] WebServer.submitHandler() | Connected to wifi with ip: ", net.staInt.ipconfig("addr4"))

    def defHandler(self, req: str):
        self.server.send(REDIRECT_RESP)
        
