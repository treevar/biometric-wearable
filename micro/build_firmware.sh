#!/bin/bash
SCRIPT_PATH="$(realpath "${BASH_SOURCE[0]}")"
SCRIPT_DIR="$(dirname "$SCRIPT_PATH")"
source ./esp/esp-idf/export.sh
cd micropython/ports/esp32
make submodules BOARD=ESP32_GENERIC_C3
make BOARD=ESP32_GENERIC_C3 CMAKE_ARGS="-DMICROPY_PY_BTREE=OFF" FROZEN_MANIFEST="$SCRIPT_DIR/manifest.py"

cp build-ESP32_GENERIC_C3/firmware.bin "$SCRIPT_DIR/bin/firmware.bin"