#!/bin/bash
BIN_LOC="bin/firmware.bin"
source .venv/bin/activate

declare -A bare_files=(
    ["src/lib/netsender/root_cert.der"]="/root_cert.der"
    ["src/lib/bandpass/__init__.py"]="/bandpass.py"
    ["src/test/test-full.py"]="/full_script.py"
    ["src/main.py"]="/main.py"
)

# Get config
if [ -f ".env" ]; then
    set -a
    source .env
    set +a
fi

if [ -z $DEF_SSID ]; then
    read -p "Enter SSID: " DEF_SSID
fi
if [ -z $DEF_PSWD ]; then
    read -p "Enter pswd: " DEF_PSWD
fi
if [ -z $DEF_ID ]; then
    read -p "Enter Device ID: " 
fi
if [ -z $DEF_AUTH_TOKEN ]; then
    read -p "Enter auth token: " DEF_AUTH_TOKEN
fi

# Flash
esptool --chip esp32c3 --baud 460800 write-flash -z 0x0 $BIN_LOC

for src in "${!bare_files[@]}"; do
    dst="${bare_files[$src]}"
    mpremote cp "$src" ":$dst"
done

# Set config
set_cmd="from config import netCfg, genCfg; 
netCfg.set('ssid','${DEF_SSID}',False); 
netCfg.set('pswd','${DEF_PSWD}',False); 
netCfg.set('srv_auth_token','${DEF_AUTH_TOKEN}');
genCfg.set('id', '${DEF_ID}')"
mpremote exec "$set_cmd"