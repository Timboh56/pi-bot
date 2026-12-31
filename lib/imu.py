"""BNO085 orientation sensor (IMU)."""

from __future__ import annotations

import math
import time
from typing import Any, Optional, Sequence

from .errors import SensorTimeoutError
from .i2c import start_with_retries

_STARTUP_S = 0.5        # the BNO085 needs a moment before it accepts requests
_POLL_S = 0.01
_MAX_AGE_S = 0.2        # reports arrive every 0.05 s, so older than this is stale


def wrap_degrees(angle: float) -> float:
    """Convert any angle to the same direction in the range -180 <= angle < 180."""
    return (angle + 180.0) % 360.0 - 180.0


def _heading_from_quaternion(x: float, y: float, z: float, w: float) -> float:
    return math.degrees(math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))


def _is_rotation(reading: Sequence[float]) -> bool:
    """False for the placeholder the driver returns before the first real report."""
    return len(reading) == 4 and abs(sum(v * v for v in reading) - 1.0) < 0.1


class Imu:
    """Tells you which way the robot is facing, in degrees.

    Headings increase counter-clockwise (turning left) seen from above, with
    the sensor mounted flat, chip side up. They are relative to where the
    sensor started or was last zeroed, not to north, and drift slowly.

    Use `Imu.open(bus)` on the robot. The constructor takes an already started
    driver, so tests can pass in a fake one.

    Not thread-safe: read each sensor from one thread only.
    """

    def __init__(self, driver: Any) -> None:
        self._driver = driver
        self._zero = 0.0
        self._report: Optional[Sequence[float]] = None
        self._report_time = -math.inf

    @classmethod
    def open(cls, bus: Any) -> Imu:
        """Connect and turn on heading reports."""
        from adafruit_bno08x import BNO_REPORT_GAME_ROTATION_VECTOR, PacketError
        from adafruit_bno08x.i2c import BNO08X_I2C

        def start() -> Any:
            driver = BNO08X_I2C(bus)
            time.sleep(_STARTUP_S)
            driver.enable_feature(BNO_REPORT_GAME_ROTATION_VECTOR)
            return driver

        return cls(start_with_retries(
            start, "BNO085 IMU",
            (RuntimeError, OSError, ValueError, KeyError, PacketError)))

    def heading(self, timeout_s: float = 0.5) -> float:
        """Current heading, from -180 up to (not including) 180 degrees.

        Raises SensorTimeoutError if the sensor stops sending reports.
        """
        return wrap_degrees(self._raw_heading(timeout_s) - self._zero)

    def zero(self) -> None:
        """Make the direction the robot is facing now heading 0."""
        self._zero = self._raw_heading()

    def turned_since(self, start: float) -> float:
        """Degrees turned since the heading `start`: positive left, negative right.

        This is the shortest way round, so it can't tell a 190 degree left turn
        from a 170 degree right turn.
        """
        return wrap_degrees(self.heading() - start)

    def close(self) -> None:
        """Nothing to shut down; here so every device is used the same way."""

    def __enter__(self) -> Imu:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def _raw_heading(self, timeout_s: float = 0.5) -> float:
        deadline = time.monotonic() + timeout_s
        last_error: Optional[Exception] = None

        while True:
            try:
                report = self._driver.game_quaternion
                # If the sensor goes quiet, the driver keeps returning its last
                # report. Each new report is a new object, so `is not` spots
                # fresh ones even when the robot is still and the values match.
                if report is not self._report and _is_rotation(report):
                    self._report = report
                    self._report_time = time.monotonic()
            except (RuntimeError, OSError, KeyError) as error:
                last_error = error          # a missed reading: try again

            now = time.monotonic()
            if self._report is not None and now - self._report_time <= _MAX_AGE_S:
                return _heading_from_quaternion(*self._report)
            if now >= deadline:
                raise SensorTimeoutError(
                    f"No fresh heading from the IMU for {timeout_s} s"
                ) from last_error
            time.sleep(_POLL_S)
