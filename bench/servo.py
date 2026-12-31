"""
bench/servo.py - sweep two MG90S servos wired straight to the Pi.

Wiring (Pi off while connecting):
  Servo 1 orange -> pin 12 (GPIO 18)    Servo 2 orange -> pin 33 (GPIO 13)
  Both red       -> breadboard + rail (AA pack +)
  Both brown     -> breadboard - rail (AA pack -)
  Pi pin 6 (GND) -> breadboard - rail   (shared ground - needed!)

Run from the repo's main folder:  python -m bench.servo      (Ctrl+C to stop)
"""

from time import sleep

from lib import Servo

SERVO_1_PIN = 18
SERVO_2_PIN = 13

# Pulse widths for MG90S. If a servo buzzes or strains at either end,
# change these to 0.0006 and 0.0024.
MIN_PULSE = 0.0005
MAX_PULSE = 0.0025


def main():
    pulses = {"min_pulse_s": MIN_PULSE, "max_pulse_s": MAX_PULSE}
    with Servo.from_gpio(SERVO_1_PIN, **pulses) as servo_1, \
            Servo.from_gpio(SERVO_2_PIN, inverted=True, **pulses) as servo_2:
        for angle in (-90, -45, 0, 45, 90, 0):
            print("Angle:", angle)
            servo_1.move_to(angle)
            servo_2.move_to(angle)      # inverted, so it sweeps the opposite way
            sleep(1)
    print("Done.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
