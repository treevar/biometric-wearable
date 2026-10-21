from batchmanager import BatchManager
import net
import requests
import gc
# Module for sending data to server
class NetSender:
    def __init__(self, batch_man: BatchManager):
        self._batch_man = batch_man
        net.initNetCfg() # make sure netcfg is inited
        self.host = net.netCfg.get("srv_host")
        self.port = net.netCfg.get("srv_port")
        self._last_health_check = False

    def check_health(self):
        try:
            with requests.get(f"{self.host}:{self.port}/health") as res:
                if res.status_code == 200:
                    self._last_health_check = True
                    return True
                else:
                    self._last_health_check = False
                    return False
        except Exception as e:
            print(f"Health check failed: {e}")
            self._last_health_check = False
            return False

    def send_batch(self, batch_file_path: str) -> bool:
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

    def send_batches(self) -> bool:
        batch = self._batch_man.get_earliest()
        while batch:
            success = self.send_batch(batch)
            if(not success):
                return False
            self._batch_man.rm_earliest()
            batch = self._batch_man.get_earliest()
        return True
        