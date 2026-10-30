
# Biometric Wearable Circuit Schematics

This folder contains all of the files used for designing and creating the traces for the custom circuit board

## Schematic drawing

This was made in KiCAD just to show the basic connections between the ESP32c3 and two sensor daughter boards. There is a picture of it for easier viewing

## Perfboard wiring diagram

This was made using Pixilart to help with routing and creating a to-scale, cutting template. Each tile represents the area around a single via on a 0.1" pitch perfboard. The center pixel represents the actual via with colored vias being occupied. Colored lines represent traces that are connected to the vias that they surround. The MAX30102 sensor is mounted on top; the MPU6050 sensor, 5.1k resistor, and seeed studio xiao ESP32c3 are both mounted on the bottom.

### Color guide

- Lime Green (#76ff03): MPU6050 header pins
- Yellow (#ffff00): MAX30102 header pins
- Brown (#5d4037): 5.1k resistor legs
- Orange (#ef6c00): seeed studio xiao ESP32c3 header pins
- Red (#ed1c24): 3v3 power
- Blue (#3f50b5): ground/common
- Cyan (#4cd1e1): I2C SCL
- Purple (#ab46bd): I2C SDA
- Dark Green (#33691e): MAX30102 interrupt line

## Circuit board trace scale cutting template

This was created using Autodesk Fusion. Some traces are broken up into multiple cutouts with an overlapping area to connect them.
