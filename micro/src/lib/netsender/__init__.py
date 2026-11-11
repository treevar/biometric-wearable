from batchmanager import BatchManager
import net
import socket
import ssl
import gc
import time
from config import netCfg, genCfg
import util
import json

HEALTH_CHECK_PERIOD = 60000  # ms between health checks
EP_HEALTH = "/health/ready"
EP_BATCH = "/api/readings/batches"
EP_LIVE_BPM = "/api/readings/live_bpm"
EP_AUTH = "/AUTH_GET_ENDPOINT"

# DigiCert Global Root G2 Cert
# Exipres Fri, 15 Jan 2038 12:00:00 GMT
ROOT_CA_CERT="""-----BEGIN CERTIFICATE-----
MIIDjjCCAnagAwIBAgIQAzrx5qcRqaC7KGSxHQn65TANBgkqhkiG9w0BAQsFADBh
MQswCQYDVQQGEwJVUzEVMBMGA1UEChMMRGlnaUNlcnQgSW5jMRkwFwYDVQQLExB3
d3cuZGlnaWNlcnQuY29tMSAwHgYDVQQDExdEaWdpQ2VydCBHbG9iYWwgUm9vdCBH
MjAeFw0xMzA4MDExMjAwMDBaFw0zODAxMTUxMjAwMDBaMGExCzAJBgNVBAYTAlVT
MRUwEwYDVQQKEwxEaWdpQ2VydCBJbmMxGTAXBgNVBAsTEHd3dy5kaWdpY2VydC5j
b20xIDAeBgNVBAMTF0RpZ2lDZXJ0IEdsb2JhbCBSb290IEcyMIIBIjANBgkqhkiG
9w0BAQEFAAOCAQ8AMIIBCgKCAQEAuzfNNNx7a8myaJCtSnX/RrohCgiN9RlUyfuI
2/Ou8jqJkTx65qsGGmvPrC3oXgkkRLpimn7Wo6h+4FR1IAWsULecYxpsMNzaHxmx
1x7e/dfgy5SDN67sH0NO3Xss0r0upS/kqbitOtSZpLYl6ZtrAGCSYP9PIUkY92eQ
q2EGnI/yuum06ZIya7XzV+hdG82MHauVBJVJ8zUtluNJbd134/tJS7SsVQepj5Wz
tCO7TG1F8PapspUwtP1MVYwnSlcUfIKdzXOS0xZKBgyMUNGPHgm+F6HmIcr9g+UQ
vIOlCsRnKPZzFBQ9RnbDhxSJITRNrw9FDKZJobq7nMWxM4MphQIDAQABo0IwQDAP
BgNVHRMBAf8EBTADAQH/MA4GA1UdDwEB/wQEAwIBhjAdBgNVHQ4EFgQUTiJUIBiV
5uNu5g/6+rkS7QYXjzkwDQYJKoZIhvcNAQELBQADggEBAGBnKJRvDkhj6zHd6mcY
1Yl9PMWLSn/pvtsrF9+wX3N3KjITOYFnQoQj8kVnNeyIv/iPsGEMNKSuIEyExtv4
NeF22d+mQrvHRAiGfzZ0JFrabA0UWTW98kndth/Jsw1HKj2ZL7tcu7XUIOGZX1NG
Fdtom/DzMNU+MeKNhJ7jitralj41E6Vf8PlwUHBHQRFXGU7Aj64GxJUTFy8bJZ91
8rGOmaFvE7FBcf6IKshPECBV1/MUReXgRPTqh5Uykw7+U0b6LJ3/iyK5S9kJRaTe
pLiaWN0bfVKfjllDiIGknibVb63dDcY3fe0Dkhvld1927jyNxF1WW6LZZm6zNTfl
MrY=
-----END CERTIFICATE-----"""

def good_code(code: int) -> bool:
    return 200 <= code < 300

class NetResponse:
    """Minimal response wrapper to preserve res.status_code and res.text interface."""
    def __init__(self, status_code: int, text: str):
        self.status_code = status_code
        self.text = text

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass


class NetSender:
    def __init__(self, batch_man: BatchManager | None):
        self._batch_man = batch_man
        net.initNetCfg()  # make sure netcfg is inited
        
        raw_host = netCfg.get("srv_host")
        # Strip any existing scheme to get clean hostname/IP
        if "://" in raw_host:
            self._use_ssl = raw_host.startswith("https://")
            self.host = raw_host.split("://", 1)[1]
        else:
            self.host = raw_host
            self._use_ssl = int(netCfg.get("srv_port")) == 443

        self.port = int(netCfg.get("srv_port"))
        self._auth_token = netCfg.get("srv_auth_token")
        self._last_health_check_ticks = None
        self._sock_open_at = 0
        self._disable_auth_global = False
        
        self._sock = None
        self._raw_sock = None

    def _close_sock(self):
        """Cleanly releases both the TLS wrapper and the underlying TCP socket."""
        if self._sock is not None:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None

        if self._raw_sock is not None:
            try:
                self._raw_sock.close()
            except Exception:
                pass
            self._raw_sock = None

        gc.collect()

    def _create_header(self, method, endpoint, content_type=None, content=None, auth=False):
        content_len = len(content) if content else 0
        headers = [
            f"{method} {endpoint} HTTP/1.1",
            f"Host: {self.host}",
            "Connection: keep-alive",
            f"Content-Length: {content_len}",
        ]
        if content_type:
            headers.append(f"Content-Type: {content_type}")
        if auth and not self._disable_auth_global:
            if not self._auth_token:
                raise ValueError("Device upload token is not configured")
            headers.append(f"Authorization: Bearer {self._auth_token}")

        headers.append("\r\n")
        return "\r\n".join(headers).encode()

    def _connect(self):
        self._close_sock()
        gc.collect()

        raw_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        raw_sock.settimeout(5.0)
        raw_sock.setsockopt(socket.IPPROTO_TCP, 1, 1)  # TCP_NODELAY
        
        addr = socket.getaddrinfo(self.host, self.port)[0][-1]
        raw_sock.connect(addr)
        self._raw_sock = raw_sock

        if self._use_ssl:
            gc.collect()
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.check_hostname = True
            ctx.verify_mode = ssl.CERT_REQUIRED
            ctx.load_verify_locations(cadata=ROOT_CA_CERT)
            self._sock = ctx.wrap_socket(raw_sock, server_hostname=self.host)
        else:
            self._sock = raw_sock
        self._sock_open_at = time.ticks_ms()

    def _recv_exact(self, num_bytes: int) -> bytes:
        """Helper to ensure full content-length is drained over TLS."""
        buf = bytearray()
        while len(buf) < num_bytes:
            chunk = self._sock.recv(num_bytes - len(buf))
            if not chunk:
                break
            buf.extend(chunk)
        return bytes(buf)

    def _req_backend(
        self,
        method: str,
        endpoint: str,
        content_type: str | None = None,
        data: bytes | str | None = None,
        auth: bool = False,
    ) -> NetResponse:
        # 1. Normalize payload to bytes
        if data is None:
            payload_bytes = b""
        elif isinstance(data, (bytes, bytearray)):
            payload_bytes = data
        elif isinstance(data, str):
            payload_bytes = data.encode()
        else:
            payload_bytes = json.dumps(data).encode()

<<<<<<< HEAD
        # 2. Build HTTP/1.1 header block
        req_headers = self._create_header(
            method, endpoint, content_type, payload_bytes, auth=auth
        )
=======
        # 2. Build HTTP/1.1 header block (fixed: auth argument forwarded)
        req_headers = self._create_header(method, endpoint, content_type, payload_bytes, auth=auth)
>>>>>>> be5207160a949a4802c46ea15349cb1d392dded0

        # 3. Request loop (Attempt 0 = existing socket, Attempt 1 = fresh reconnect)
        for attempt in range(2):
            try:
                if self._sock is None:
                    self._connect()
<<<<<<< HEAD
                # MicroPython's TLS wrapper exposes the stream methods below,
                # but it is an SSLSocket, not an instance of socket.socket.
=======

                # Fixed: do not check isinstance(..., socket.socket) because SSLContext wraps it
>>>>>>> be5207160a949a4802c46ea15349cb1d392dded0
                if self._sock is not None:
                    # Transmit headers and body
                    self._sock.sendall(req_headers)
                    if payload_bytes:
                        self._sock.sendall(payload_bytes)

                    # Parse status line
                    status_line = self._sock.readline()
                    if not status_line:
                        raise OSError("Remote server closed connection")

                    parts = status_line.decode().strip().split(" ", 2)
                    if len(parts) < 2:
                        raise OSError(f"Malformed HTTP response: {status_line}")
                    status_code = int(parts[1])

                    # Drain and parse headers
                    content_len = 0
                    is_chunked = False
                    while True:
                        line = self._sock.readline()
                        if not line or line == b"\r\n":
                            break
                        line_lower = line.decode().lower()
                        if line_lower.startswith("content-length:"):
                            content_len = int(line_lower.split(":", 1)[1].strip())
                        elif line_lower.startswith("transfer-encoding:") and "chunked" in line_lower:
                            is_chunked = True

                    # Drain response body to ensure socket stays aligned for next request
                    resp_text = ""
                    if is_chunked:
                        chunks = []
                        while True:
                            size_line = self._sock.readline().decode().strip()
                            chunk_size = int(size_line, 16) if size_line else 0
                            if chunk_size == 0:
                                self._sock.readline()  # Terminal \r\n
                                break
                            chunk_data = self._recv_exact(chunk_size)
                            chunks.append(chunk_data.decode())
                            self._sock.readline()  # Trailing \r\n after chunk
                        resp_text = "".join(chunks)
                    elif content_len > 0:
                        resp_text = self._recv_exact(content_len).decode()

                    return NetResponse(status_code, resp_text)

            except Exception as e:
                self._close_sock()
                gc.collect()
                if attempt == 1:
                    raise e

        return NetResponse(-1, "Error Sending")
    
    # Checks health if either last check failed or HEALTH_CHECK_PERIOD ms has passed since last check
    def _check_health_if_time(self):
        now = time.ticks_ms()
        if self._last_health_check_ticks is None or time.ticks_diff(now, self._last_health_check_ticks) >= HEALTH_CHECK_PERIOD:
            self.check_health()
        return self._last_health_check_ticks is not None

    # Query health endpoint
    def check_health(self):
        try:
            with self._req_backend("GET", EP_HEALTH, content_type=None) as res:
                if res.status_code == 200:
                    self._last_health_check_ticks = time.ticks_ms()
                    return True
                else:  # 503 if database conn is down
                    self._last_health_check_ticks = None
                    return False
        except Exception as e:
            print(f"Health check failed: {e}")
            self._last_health_check_ticks = None
            return False

    # Upload specified batch file, returns whether successful or not
    def send_batch(self, batch_file_path: str) -> bool:
        if not self._check_health_if_time():
            print("Server is not up")
            return False
        payload = None
        try:
            with open(batch_file_path, "rb") as f:
                payload = f.read()

            with self._req_backend("POST", EP_BATCH, net.HTTP_CONTENT_JSON, payload, auth=True) as res:
                if not good_code(res.status_code):
                    print(f"Error uploading batch {batch_file_path}, status code {res.status_code}: {res.text}")
                    return False
                return True

        except Exception as e:
            print(f"[Upload] Failed for {batch_file_path}: {e}")
            return False
        finally:
            del payload
            gc.collect()

    # Tries sending all batches in flash, returning early on batch upload failure
    def send_batches(self) -> bool:
        if self._batch_man is None:
            print("no batchmanager attached to send batches")
            return False
        batch = self._batch_man.get_earliest()
        while batch:
            success = self.send_batch(batch)
            if not success:
                return False
            self._batch_man.rm_earliest()
            batch = self._batch_man.get_earliest()
        return True

    def send_live_bpm(self, bpm: int | float) -> bool:
        data = {
            'device_id': genCfg.get("id"),
            'heart_rate_bpm': int(bpm),
            'recorded_at': util.format_iso8601(time.time())
        }
        encoded = json.dumps(data)
        with self._req_backend("POST", EP_LIVE_BPM, net.HTTP_CONTENT_JSON, encoded, auth=True) as res:
            return good_code(res.status_code)
