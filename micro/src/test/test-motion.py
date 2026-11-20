import time
from machine import I2C, Pin
from mpu6050 import MPU6050
from motion import MotionTracker

# Adjust to match your XIAO ESP32-C3 wiring
SDA_PIN = 6
SCL_PIN = 7
I2C_FREQ = 400_000
EPOCH_MS = 10_000  # Set to 60_000 for 1-minute epochs

i2c = I2C(0, scl=Pin(SCL_PIN), sda=Pin(SDA_PIN), freq=I2C_FREQ)
print("I2C scan:", [hex(a) for a in i2c.scan()])

imu = MPU6050(i2c)
motion = MotionTracker(
    imu,
    period_ms=50,
    max_g=0.2,
    noise_floor_g=0.03,
    event_thresh_g=0.11,
    event_cooldown_ms=400,
)

motion.start(timer_id=0)
next_epoch = time.ticks_add(time.ticks_ms(), EPOCH_MS)

print("MotionTracker running (epoch = {}s). Ctrl+C to stop.".format(EPOCH_MS // 1000))
print("dyn_g  | level | counts | bar")
print("-------+-------+--------+---------------------")

try:
    while True:
        now = time.ticks_ms()
        if time.ticks_diff(now, next_epoch) >= 0:
            lvl, cnt = motion.pop_epoch()
            print(">>> EPOCH POP: level={:.3f}, counts={}".format(lvl, cnt))
            next_epoch = time.ticks_add(now, EPOCH_MS)

        lvl = motion.level
        bar_len = int(lvl * 20)
        bar = "#" * bar_len + "-" * (20 - bar_len)
        print(
            "{:6.3f} | {:5.2f} | {:6d} | [{}]".format(
                motion.dyn_g,
                lvl,
                motion.counts,
                bar,
            )
        )
        time.sleep_ms(250)
except KeyboardInterrupt:
    pass
finally:
    motion.stop()
    lvl, cnt = motion.pop_epoch()
    print("\nStopped. Final pop_epoch(): level={:.3f}, counts={}".format(lvl, cnt))