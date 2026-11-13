# Class to read data from the (GY-521) MPU6050 Accelerometer/Gyro Module
# Ported to MicroPython by Warayut Poomiwatracanont JAN 2023
# Original repo https://github.com/nickcoutsos/MPU-6050-Python
# and https://github.com/CoreElectronics/CE-PiicoDev-MPU6050-MicroPython-Module

from math import sqrt, atan2
from machine import Pin, I2C, SoftI2C
from time import sleep_ms
from typing import Literal

error_msg = "\nError \n"
i2c_err_str = "ESP32 could not communicate with module at address 0x{:02X}, check wiring"

# Global Variables
_GRAVITIY_MS2 = 9.80665

# Scale Modifiers
_ACC_SCLR_2G = 16384.0
_ACC_SCLR_4G = 8192.0
_ACC_SCLR_8G = 4096.0
_ACC_SCLR_16G = 2048.0

_GYR_SCLR_250DEG = 131.0
_GYR_SCLR_500DEG = 65.5
_GYR_SCLR_1000DEG = 32.8
_GYR_SCLR_2000DEG = 16.4

# Power management registers
_PWR_MGMT_1_REG = 0x6B
_PWR_MGMT_2_REG = 0x6C

#Power management bitmasks
_PWR_MGMT_1_DEVICE_RESET_MASK = ~0b10000000
_PWR_MGMT_1_SLEEP_MASK = ~0b01000000
_PWR_MGMT_1_CYCLE_MASK = ~0b00100000
_PWR_MGMT_1_TEMP_DISABLE_MASK = ~0b00001000
_PWR_MGMT_1_CLK_SELECT_MASK = ~0b00000111
_PWR_MGMT_1_LP_ACCEL_ONLY_CFG_MASK = ~0b01101000

_PWR_MGMT_2_LP_ACCEL_ONLY_CFG_MASK = ~0b00111111
_PWR_MGMT_2_STBY_XA_MASK = ~0b00100000
_PWR_MGMT_2_STBY_YA_MASK = ~0b00010000
_PWR_MGMT_2_STBY_ZA_MASK = ~0b00001000
_PWR_MGMT_2_STBY_XYZA_MASK = ~0b00111000
_PWR_MGMT_2_STBY_XG_MASK = ~0b00000100
_PWR_MGMT_2_STBY_YG_MASK = ~0b00000010
_PWR_MGMT_2_STBY_ZG_MASK = ~0b00000001
_PWR_MGMT_2_STBY_XYZG_MASK = ~0b00000111

# Power management options
_PWR_MGMT_1_DEVICE_RESET = 0b10000000
_PWR_MGMT_1_SLEEP = 0b01000000
_PWR_MGMT_1_AWAKEN = 0b00000000
_PWR_MGMT_1_CYCLE_ENABLE = 0b00100000
_PWR_MGMT_1_TEMP_DISABLE = 0b00001000
_PWR_MGMT_1_TEMP_ENABLE = 0b00000000
_PWR_MGMT_1_CLK_SELECT_INTERNAL_OSC = 0b00000000
_PWR_MGMT_1_CLK_SELECT_PLL_XG = 0b00000001
_PWR_MGMT_1_CLK_SELECT_PLL_YG = 0b00000010
_PWR_MGMT_1_CLK_SELECT_PLL_ZG = 0b00000011
_PWR_MGMT_1_CLK_SELECT_EXT_32KHZ = 0b00000100
_PWR_MGMT_1_CLK_SELECT_EXT_19MHZ = 0b00000101
_PWR_MGMT_1_CLK_SELECT_STOP = 0b00000111
_PWR_MGMT_1_LP_ACCEL_ONLY_CFG = 0b00101000

_PWR_MGMT_2_LP_ACCEL_ONLY_CFG = 0b00000111
# _PWR_MGMT_2_LP_WAKE_CTL_1HZ = 0b00000000
# _PWR_MGMT_2_LP_WAKE_CTL_5HZ = 0b01000000
# _PWR_MGMT_2_LP_WAKE_CTL_20HZ = 0b10000000
# _PWR_MGMT_2_LP_WAKE_CTL_40HZ = 0b11000000
_PWR_MGMT_2_STBY_XA_ENABLE = 0b00100000
_PWR_MGMT_2_STBY_YA_ENABLE = 0b00010000
_PWR_MGMT_2_STBY_ZA_ENABLE = 0b00001000
_PWR_MGMT_2_STBY_XYZA_ENABLE = 0b00111000
_PWR_MGMT_2_STBY_XG_ENABLE = 0b00000100
_PWR_MGMT_2_STBY_YG_ENABLE = 0b00000010
_PWR_MGMT_2_STBY_ZG_ENABLE = 0b00000001
_PWR_MGMT_2_STBY_XYZG_ENABLE = 0b00000111
_PWR_MGMT_2_STBY_DISABLE = 0b00000000

# Temp registers
_TEMP_OUT0 = 0x41

# Gyro registers
_GYRO_XOUT0 = 0x43
_GYRO_CFG_REG = 0x1B

# Gyro config bitmasks
_GYRO_CFG_SELF_TEST_XG_MASK = ~0b10000000
_GYRO_CFG_SELF_TEST_YG_MASK = ~0b01000000
_GYRO_CFG_SELF_TEST_ZG_MASK = ~0b00100000
_GYRO_CFG_SELF_TEST_XYZG_MASK = ~0b11100000
_GYRO_CFG_FS_RNG_MASK = ~0b00011000

# Gyro config options
_GYRO_CFG_ENABLE_SELF_TEST_XG = 0b10000000
_GYRO_CFG_ENABLE_SELF_TEST_YG = 0b01000000
_GYRO_CFG_ENABLE_SELF_TEST_ZG = 0b00100000
_GYRO_CFG_ENABLE_SELF_TEST_XYZG = 0b11100000
_GYRO_CFG_DISABLE_SELF_TEST_XYZG = 0b00000000
_GYRO_CFG_FS_RNG_250DEG = 0x00
_GYRO_CFG_FS_RNG_500DEG = 0x08
_GYRO_CFG_FS_RNG_1000DEG = 0x10
_GYRO_CFG_FS_RNG_2000DEG = 0x18

# Accelerometer registers
_ACCEL_XOUT0 = 0x3B
_ACCEL_CFG_REG = 0x1C

# Accelerometer config bitmasks
_ACCEL_CFG_SELF_TEST_XA_MASK = ~0b10000000
_ACCEL_CFG_SELF_TEST_YA_MASK = ~0b01000000
_ACCEL_CFG_SELF_TEST_ZA_MASK = ~0b00100000
_ACCEL_CFG_SELF_TEST_XYZA_MASK = ~0b11100000
_ACCEL_CFG_FS_RNG_MASK = ~0b00011000

# Accelerometer config options
_ACCEL_CFG_ENABLE_SELF_TEST_XA = 0b10000000
_ACCEL_CFG_ENABLE_SELF_TEST_YA = 0b01000000
_ACCEL_CFG_ENABLE_SELF_TEST_ZA = 0b00100000
_ACCEL_CFG_ENABLE_SELF_TEST_XYZG = 0b11100000
_ACCEL_CFG_DISABLE_SELF_TEST_XYZG = 0b00000000
_ACCEL_CFG_FS_RNG_2G = 0x00
_ACCEL_CFG_FS_RNG_4G = 0x08
_ACCEL_CFG_FS_RNG_8G = 0x10
_ACCEL_CFG_FS_RNG_16G = 0x18

# Self Test Registers
_SELF_TEST_X_REG = 0x0D
_SELF_TEST_Y_REG = 0x0E
_SELF_TEST_Z_REG = 0x0F
_SELF_TEST_LOWER_A_REG = 0x10

# Self Test bitmasks
_UPPER_A_TEST_MASK = ~0b11100000
_LOWER_XA_TEST_MASK = ~0b00110000
_LOWER_YA_TEST_MASK = ~0b00001100
_LOWER_ZA_TEST_MASK = ~0b00000011
_G_TEST_MASK = ~0b00011111

# Sample Rate Div Register
_SMPRT_DIV_REG = 0x19

# External frame sync and digital low pass filter register
_EXT_SYNC_SET_REG = 0x1A
_DLPF_CFG_REG = 0x1A

# External frame sync and digital low pass filter bitmasks
_EXT_SYNC_SET_MASK = ~0b00111000
_DLPF_CFG_MASK = ~0b00000111

# External frame sync config options
_EXT_SYNC_CFG_DISABLE = 0x00
"""Default value"""
_EXT_SYNC_CFG_TEMP = 0x08
_EXT_SYNC_CFG_XG = 0x10
_EXT_SYNC_CFG_YG = 0x18
_EXT_SYNC_CFG_ZG = 0x20
_EXT_SYNC_CFG_XA = 0x28
_EXT_SYNC_CFG_YA = 0x30
_EXT_SYNC_CFG_ZA = 0x38

# Digital low pass filter config options
_DLPF_CFG_2XXHZ = 0x00
"""Default value

accel: cf=260Hz, delay=0ms | gyro: cf=256Hz, delay=0.98ms
"""
_DLPF_CFG_18XHZ = 0x01
"""accel: cf=184Hz, delay=2.0ms | gyro: cf=188Hz, delay=1.9ms"""
_DLPF_CFG_9XHZ = 0x02
"""accel: cf=94Hz, delay=3.0ms | gyro: cf=98Hz, delay=2.8ms"""
_DLPF_CFG_4XHZ = 0x03
"""accel: cf=44Hz, delay=4.9ms | gyro: cf=42Hz, delay=4.8ms"""
_DLPF_CFG_2XHZ = 0x04
"""accel: cf=21Hz, delay=8.5ms | gyro: cf=20Hz, delay=8.3ms"""
_DLPF_CFG_10HZ = 0x05
"""accel: cf=10Hz, delay=13.8ms | gyro: cf=10Hz, delay=13.4ms"""
_DLPF_CFG_5HZ = 0x06
"""accel: cf=5Hz, delay=19.0ms | gyro: cf=5Hz, delay=18.6ms"""

# # Motion detection threshold register
# _MOTION_THRESH_REG = 0x1F

# # FIFO enable register
# _FIFO_ENABLE_REG = 0x23

# # FIFO enable bitmasks
# _FIFO_ENABLE_TEMP_MASK = ~0b10000000
# _FIFO_ENABLE_XG_MASK = ~0b01000000
# _FIFO_ENABLE_YG_MASK = ~0b00100000
# _FIFO_ENABLE_ZG_MASK = ~0b00010000
# _FIFO_ENABLE_A_MASK = ~0b00001000
# _FIFO_ENABLE_SLV2_MASK = ~0b00000100
# _FIFO_ENABLE_SLV1_MASK = ~0b00000010
# _FIFO_ENABLE_SLV0_MASK = ~0b00000001

# # FIFO enable options
# _FIFO_ENABLE_TEMP_MASK = 0b10000000
# _FIFO_ENABLE_XG = 0b01000000
# _FIFO_ENABLE_YG = 0b00100000
# _FIFO_ENABLE_ZG = 0b00010000
# _FIFO_ENABLE_A = 0b00001000
# _FIFO_ENABLE_SLV2 = 0b00000100
# _FIFO_ENABLE_SLV1 = 0b00000010
# _FIFO_ENABLE_SLV0 = 0b00000001 hwo t_int_tothe grave():
    # if this == true:
    # do something
    # else:
    # do something else
    # return
# _FIFO_DISABLE = 0b00000000

# # INT pin / bypass enable config register
# _INT_PIN_CFG_REG = 0x37
# _I2C_BYPASS_ENABLE_REG = 0x37

# # INT pin / bypass enable config bitmasks
# _INT_PIN_CFG_INT_LEVEL_MASK = ~0b10000000
# _INT_PIN_CFG__INT_OPEN_MASK = ~0b01000000
# _INT_PIN_CFG_LATCH_ENABLE_MASK = ~0b00100000
# _INT_PIN_CFG_READ_CLEAR_MASK = ~0b00010000
# _INT_PIN_CFG_FSYNC_INT_LEVEL_MASK = ~0b00001000
# _INT_PIN_CFG_FSYNC_INT_ENABLE_MASK = ~0b00000100
# _I2C_BYPASS_ENABLE_MASK = ~0b00000010

# # INT pin / bypass enable config options
# _INT_PIN_CFG_INT_LEVEL = 0b10000000
# _INT_PIN_CFG_INT_OPEN = 0b01000000
# _INT_PIN_CFG_LATCH_ENABLE = 0b00100000
# _INT_PIN_CFG_READ_CLEAR = 0b00010000
# _INT_PIN_CFG_FSYNC_INT_LEVEL = 0b00001000
# _INT_PIN_CFG_FSYNC_INT_ENABLE = 0b00000100
# _I2C_BYPASS_ENABLE = 0b00000010

# Int enable cfg register
_INT_ENABLE_CFG_REG = 0x38

# Int enable cfg bitmask
_INT_ENABLE_CFG_DATA_READY_ENABLE_MASK = ~0b00000001

# Int enable cfg options
_INT_ENABLE_CFG_DATA_READY_ENABLE = 0b00000001
_INT_ENABLE_CFG_DATA_READY_DISABLE = 0b00000000

# Int status register
_INT_STATUS_REG = 0x3A

# Int statuses
_INT_STATUS_WOM = 0b01000000
_INT_STATUS_FIFO_OVERFLOW = 0b00010000
_INT_STATUS_FSYNC = 0b00001000
_INT_STATUS_DMP = 0b00000010
_INT_STATUS_DATA_READY = 0b00000001

# Low power accel only clock cfg register
_LP_ACCEL_ONLY_CLK_CFG_REG = 0x1E

# Low power accel only clock cfg bitmask
_LP_ACCEL_ONLY_CLK_CFG_MASK = ~0b00001111

# Low power accel only clock cfg options
_LP_ACCEL_ONLY_CLK_CFG_0HZ24 = 0b00000000
_LP_ACCEL_ONLY_CLK_CFG_0HZ49 = 0b00000001
_LP_ACCEL_ONLY_CLK_CFG_0HZ98 = 0b00000010
_LP_ACCEL_ONLY_CLK_CFG_1HZ95 = 0b00000011
_LP_ACCEL_ONLY_CLK_CFG_3HZ91 = 0b00000100
_LP_ACCEL_ONLY_CLK_CFG_7HZ81 = 0b00000101
_LP_ACCEL_ONLY_CLK_CFG_15HZ63 = 0b00000110
_LP_ACCEL_ONLY_CLK_CFG_31HZ25 = 0b00000111
_LP_ACCEL_ONLY_CLK_CFG_62HZ50 = 0b00001000
_LP_ACCEL_ONLY_CLK_CFG_125HZ = 0b00001001
_LP_ACCEL_ONLY_CLK_CFG_250HZ = 0b00001010
_LP_ACCEL_ONLY_CLK_CFG_500HZ = 0b00001011

# Device id register
_WHO_AM_I_REG = 0x75

# Device id power-on-reset bitmask
_PWR_ON_RESET_VAL_BITMASK = 0b01111110

# Device id power-on-reset val
_PWR_ON_RESET_VAL_FULL = 0b01101000
_PWR_ON_RESET_VAL_TRIMMED = 0b110100

# Address
_MPU6050_ADDRESS = 0x68

_maxFails = 3

#Literal typing
_ENDIAN_TYPES = Literal["little", "big"]

def intFromBytes(x, endian: _ENDIAN_TYPES = "big", nbits=16, signed=True):
    y = int.from_bytes(x, endian)
    if not signed:
        return y

    neg_val_start = pow(2, nbits-1)
    if (y >= neg_val_start):
        return -(neg_val_start * 2 - y)
    
    return y
    

class MPU6050(object):     
    def __init__(self, i2c: I2C | SoftI2C, addr=_MPU6050_ADDRESS):
        # Checks any erorr would happen with I2C communication protocol.
        self._failCount = 0
        self._terminatingFailCount = 0
        
        # Initializing the I2C method for ESP32
        # Pin assignment:
        # SCL -> GPIO 22
        # SDA -> GPIO 21
        self.i2c = i2c
        
        # Initializing the I2C method for ESP8266
        # Pin assignment:
        # SCL -> GPIO 5
        # SDA -> GPIO 4
        # self.i2c = I2C(scl=Pin(5), sda=Pin(4))
        
        self.addr = addr
        self.awake = True
        try:
            # Wake up the MPU-6050 since it starts in sleep mode
            self.reset()
            self.sleep()
        except Exception as e:
            #print(i2c_err_str.format(self.addr))
            #print(error_msg)
            raise Exception(i2c_err_str.format(self.addr))
        self._accel_range = self.get_accel_range(True)
        self._gyro_range = self.get_gyro_range(True)

        self.bitmask_write(_DLPF_CFG_REG, _DLPF_CFG_MASK, _DLPF_CFG_9XHZ)
        self.dlpf_cf = _DLPF_CFG_9XHZ
        print(self.i2c.readfrom_mem(self.addr, _DLPF_CFG_REG, 1), " ", self.dlpf_cf)

    @classmethod
    def frompins(cls, scl: Pin, sda: Pin, freq=400000, softmode=False):
        if not softmode:
            i2c = I2C(scl=scl, sda=sda, freq=freq)
        else:
            i2c = SoftI2C(scl=scl, sda=sda, freq=freq)
        return cls(i2c)

    def reset(self):
        self.bitmask_write(_PWR_MGMT_1_REG, _PWR_MGMT_1_DEVICE_RESET_MASK, _PWR_MGMT_1_DEVICE_RESET)
        self.i2c.writeto_mem(self.addr, _PWR_MGMT_1_REG, bytearray([0x40]))
        self.awake = False

    def awaken(self):
        self.bitmask_write(_PWR_MGMT_1_REG, _PWR_MGMT_1_SLEEP_MASK, _PWR_MGMT_1_AWAKEN)
        self.awake = True

    def sleep(self):
        self.bitmask_write(_PWR_MGMT_1_REG, _PWR_MGMT_1_SLEEP_MASK, _PWR_MGMT_1_SLEEP)
        self.awake = False

    def enable_cycle(self):
        self.bitmask_write(_PWR_MGMT_1_REG, _PWR_MGMT_1_CYCLE_MASK, _PWR_MGMT_1_CYCLE_ENABLE)

    def disable_cycle(self):
        self.bitmask_write(_PWR_MGMT_1_REG, _PWR_MGMT_1_CYCLE_MASK, 0)

    def enable_accel_only_mode(self, value = 9):
        self.set_wake_control(value)
        self.bitmask_write(_PWR_MGMT_1_REG, _PWR_MGMT_1_LP_ACCEL_ONLY_CFG_MASK, _PWR_MGMT_1_LP_ACCEL_ONLY_CFG)
        self.bitmask_write(_PWR_MGMT_2_REG, _PWR_MGMT_2_LP_ACCEL_ONLY_CFG_MASK, _PWR_MGMT_2_LP_ACCEL_ONLY_CFG)
        self.sleep()

    def disable_accel_x(self):
        self.bitmask_write(_PWR_MGMT_2_REG, _PWR_MGMT_2_STBY_XA_MASK, _PWR_MGMT_2_STBY_XA_ENABLE)

    def disable_accel_y(self):
        self.bitmask_write(_PWR_MGMT_2_REG, _PWR_MGMT_2_STBY_YA_MASK, _PWR_MGMT_2_STBY_YA_ENABLE)

    def disable_accel_z(self):
        self.bitmask_write(_PWR_MGMT_2_REG, _PWR_MGMT_2_STBY_ZA_MASK, _PWR_MGMT_2_STBY_ZA_ENABLE)

    def disable_accel_all(self):
        self.bitmask_write(_PWR_MGMT_2_REG, _PWR_MGMT_2_STBY_XYZA_MASK, _PWR_MGMT_2_STBY_XYZA_ENABLE)

    def enable_accel_x(self):
        self.bitmask_write(_PWR_MGMT_2_REG, _PWR_MGMT_2_STBY_XA_MASK, _PWR_MGMT_2_STBY_DISABLE)

    def enable_accel_y(self):
        self.bitmask_write(_PWR_MGMT_2_REG, _PWR_MGMT_2_STBY_YA_MASK, _PWR_MGMT_2_STBY_DISABLE)

    def enable_accel_z(self):
        self.bitmask_write(_PWR_MGMT_2_REG, _PWR_MGMT_2_STBY_ZA_MASK, _PWR_MGMT_2_STBY_DISABLE)

    def enable_accel_all(self):
        self.bitmask_write(_PWR_MGMT_2_REG, _PWR_MGMT_2_STBY_XYZA_ENABLE, _PWR_MGMT_2_STBY_DISABLE)

    def disable_gyro_x(self):
        self.bitmask_write(_PWR_MGMT_2_REG, _PWR_MGMT_2_STBY_XG_MASK, _PWR_MGMT_2_STBY_XG_ENABLE)

    def disable_gyro_y(self):
        self.bitmask_write(_PWR_MGMT_2_REG, _PWR_MGMT_2_STBY_YG_MASK, _PWR_MGMT_2_STBY_YG_ENABLE)

    def disable_gyro_z(self):
        self.bitmask_write(_PWR_MGMT_2_REG, _PWR_MGMT_2_STBY_ZG_MASK, _PWR_MGMT_2_STBY_ZG_ENABLE)

    def disable_gyro_all(self):
        self.bitmask_write(_PWR_MGMT_2_REG, _PWR_MGMT_2_STBY_XYZG_MASK, _PWR_MGMT_2_STBY_XYZG_ENABLE)

    def enable_gyro_x(self):
        self.bitmask_write(_PWR_MGMT_2_REG, _PWR_MGMT_2_STBY_XG_MASK, _PWR_MGMT_2_STBY_DISABLE)

    def enable_gyro_y(self):
        self.bitmask_write(_PWR_MGMT_2_REG, _PWR_MGMT_2_STBY_YG_MASK, _PWR_MGMT_2_STBY_DISABLE)

    def enable_gyro_z(self):
        self.bitmask_write(_PWR_MGMT_2_REG, _PWR_MGMT_2_STBY_ZG_MASK, _PWR_MGMT_2_STBY_DISABLE)

    def enable_gyro_all(self):
        self.bitmask_write(_PWR_MGMT_2_REG, _PWR_MGMT_2_STBY_XYZG_ENABLE, _PWR_MGMT_2_STBY_DISABLE)

    def set_wake_control(self, value):
        """Sets the chip wake frequency to sample the accel data when in low power accel only mode

        Options:
        1. 0.24 Hz
        2. 0.49 Hz
        3. 0.98 Hz
        4. 1.95 Hz
        5. 3.91 Hz
        6. 7.81 Hz
        7. 15.63 Hz
        8. 31.25 Hz
        9. 62.50 Hz
        10. 125 Hz
        11. 250 Hz
        12. 500 Hz
        """
        value = value - 1
        if value < 0 or value >= 12:
            raise Exception("Invalid wake control value")
        
        self.bitmask_write(_LP_ACCEL_ONLY_CLK_CFG_REG, _LP_ACCEL_ONLY_CLK_CFG_MASK, value)

    def data_ready_int_enable(self):
        self.bitmask_write(_INT_ENABLE_CFG_REG, _INT_ENABLE_CFG_DATA_READY_ENABLE_MASK, _INT_ENABLE_CFG_DATA_READY_ENABLE)

    def is_data_ready(self):
        status = intFromBytes(self.read_register(_INT_STATUS_REG), signed=False)
        status = status & _INT_STATUS_DATA_READY
        return status == _INT_STATUS_DATA_READY

    def set_accel_only_clk_source(self, value):
        self.bitmask_write(_PWR_MGMT_1_REG, _PWR_MGMT_1_CLK_SELECT_MASK, value)

    def _readData(self, register):
        failCount = 0
        while failCount < _maxFails:
            try:
                sleep_ms(10)
                data = self.i2c.readfrom_mem(self.addr, register, 6)
                x = intFromBytes(data[0:2])
                y = intFromBytes(data[2:4])
                z = intFromBytes(data[4:6])
                return {"x": x, "y": y, "z": z}
            except:
                failCount = failCount + 1
                self._failCount = self._failCount + 1

        self._terminatingFailCount = self._terminatingFailCount + 1
        print(i2c_err_str.format(self.addr))
        return {"x": float("NaN"), "y": float("NaN"), "z": float("NaN")} 

    # Reads the temperature from the onboard temperature sensor of the MPU-6050.
    # Returns the temperature [degC].
    def read_temperature(self):
        try:
            rawData = self.i2c.readfrom_mem(self.addr, _TEMP_OUT0, 2)
            raw_temp = (intFromBytes(rawData, "big"))
        except:
            print(i2c_err_str.format(self.addr))
            return float("NaN")
        actual_temp = (raw_temp / 340) + 36.53
        return actual_temp

    # Sets the range of the accelerometer
    # accel_range : the range to set the accelerometer to. Using a pre-defined range is advised.
    def set_accel_range(self, accel_range):
        self.i2c.writeto_mem(self.addr, _ACCEL_CFG_REG, bytes([accel_range]))
        self._accel_range = accel_range

    # Gets the range the accelerometer is set to.
    # raw=True: Returns raw value from the ACCEL_CONFIG register
    # raw=False: Return integer: -1, 2, 4, 8 or 16. When it returns -1 something went wrong.
    def get_accel_range(self, raw = False):
        # Get the raw value
        raw_data = self.i2c.readfrom_mem(self.addr, _ACCEL_CFG_REG, 2)
        
        if raw is True:
            return raw_data[0]
        elif raw is False:
            if raw_data[0] == _ACCEL_CFG_FS_RNG_2G:
                return 2
            elif raw_data[0] == _ACCEL_CFG_FS_RNG_4G:
                return 4
            elif raw_data[0] == _ACCEL_CFG_FS_RNG_8G:
                return 8
            elif raw_data[0] == _ACCEL_CFG_FS_RNG_16G:
                return 16
            else:
                return -1

    # Reads and returns the AcX, AcY and AcZ values from the accelerometer.
    # Returns dictionary data in g or m/s^2 (g=False)
    def read_accel_data(self, g = False) -> dict[str, float]: 
        accel_data = self._readData(_ACCEL_XOUT0)
        accel_range = self._accel_range

        if accel_range == _ACCEL_CFG_FS_RNG_2G:
            scaler = _ACC_SCLR_2G
        elif accel_range == _ACCEL_CFG_FS_RNG_4G:
            scaler = _ACC_SCLR_4G
        elif accel_range == _ACCEL_CFG_FS_RNG_8G:
            scaler = _ACC_SCLR_8G
        elif accel_range == _ACCEL_CFG_FS_RNG_16G:
            scaler = _ACC_SCLR_16G
        else:
            print("Unkown range - scaler set to _ACC_SCLR_2G")
            scaler = _ACC_SCLR_2G

        temp = {
            "x": accel_data["x"] / scaler, 
            "y": accel_data["y"] / scaler, 
            "z": accel_data["z"] / scaler
        }

        if g is False:
            temp["x"] = temp["x"] * _GRAVITIY_MS2
            temp["y"] = temp["y"] * _GRAVITIY_MS2
            temp["z"] = temp["z"] * _GRAVITIY_MS2

        return temp

    def read_accel_abs(self, g=False):
        d=self.read_accel_data(g)
        return sqrt(d["x"]**2+d["y"]**2+d["z"]**2)

    def set_gyro_range(self, gyro_range):
        self.i2c.writeto_mem(self.addr, _GYRO_CFG_REG, bytes([gyro_range]))
        self._gyro_range = gyro_range

    # Gets the range the gyroscope is set to.
    # raw=True: return raw value from GYRO_CONFIG register
    # raw=False: return range in deg/s
    def get_gyro_range(self, raw = False):
        # Get the raw value
        raw_data = self.i2c.readfrom_mem(self.addr, _GYRO_CFG_REG, 2)

        if raw is True:
            return raw_data[0]
        elif raw is False:
            if raw_data[0] == _GYRO_CFG_FS_RNG_250DEG:
                return 250
            elif raw_data[0] == _GYRO_CFG_FS_RNG_500DEG:
                return 500
            elif raw_data[0] == _GYRO_CFG_FS_RNG_1000DEG:
                return 1000
            elif raw_data[0] == _GYRO_CFG_FS_RNG_2000DEG:
                return 2000
            else:
                return -1

    # Gets and returns the GyX, GyY and GyZ values from the gyroscope.
    # Returns the read values in a dictionary.
    def read_gyro_data(self):
        gyro_data = self._readData(_GYRO_XOUT0)
        gyro_range = self._gyro_range
        scaler = None
        if gyro_range == _GYRO_CFG_FS_RNG_250DEG:
            scaler = _GYR_SCLR_250DEG
        elif gyro_range == _GYRO_CFG_FS_RNG_500DEG:
            scaler = _GYR_SCLR_500DEG
        elif gyro_range == _GYRO_CFG_FS_RNG_1000DEG:
            scaler = _GYR_SCLR_1000DEG
        elif gyro_range == _GYRO_CFG_FS_RNG_2000DEG:
            scaler = _GYR_SCLR_2000DEG
        else:
            print("Unkown range - scaler set to _GYR_SCLR_250DEG")
            scaler = _GYR_SCLR_250DEG

        x = gyro_data["x"] / scaler
        y = gyro_data["y"] / scaler
        z = gyro_data["z"] / scaler

        return {"x": x, "y": y, "z": z}

    def read_angle(self): # returns radians. orientation matches silkscreen
        a=self.read_accel_data()
        x=atan2(a["y"],a["z"])
        y=atan2(-a["x"],a["z"])
        return {"x": x, "y": y}

    def read_register(self, register, nbytes = 1):
        return self.i2c.readfrom_mem(self.addr, register, nbytes)

    def bitmask_write(self, register, bitmask, data, nbytes = 1):
        current_val = ord(self.i2c.readfrom_mem(_MPU6050_ADDRESS, register, nbytes))
        current_val = (bitmask & current_val) | data
        self.i2c.writeto_mem(_MPU6050_ADDRESS, register, bytearray([current_val]))

    def bitmask_alter_cfg(self, register, bitmask, data, nbytes = 1):
        current_val = ord(self.read_register(register, nbytes))
        current_val = (bitmask & current_val) | data
        if not self.awake:
            self.awaken()
        self.i2c.writeto_mem(self.addr, register, bytearray([current_val]))
        self.sleep()

    def read_register_formatted(self, register, nbytes=1):
        res = int.from_bytes(self.read_register(register, nbytes))
        format_res = f"{res:0{nbytes*8}b}"
        return format_res
        
