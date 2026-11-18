# Install deps
```sudo apt-get update && sudo apt-get install -y git wget flex bison gperf python3 python3-pip python3-venv cmake ninja-build ccache libffi-dev libssl-dev dfu-util libusb-1.0-0```

# Install esp-idf
```mkdir -p ~/esp && cd ~/esp```
```git clone -b v5.5.5 --recursive https://github.com/espressif/esp-idf.git```
```cd ~/esp/esp-idf```
```./install.sh esp32c3```

# Build firmware
```source ~/esp/esp-idf/export.sh```
```cd ~/Documents/code/micropython```
```make -C mpy-cross```
```cd ports/esp32```
```make submodules```
```make BOARD=ESP32_GENERIC_C3```