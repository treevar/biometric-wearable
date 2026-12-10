# Install deps
Only needs to be done once

```./install_esp_idf.sh```

# Build firmware
Files listed in manifest.py are added to the firmware.

```./build_firmware.sh```

The binary is placed in bin/firmware.bin

# Flash
Flashes firmware, loads other needed files, and sets config.

```./flash_and_load.sh```

config is loaded from .env if there is one, else you will be prompted.
Keys are 'ESP_SSID', 'ESP_PSWD', 'ESP_AUTH_TOKEN', 'ESP_ID'

## Windows Build
On Windows you must use Windows Subsystem for Linux (WSL) because the build process generates a batch file with a command exceeding the maximum command length(8191) and executes it. In WSL, the above scripts can be used