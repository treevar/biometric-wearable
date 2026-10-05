## Setting Up
 - *Note this only needs to be done once
 - Download the latest firmware, wroom is for regular esp32 ([ESP32 WROOM](https://micropython.org/download/ESP32_GENERIC/)) ([ESP32C3](https://micropython.org/download/ESP32_GENERIC_C3/))
 - Run the setup script (should see "[*] Success!" at the end)
      - Creates a venv and installs [ESPTool](https://pypi.org/project/esptool/) & [mpremote](https://pypi.org/project/mpremote/)
      - Downloads esp32c3 stub files (use even with wroom to ensure we dont use features the c3 doesnt have)
 - Source the venv
      - Windows: ```.venv\Scripts\activate.bat```
      - Bash: ```source .venv/bin/activate```
 - Run the following commands: 
    - ```esptool erase-flash```
    - For ESP32```esptool --baud 460800 write_flash 0x1000 [FIRMWARE FILE NAME].bin```
    - For ESP32C3 ```esptool --baud 460800 write_flash 0x0 [FIRMWARE FILE NAME].bin```
 - Verify by running ```mpremote```, you should get a REPL shell. 
    - Typing ```help()``` should print info starting with "Welcome to MicroPython on the ESP32!"

## Uploading code
 - Run ```mpremote cp -r src/* :```. This will upload the contents of the src folder to the root of the esp32
