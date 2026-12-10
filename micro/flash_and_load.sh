#!/bin/bash
BIN_LOC="bin/firmware.bin"
source .venv/bin/activate

# Files to copy directly (should not be in manifest.py)
declare -A bare_files=(
    ["src/lib/netsender/root_cert.der"]="/root_cert.der"
    ["src/lib/bandpass/__init__.py"]="/bandpass.py"
    ["src/test/test-full.py"]="/full_script.py"
)

WRITE_MAIN=1

# Get config
if [ -f ".env" ]; then
    set -a
    source .env
    set +a
fi

# Parse args
# nomain: Don't write main.py
for arg in $@
do
    if [ "$arg" = "nomain" ]; then
        WRITE_MAIN=0
    fi
done

if [ WRITE_MAIN -eq 1 ]; then
    bare_files["src/main.py"]="/main.py"
fi

if [ -z $ESP_SSID ]; then
    read -p "Enter SSID: " ESP_SSID
fi
if [ -z $ESP_PSWD ]; then
    read -p "Enter pswd: " ESP_PSWD
fi
if [ -z $ESP_ID ]; then
    read -p "Enter Device ID: " ESP_ID
fi
if [ -z $ESP_AUTH_TOKEN ]; then
    read -p "Enter auth token: " ESP_AUTH_TOKEN
fi

# Flash
esptool --chip esp32c3 --baud 460800 write-flash -z 0x0 $BIN_LOC

for src in "${!bare_files[@]}"; do
    dst="${bare_files[$src]}"
    mpremote cp "$src" ":$dst"
done

# Set config
set_cmd="from config import netCfg, genCfg; 
netCfg.set('ssid','${ESP_SSID}',False); 
netCfg.set('pswd','${ESP_PSWD}',False); 
netCfg.set('srv_auth_token','${ESP_AUTH_TOKEN}');
genCfg.set('id', '${ESP_ID}')"
mpremote exec "$set_cmd"