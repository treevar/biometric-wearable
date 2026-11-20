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
Keys are 'DEF_SSID', 'DEF_PSWD', 'DEF_AUTH_TOKEN', 'DEF_ID'