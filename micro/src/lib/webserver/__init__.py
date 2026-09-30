import net
from httpserver import MicroPyServer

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
<input type="password" name="password" placeholder="Password" required>
<button type="submit">Connect</button>
</form>
</body>
</html>"""

HTTP_VER = "1.0"
HTTP_RES_OK = "200 OK"
HTTP_RES_NOT_FOUND = "404 Not Found"
HTTP_RES_BAD_REQ = "400 Bad Request"
HTTP_CONTENT_TEXT = "text/plain"
HTTP_CONTENT_JSON = "text/json"
HTTP_CONTENT_HTML = "text/html"

class WebServer:
    def __init__(self, port=80):
        self.server = MicroPyServer(port=port)
        self.server.add_route("/", lambda req: self.defHandler(req))
    def _createResHeader(self, status:str=HTTP_RES_OK, contentType:str=HTTP_CONTENT_TEXT) -> str:
        return "HTTP/{} {}\r\nContent-Type: {}\r\n\r\n".format(HTTP_VER, status, contentType)
    def start(self):
        self.server.start()
    def defHandler(self, req):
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
                # Basic URL decoding for spaces/special characters (+ to space, etc.)
                val = val.replace("+", " ").replace("%20", " ")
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
        if(pswd == None):
            pswd = ""
        net.connectToWifi(ssid, pswd)
