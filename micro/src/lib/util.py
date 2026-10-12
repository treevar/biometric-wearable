import random
import machine
from config import genCfg
ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
def randStr(length=8):
    return ''.join(random.choice(ALPHABET) for _ in range(length))

# init general cfg with default values
def initGenCfg():
    if(not genCfg.get("id")):
        genCfg.set("id", machine.unique_id(), False)
    if(not genCfg.get("last_batch_id")):
        genCfg.set("last_batch_id", "0", False)
    if(not genCfg.get("firm_ver")):
        genCfg.set("firm_ver", "0", False)
    genCfg.save()