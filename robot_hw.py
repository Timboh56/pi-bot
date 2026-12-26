"""
robot_hw.py - hardware layer for the Pi Zero 2 W rover.

Drives the two DC motors through the Adafruit DC & Stepper Motor HAT,
takes photos with the Pi camera, and (optionally) reads a VL53L1X
distance sensor so the robot can stop itself before hitting things.

Safety rules built in:
  * Every move is time-limited (MAX_DRIVE_SECONDS) and always ends with stop().
  * If the distance sensor is installed, forward moves stop automatically
    when something is closer than STOP_DISTANCE_CM.
  * Any error or Ctrl+C stops the motors.

Run this file directly to test the motors and calibrate turning:
    python robot_hw.py
"""

import io
import time

import board
from adafruit_motorkit import MotorKit

# ---------------- settings you may need to tweak ----------------
LEFT_MOTOR = 1            # which HAT terminal (M1..M4) the left motor is on
RIGHT_MOTOR = 2           # which HAT terminal the right motor is on
INVERT_LEFT = False       # flip if the left wheel spins backwards on "forward"
INVERT_RIGHT = False      # flip if the right wheel spins backwards on "forward"
DRIVE_SPEED = 0.6         # 0.0 - 1.0 motor power for driving
TURN_SPEED = 0.5          # 0.0 - 1.0 motor power for turning in place
SECONDS_PER_90_DEG = 0.55 # calibrate with `python robot_hw.py`
MAX_DRIVE_SECONDS = 2.0   # longest single move the AI is allowed
STOP_DISTANCE_CM = 15     # auto-stop distance for forward moves
PHOTO_SIZE = (640, 480)   # small photos = faster uploads, still plenty for Claude
CAMERA_UPSIDE_DOWN = True # flips the picture 180 degrees (camera mounted upside down)
# ----------------------------------------------------------------


class Robot:
    def __init__(self, use_camera=True):
        i2c = board.I2C()
        self.kit = MotorKit(i2c=i2c)
        self.left = getattr(self.kit, f"motor{LEFT_MOTOR}")
        self.right = getattr(self.kit, f"motor{RIGHT_MOTOR}")
        self.stop()

        # Optional distance sensor
        self.tof = None
        try:
            import adafruit_vl53l1x
            self.tof = adafruit_vl53l1x.VL53L1X(i2c)
            self.tof.distance_mode = 2  # long range
            self.tof.timing_budget = 50
            self.tof.start_ranging()
            print("Distance sensor found.")
        except Exception as e:  # not installed / not wired - that's fine
            print(f"No distance sensor ({e.__class__.__name__}); continuing without it.")

        # Camera
        self.cam = None
        if use_camera:
            from libcamera import Transform
            from picamera2 import Picamera2
            flip = Transform(hflip=1, vflip=1) if CAMERA_UPSIDE_DOWN else Transform()
            self.cam = Picamera2()
            self.cam.configure(self.cam.create_still_configuration(
                main={"size": PHOTO_SIZE}, transform=flip))
            self.cam.start()
            time.sleep(1.5)  # let exposure settle

    # ---------- low level ----------
    def _set(self, left, right):
        self.left.throttle = -left if INVERT_LEFT else left
        self.right.throttle = -right if INVERT_RIGHT else right

    def stop(self):
        self.left.throttle = 0
        self.right.throttle = 0

    def distance_cm(self):
        """Distance to whatever is in front, in cm, or None if unknown/out of range."""
        if not self.tof:
            return None
        deadline = time.monotonic() + 0.2
        while not self.tof.data_ready and time.monotonic() < deadline:
            time.sleep(0.005)
        if not self.tof.data_ready:
            return None
        d = self.tof.distance
        self.tof.clear_interrupt()
        return d

    # ---------- actions the AI can use ----------
    def drive(self, direction, seconds):
        """Drive 'forward' or 'backward' for up to MAX_DRIVE_SECONDS. Returns a report."""
        seconds = max(0.05, min(float(seconds), MAX_DRIVE_SECONDS))
        sign = 1 if direction == "forward" else -1
        start = time.monotonic()
        try:
            self._set(sign * DRIVE_SPEED, sign * DRIVE_SPEED)
            while time.monotonic() - start < seconds:
                if sign > 0:
                    d = self.distance_cm()
                    if d is not None and d < STOP_DISTANCE_CM:
                        self.stop()
                        return (f"Stopped early after {time.monotonic() - start:.2f}s: "
                                f"obstacle {d:.0f} cm ahead.")
                time.sleep(0.03)
        finally:
            self.stop()
        return f"Drove {direction} for {seconds:.2f}s."

    def turn(self, direction, degrees):
        """Spin in place 'left' or 'right' by roughly `degrees` (max 180)."""
        degrees = max(1.0, min(float(degrees), 180.0))
        seconds = SECONDS_PER_90_DEG * degrees / 90.0
        sign = 1 if direction == "right" else -1
        try:
            self._set(sign * TURN_SPEED, -sign * TURN_SPEED)
            time.sleep(seconds)
        finally:
            self.stop()
        return f"Turned {direction} about {degrees:.0f} degrees."

    def look(self):
        """Take a photo. Returns JPEG bytes."""
        if not self.cam:
            raise RuntimeError("Camera not enabled")
        buf = io.BytesIO()
        self.cam.capture_file(buf, format="jpeg")
        return buf.getvalue()

    def close(self):
        self.stop()
        if self.cam:
            self.cam.stop()


# ---------- manual test / calibration ----------
if __name__ == "__main__":
    print("Put the robot on the floor with some space around it.")
    r = Robot(use_camera=False)
    try:
        input("Press Enter to drive forward 1 second...")
        print(r.drive("forward", 1))
        input("Press Enter to drive backward 1 second...")
        print(r.drive("backward", 1))
        input("Press Enter to turn right 90 degrees...")
        print(r.turn("right", 90))
        print("\nIf a wheel went the wrong way, flip INVERT_LEFT / INVERT_RIGHT.")
        print("If the turn was more or less than 90 degrees, adjust SECONDS_PER_90_DEG.")
        print("Distance reading:", r.distance_cm())
    finally:
        r.close()
