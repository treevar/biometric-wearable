import _thread
import json

class Config:
    def __init__(self, filename="config.json"):
        self.filename = filename
        self._lock = _thread.allocate_lock()
        self._data = {}
        self.load()

    def load(self):
        self._lock.acquire()
        try:
            with open(self.filename, "r") as f:
                self._data = json.load(f)
        except Exception:
            self._data = {}
        finally:
            self._lock.release()

    def _save_assuming_got_lock(self):
        try:
            with open(self.filename, "w") as f:
                json.dump(self._data, f)
        except Exception as e:
            print(f"Error saving to {self.filename}: {e}")

    def save(self):
        self._lock.acquire()
        self._save_assuming_got_lock()
        self._lock.release()

    def set(self, key, value, save=True):
        self._lock.acquire()
        self._data[key] = value
        if(save):
            self._save_assuming_got_lock()
        self._lock.release()

    def get(self, key, default=None):
        self._lock.acquire()
        val = self._data.get(key, default)
        self._lock.release()
        return val

wifiCfg = Config("wifi.json")
genCfg = Config()