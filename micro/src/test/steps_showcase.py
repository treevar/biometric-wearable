"""Temporary USB showcase, for the tested WHO_AM_I 0x74 wrist board."""
from machine import I2C, Pin
from time import sleep_ms, ticks_add, ticks_diff, ticks_ms

from stepcounter import StepCounter


ADDRESS = 0x68
IDENTITY = 0x74
UPDATE_STEPS = 30
DURATION_MS = 80_000
SAMPLE_MS = 20


def initialize(bus):
    if bus.readfrom_mem(ADDRESS, 0x75, 1)[0] != IDENTITY:
        raise RuntimeError('Expected wrist motion sensor identity 0x74')
    bus.writeto_mem(ADDRESS, 0x6B, b'\x80')
    ready = ticks_add(ticks_ms(), 2000)
    while ticks_diff(ready, ticks_ms()) > 0:
        sleep_ms(50)
        try:
            if bus.readfrom_mem(ADDRESS, 0x75, 1)[0] == IDENTITY:
                break
        except OSError:
            continue
    else:
        raise RuntimeError('Wrist motion sensor did not restart')
    bus.writeto_mem(ADDRESS, 0x6B, b'\x01')  # wake
    bus.writeto_mem(ADDRESS, 0x6C, b'\x07')  # disable gyro
    sleep_ms(20)
    bus.writeto_mem(ADDRESS, 0x19, b'\x13')  # 50 Hz
    bus.writeto_mem(ADDRESS, 0x1C, b'\x08')  # ±4 g
    bus.writeto_mem(ADDRESS, 0x1D, b'\x04')  # accel low-pass filter
    sleep_ms(50)


def axis_g(high, low):
    value = (high << 8) | low
    return (value - 65536 if value & 0x8000 else value) / 8192.0


def run():
    bus = I2C(0, sda=Pin(6), scl=Pin(7), freq=100_000)
    initialize(bus)
    counter = StepCounter()
    last_sent = 0
    start = ticks_ms()
    next_sample = start
    last_sample = start
    print('WRISTLY_STEPS START 0')
    while ticks_diff(ticks_ms(), start) < DURATION_MS:
        wait = ticks_diff(next_sample, ticks_ms())
        if wait > 0:
            sleep_ms(wait)
        now = ticks_ms()
        next_sample = ticks_add(next_sample, SAMPLE_MS)
        if ticks_diff(now, next_sample) > SAMPLE_MS:
            next_sample = ticks_add(now, SAMPLE_MS)
        try:
            raw = bus.readfrom_mem(ADDRESS, 0x3B, 6)
        except OSError:
            if ticks_diff(now, last_sample) > 250:
                raise RuntimeError('Lost contact with the motion sensor')
            continue
        last_sample = now
        total = counter.add_sample(ticks_diff(now, start), axis_g(raw[0], raw[1]),
                                   axis_g(raw[2], raw[3]), axis_g(raw[4], raw[5]))
        if total - last_sent >= UPDATE_STEPS:
            last_sent = total
            print('WRISTLY_STEPS UPDATE %d' % total)
    print('WRISTLY_STEPS DONE %d' % counter.total_steps)


try:
    run()
except Exception as error:
    print('WRISTLY_STEPS ERROR %s' % error)
