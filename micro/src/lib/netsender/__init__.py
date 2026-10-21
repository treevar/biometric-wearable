from batchmanager import BatchManager
import net
import requests
import gc
import time

HEALTH_CHECK_PERIOD = 60000 # ms between health checks

# Module for sending data to server
class NetSender:
    def __init__(self, batch_man: BatchManager):
        self._batch_man = batch_man
        net.initNetCfg() # make sure netcfg is inited
        self.host = net.netCfg.get("srv_host")
        self.port = net.netCfg.get("srv_port")
        self._last_health_check_ticks = None

    # Checks health if either last check failed or HEALTH_CHECK_PERIOD ms has passed since last check
    def _check_health_if_time(self):
        if(self._last_health_check_ticks == None or time.ticks_diff(time.ticks_ms(), self._last_health_check_ticks) >= HEALTH_CHECK_PERIOD):
            self.check_health()
        return self._last_health_check_ticks != None

    # Query health endpoint
    def check_health(self):
        try:
            with requests.get(f"{self.host}:{self.port}/health/ready") as res:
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

            headers = {
                "Content-Type": "application/json",
                "Content-Length": str(len(payload))
            }

            # Send with stock urequests
            with requests.post(f"{self.host}:{self.port}/api/readings/batches", data=payload, headers=headers) as res:
                status = res.status_code
                if(not 200 <= status < 300):
                    print(f"Error uploading batch {batch_file_path}, status code {status}: {res.text}")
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
        