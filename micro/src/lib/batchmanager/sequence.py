from esp32 import NVS

#Tracks current batch ID
class SequenceTracker:
    def __init__(self, namespace="batch_mgr", key="seq"):
        self.key = key
        self.namespace = namespace
        self.nvs = NVS(namespace)
        self.val = self._read()

    def _set_val(self, val):
        self.nvs.set_i32(self.key, val)
        self.nvs.commit()

    def _read(self) -> int:
        try:
            return self.nvs.get_i32(self.key)
        except OSError:
            self._set_val(1)
        return 1

    def next_id(self) -> int:
        current = self.val
        self.val += 1
        self._set_val(self.val)
        return current