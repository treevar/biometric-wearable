## Using Wokwi
 - Install Wokwi Simulator vscode extension
 - diagram.json defines the components and connections
 - Will need to open Wikowi side bar and press start simulation
 - Load files using ```mpremote connect port:rfc2217://localhost:4000 fs cp -r src/* :``` to load the files in the src dir
    - If you get an error about entering raw REPL, the issue is probably that vscode has a terminal open. Close it with teh trashcan icon.
    - Only one connection can be made at a time to rfc2217://localhost:4000
    - mpremote still has trouble connectin regulary, so I have been using ```pyserial-miniterm rfc2217://localhost:4000```
 