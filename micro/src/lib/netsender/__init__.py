from batchmanager import BatchManager
import net
import requests
import gc
import time
from config import netCfg, genCfg
import util

HEALTH_CHECK_PERIOD = 60000 # ms between health checks
EP_HEALTH = "/health/ready"
EP_BATCH = "/api/readings/batches"
EP_LIVE_BPM = "api/readings/live_bpm"
EP_AUTH = "/AUTH_GET_ENDPOINT"

def good_code(code: int) -> bool:
    return 200 <= code < 300

# Module for sending data to server
class NetSender:
    def __init__(self, batch_man: BatchManager):
        self._batch_man = batch_man
        net.initNetCfg() # make sure netcfg is inited
        self.host = netCfg.get("srv_host")
        self.port = netCfg.get("srv_port")
        self._auth_token = netCfg.get("srv_auth_token")
        self._last_health_check_ticks = None

    # Make a request to the backend, with auth token if enabled
    def _req_backend(self, method: str, endpoint: str, content_type: str | None = None, data=None, auth=False) -> requests.Response:
        url = f"{self.host}:{self.port}{endpoint}"
        headers = {}
        if(content_type):
            headers["Content-Type"] = content_type
        if(data):
            headers["Content-Length"] = str(len(data))
        if auth:
            if(not self._auth_token):
                self._get_auth_token()
            if(self._auth_token):
                headers["Authorization"] = f"Bearer {self._auth_token}"
        return requests.request(method, url, headers=headers, data=data)

    def _get_auth_token(self):
        if(self._auth_token):
            return
        try:
            with self._req_backend("GET", EP_AUTH, data="DATA NEEDED FOR AUTH (DEVICE ID?)") as res:
                if(not good_code(res.status_code)):
                    print(f"Error getting auth token ({res.status_code}): {res.text}")
                    return
                # Save to NVS (srv_auth_token)
                # Set in class
        except Exception as e:
            print(f"Exception getting auth token: {e}")
    def _verify_got_auth_token(self):
        if(not self._auth_token):
            self._get_auth_token()

    # Checks health if either last check failed or HEALTH_CHECK_PERIOD ms has passed since last check
    def _check_health_if_time(self):
        if(self._last_health_check_ticks == None or time.ticks_diff(time.ticks_ms(), self._last_health_check_ticks) >= HEALTH_CHECK_PERIOD):
            self.check_health()
        return self._last_health_check_ticks != None

    # Query health endpoint
    def check_health(self):
        try:
            with self._req_backend("GET", EP_HEALTH, content_type=None) as res:
                if res.status_code == 200:
                    self._last_health_check_ticks = time.ticks_ms()
                    return True
                else: # 503 if database conn is down
                    self._last_health_check_ticks = None
                    return False
        except Exception as e:
            print(f"Health check failed: {e}")
            self._last_health_check_ticks = None
            return False

    # Upload specified batch file, returns whether successful or not
    def send_batch(self, batch_file_path: str) -> bool:
        if(not self._check_health_if_time()):
            print("Server is not up")
            return False
        payload = None
        try:
            # Read the ~3.7 KB file into RAM
            with open(batch_file_path, "rb") as f:
                payload = f.read()

            # Send with stock urequests
            with self._req_backend("POST", EP_BATCH, net.HTTP_CONTENT_JSON, payload) as res:
                if(not good_code(res.status_code)):
                    print(f"Error uploading batch {batch_file_path}, status code {res.status_code}: {res.text}")
                else:
                    return True

        except Exception as e:
            print(f"[Upload] Failed for {batch_file_path}: {e}")
        finally:
            del payload
            gc.collect()
        return False

    # Tries sending all batches in flash, returning early on batch upload failure
    def send_batches(self) -> bool:
        batch = self._batch_man.get_earliest()
        while batch:
            success = self.send_batch(batch)
            if(not success):
                return False
            self._batch_man.rm_earliest()
            batch = self._batch_man.get_earliest()
        return True
        
    def send_live_bpm(self, bpm: int) -> bool:
        data = {
            'device_id': genCfg.get("id"),
            'heart_rate_bpm': bpm,
            'recorded_at': util.format_iso8601(time.time())
        }
        with self._req_backend("POST", EP_LIVE_BPM, net.HTTP_CONTENT_JSON, data) as res:
            return good_code(res.status_code)