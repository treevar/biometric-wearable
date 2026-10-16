import struct

#Tracks current batch ID
class SequenceTracker:
    def __init__(self, filepath="/seq.bin"):
        self.filepath = filepath
        self.val = self._read()

    def _read(self) -> int:
        try:
            with open(self.filepath, "rb") as f:
                data = f.read(4)
                if len(data) == 4:
                    return struct.unpack(">I", data)[0]
        except OSError:
            pass
        return 1

    def next_id(self) -> int:
        current = self.val
        self.val += 1
        # Overwrite in-place with exactly 4 raw bytes
        with open(self.filepath, "wb") as f:
            f.write(struct.pack(">I", self.val))
        return current