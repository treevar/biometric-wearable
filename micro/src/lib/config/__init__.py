import _thread
from esp32 import NVS

def key_len_check(key):
    return len(key) < 16

# Config using NVS
# Keys MUST be <= 15 chars, ValueError will be thrown otherwise
MAX_BLOB_SIZE = 512 # Bytes
class Config:
    def __init__(self, namespace):
        self.namespace = namespace
        self.nvs = NVS(namespace)
        self._lock = _thread.allocate_lock()

    def save(self):
        with self._lock:
            self.nvs.commit()

    def set(self, key, value: int | str, save=True):
        # No len guard so exception is raised
        with self._lock:
            if(type(value) is int):
                self.nvs.set_i32(key, value)
            elif(type(value) is str):
                encoded = value.encode()
                es = len(encoded)
                if(es > MAX_BLOB_SIZE):
                    raise ValueError(f"Tried setting '{key}' with value that exceeds max length ({es} > {MAX_BLOB_SIZE})")
                self.nvs.set_blob(key, encoded)
            else:
                raise TypeError(f"Config only supports int or str, got {type(value).__name__}")
            if(save):
                self.nvs.commit()

    def get(self, key, default=None):
        if(not key_len_check(key)): # Key is larger than max so its NX
            return default
        with self._lock:
            try:
                return self.nvs.get_i32(key)
            except OSError: # Not an i32 or NX
                pass
            buf = bytearray(MAX_BLOB_SIZE)
            try:
                bytes_read = self.nvs.get_blob(key, buf)
                return buf[:bytes_read].decode()
            except OSError: # NX
                pass
            return default
        
    def erase(self, key, save=True):
        if(not key_len_check(key)):
            return
        with self._lock:
            try:
                self.nvs.erase_key(key)
                if(save): 
                    self.nvs.commit()
            except OSError: # NX key
                pass

netCfg = Config("net")
genCfg = Config("device")