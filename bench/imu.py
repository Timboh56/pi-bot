"""
bench/imu.py - show the BNO085 orientation sensor's heading live.

Wiring (Pi off while connecting) - software I2C bus 3, which handles the
BNO085's "clock stretching" far better than the Pi's built-in I2C:
  BNO085 VIN -> pin 1 (3.3V)   NOT pins 2 or 4 (those are 5V)
  BNO085 SDA -> pin 16 (GPIO 23)
  BNO085 SCL -> pin 18 (GPIO 24)
  BNO085 GND -> pin 9 (GND)
Needs this line in /boot/firmware/config.txt (then reboot):
  dtoverlay=i2c-gpio,bus=3,i2c_gpio_sda=23,i2c_gpio_scl=24,i2c_gpio_delay_us=2
and:  pip install adafruit-circuitpython-bno08x adafruit-extended-bus

To use the normal I2C pins (3 and 5) instead, set I2C_BUS = 1 below.

Check it's detected first:  i2cdetect -y 3   (should show 4a)
Run from the repo's main folder:  python -m bench.imu      (Ctrl+C to stop)

The heading starts at 0 wherever the sensor points when the script starts.
A quarter turn should change it by about 90 degrees: up when turning left,
down when turning right.
"""

import time

from lib import HardwareError, Imu, SensorTimeoutError, open_bus

I2C_BUS = 3      # 3 = software I2C on pins 16/18; 1 = the normal I2C pins 3/5


def main():
    with Imu.open(open_bus(I2C_BUS)) as imu:
        imu.zero()
        print("Sensor ready. Turn it slowly. Ctrl+C to stop.")
        while True:
            try:
                print(f"Heading: {imu.heading():7.1f} degrees   ", end="\r")
            except SensorTimeoutError as error:
                print(f"\n{error}. Still trying...")
            time.sleep(0.1)


if __name__ == "__main__":
    try:
        main()
    except HardwareError as error:
        raise SystemExit(str(error))
    except KeyboardInterrupt:
        print("\nStopped.")
