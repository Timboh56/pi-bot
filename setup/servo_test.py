"""
servo_test.py - sweep two MG90S servos wired straight to the Pi.

Wiring (Pi off while connecting):
  Servo 1 orange -> pin 12 (GPIO 18)    Servo 2 orange -> pin 33 (GPIO 13)
  Both red       -> breadboard + rail (AA pack +)
  Both brown     -> breadboard - rail (AA pack -)
  Pi pin 6 (GND) -> breadboard - rail   (shared ground - needed!)

Run:  python servo_test.py
"""

from time import sleep

from gpiozero import AngularServo

# Pulse widths for MG90S. If a servo buzzes or strains at either end,
# change these to 0.0006 and 0.0024.
MIN_PULSE = 0.0005
MAX_PULSE = 0.0025

s1 = AngularServo(18, min_angle=-90, max_angle=90,
                  min_pulse_width=MIN_PULSE, max_pulse_width=MAX_PULSE)
s2 = AngularServo(13, min_angle=-90, max_angle=90,
                  min_pulse_width=MIN_PULSE, max_pulse_width=MAX_PULSE)

try:
    for angle in (-90, -45, 0, 45, 90, 0):
        print("Angle:", angle)
        s1.angle = angle
        s2.angle = -angle      # servo 2 sweeps the opposite way
        sleep(1)
finally:
    s1.detach()                # let go, so they stop buzzing
    s2.detach()
    print("Done.")
