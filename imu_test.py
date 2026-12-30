"""
imu_test.py - show the BNO085 orientation sensor's heading live.

Wiring (Pi off while connecting) - software I2C bus 3, which handles the
BNO085's "clock stretching" far better than the Pi's built-in I2C:
  BNO085 VIN -> pin 1 (3.3V)   NOT pins 2 or 4 (those are 5V)
  BNO085 SDA -> pin 16 (GPIO 23)
  BNO085 SCL -> pin 18 (GPIO 24)
  BNO085 GND -> pin 9 (GND)
Needs this line in /boot/firmware/config.txt (then reboot):
  dtoverlay=i2c-gpio,bus=3,i2c_gpio_sda=23,i2c_gpio_scl=24,i2c_gpio_delay_us=2
and:  pip install adafruit-extended-bus

To use the normal I2C pins (3 and 5) instead, set I2C_BUS = 1 below.

Check it's detected first:  i2cdetect -y 3   (should show 4a)
Run:  python imu_test.py      (Ctrl+C to stop)

The heading starts at about 0 wherever the sensor points when the script
starts. A quarter turn should change it by about 90 degrees.
"""

import math
import time

from adafruit_bno08x import BNO_REPORT_GAME_ROTATION_VECTOR
from adafruit_bno08x.i2c import BNO08X_I2C

I2C_BUS = 3      # 3 = software I2C on pins 16/18; 1 = the normal I2C pins 3/5
TRIES = 5


def start_sensor():
    """Connect to the BNO085 and turn on heading reports, retrying if it's slow.

    On a Raspberry Pi the BNO085 sometimes misses the first request (it's
    still starting up, or the Pi was busy), so we wait and try again.
    """
    if I2C_BUS == 1:
        import board
        i2c = board.I2C()                       # speed comes from config.txt
    else:
        from adafruit_extended_bus import ExtendedI2C
        i2c = ExtendedI2C(I2C_BUS)
    last_error = None
    for attempt in range(1, TRIES + 1):
        try:
            bno = BNO08X_I2C(i2c)
            time.sleep(0.5)                     # let the sensor finish starting up
            bno.enable_feature(BNO_REPORT_GAME_ROTATION_VECTOR)
            return bno
        except (RuntimeError, OSError, ValueError) as e:
            last_error = e
            print(f"Sensor not ready (try {attempt}/{TRIES}): {e}. Retrying...")
            time.sleep(1.0)
    raise SystemExit(f"Couldn't start the BNO085 after {TRIES} tries: {last_error}\n"
                     f"Check the wiring, that 'i2cdetect -y {I2C_BUS}' shows 4a, and that the "
                     "Pi was rebooted after changing config.txt.")


bno = start_sensor()
print("Sensor ready. Turn it slowly. Ctrl+C to stop.")
try:
    while True:
        try:
            x, y, z, w = bno.game_quaternion
        except (RuntimeError, OSError, KeyError):
            time.sleep(0.05)                    # skip a missed reading
            continue
        heading = math.degrees(math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))
        print(f"Heading: {heading:7.1f} degrees   ", end="\r")
        time.sleep(0.1)
except KeyboardInterrupt:
    print("\nStopped.")
