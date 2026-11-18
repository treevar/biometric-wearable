import random
import machine
import os
import time
import binascii
from config import genCfg
ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
def randStr(length=8):
    return ''.join(random.choice(ALPHABET) for _ in range(length))

# init general cfg with default values
def initGenCfg():
    if(not genCfg.get("id")):
        genCfg.set("id", binascii.hexlify(machine.unique_id()).decode(), False) # eFuse MAC address
    if(not genCfg.get("firm_ver")):
        genCfg.set("firm_ver", "0", False)
    genCfg.save()

def file_exists(path: str) -> bool:
    """MicroPython-compatible replacement for os.path.exists()"""
    try:
        os.stat(path)
        return True
    except OSError:
        return False

def format_iso8601(epoch_secs: int) -> str:
    """Formats Unix epoch seconds into 'YYYY-MM-DDTHH:MM:SSZ' safely across platforms."""
    t = time.gmtime(epoch_secs)
    return "%04d-%02d-%02dT%02d:%02d:%02dZ" % (t[0], t[1], t[2], t[3], t[4], t[5])

def format_iso8601_from_ms(ms: int) -> str:
    sec = ms // 1000
    return format_iso8601(sec)

def get_ms_since_epoch():
    ns = time.time_ns()
    ms = ns // 1_000_000
    return ms

def dir_has_files(dir):
    if(not file_exists(dir)):
        return False
    try:
        files = os.listdir(dir)
        return len(files) > 0
    except:
        return False

# Clears all files in a dir
def clean_dir(dir: str, del_dir=False):
    if(dir == '/'): # disallow deleting entire root
        return
    try:
        files = os.listdir(dir)
        for f in files:
            os.remove(f"{dir}/{f}")
        if(del_dir):
            os.rmdir(dir)
    except Exception as e:
        print(f"Failed clearing dir: {e}")