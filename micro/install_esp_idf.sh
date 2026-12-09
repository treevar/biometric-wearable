#!/bin/bash
sudo apt-get update && sudo apt-get install -y git wget flex bison gperf python3 python3-pip python3-venv cmake ninja-build ccache libffi-dev libssl-dev dfu-util libusb-1.0-0

git clone -b v1.29.0 https://github.com/micropython/micropython.git
cd micropython
make -C mpy-cross
cd ../

INSTALL_DIR=./esp

mkdir -p $INSTALL_DIR
cd $INSTALL_DIR
git clone -b v5.5.5 --recursive https://github.com/espressif/esp-idf.git
cd ./esp-idf
./install.sh esp32c3