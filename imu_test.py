"""
imu_test.py - show the BNO085 orientation sensor's heading live.

Wiring (Pi off while connecting):
  BNO085 VIN -> pin 1 (3.3V)   NOT pins 2 or 4 (those are 5V)
  BNO085 SDA -> pin 3
  BNO085 SCL -> pin 5
  BNO085 GND -> pin 9 (GND)

Check it's detected first:  i2cdetect -y 1   (should show 4a)
Run:  python imu_test.py      (Ctrl+C to stop)

The heading starts at about 0 wherever the sensor points when the script
starts. A quarter turn should change it by about 90 degrees.
"""

import math
import time

import board
import busio
from adafruit_bno08x import BNO_REPORT_GAME_ROTATION_VECTOR
from adafruit_bno08x.i2c import BNO08X_I2C

i2c = busio.I2C(board.SCL, board.SDA, frequency=400000)
bno = BNO08X_I2C(i2c)
bno.enable_feature(BNO_REPORT_GAME_ROTATION_VECTOR)

print("Turn the sensor slowly. Ctrl+C to stop.")
try:
    while True:
        x, y, z, w = bno.game_quaternion
        heading = math.degrees(math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))
        print(f"Heading: {heading:7.1f} degrees   ", end="\r")
        time.sleep(0.1)
except KeyboardInterrupt:
    print("\nStopped.")
