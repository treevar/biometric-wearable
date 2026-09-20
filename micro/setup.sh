#!/bin/bash
set -e

STUB_LOC="typings/esp32c3"
STUB_PKG="micropython-esp32-esp32_generic_c3-stubs"

if command -v python3 &>/dev/null; then
    PYTHON="python3"
elif command -v python &>/dev/null; then
    PYTHON="python"
else
    echo "[!] python not found"
    exit 1
fi

#Create .venv
if [[ ! -d ".venv" ]]; then
    "$PYTHON" -m venv .venv
    echo "[+] Created venv"
else
    echo "[*] venv found"
fi

source .venv/bin/activate
#Install build tools
pip install --upgrade pip
pip install -q -r requirements.txt

#Install esp32c3 stubs
if [[ ! -d "$STUB_LOC" ]]; then
    echo "[+] Installing stub files"
    mkdir -p "$STUB_LOC"
    pip install "$STUB_PKG" --target "$STUB_LOC" --no-user
else
    echo "[*] Stubs found"
fi
echo -e "[*] Success!"
