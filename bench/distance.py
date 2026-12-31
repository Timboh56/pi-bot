"""
bench/distance.py - live readings from the VL53L1X distance sensor.

Wiring (Pi off while connecting):
  Easiest: plug a Qwiic cable from the BNO085's spare socket into the
  VL53L1X (daisy-chain). It then shares the BNO085's bus - bus 3 on the
  test bench (pins 16/18), so I2C_BUS = 3 below.
  On its own on the normal I2C pins (1, 3, 5, 9)? Set I2C_BUS = 1.

Check it's detected first:  i2cdetect -y 3   (should show 29, plus 4a for the BNO085)
Install once:  pip install adafruit-circuitpython-vl53l1x adafruit-extended-bus
Run from the repo's main folder:  python -m bench.distance      (Ctrl+C to stop)

Point it at a wall or your hand. Range is about 4 cm to 3-4 m; "--" means
nothing is in range (or too dark/shiny to measure).
"""

from lib import DistanceSensor, HardwareError, SensorTimeoutError, open_bus

I2C_BUS = 3        # 3 = software I2C on pins 16/18 (shared with the BNO085); 1 = pins 3/5
LONG_RANGE = True  # True: up to ~3.5 m. False: shorter range but better in bright light
BAR_MAX_CM = 200   # length of the bar graph scale
STOP_CM = 15       # show a warning when something is closer than this


def describe(cm):
    """One line of text for a reading, with a bar graph."""
    if cm is None:
        return f"   -- cm  {'':40}"
    bar = "#" * int(min(cm, BAR_MAX_CM) / BAR_MAX_CM * 40)
    warning = f"  << STOP (closer than {STOP_CM} cm)" if cm < STOP_CM else ""
    return f"{cm:5.1f} cm  {bar:<40}{warning}"


def main():
    with DistanceSensor.open(open_bus(I2C_BUS), long_range=LONG_RANGE) as sensor:
        print("Measuring. Move your hand in front of the sensor. Ctrl+C to stop.\n")
        while True:
            try:
                print(f"{describe(sensor.read_cm()):<85}", end="\r")
            except SensorTimeoutError as error:
                print(f"\n{error}. Still trying...")


if __name__ == "__main__":
    try:
        main()
    except HardwareError as error:
        raise SystemExit(str(error))
    except KeyboardInterrupt:
        print("\nStopped.")
