"""VL53L1X time-of-flight distance sensor."""

from __future__ import annotations

import time
from typing import Any, Optional

from .errors import SensorTimeoutError
from .i2c import start_with_retries

_SHORT_RANGE = 1
_LONG_RANGE = 2
_TIMING_BUDGET_MS = 50      # time spent per measurement: 50 is a good balance
_POLL_S = 0.005
_MAX_WAITING_AGE_S = 0.2    # an unread measurement older than this is thrown away


class DistanceSensor:
    """Measures the distance to whatever is in front, in centimetres.

    Use `DistanceSensor.open(bus)` on the robot. The constructor takes an
    already started driver, so tests can pass in a fake one.

    Not thread-safe: read each sensor from one thread only.
    """

    def __init__(self, driver: Any) -> None:
        self._driver = driver
        self._last_read = time.monotonic()

    @classmethod
    def open(cls, bus: Any, long_range: bool = True) -> DistanceSensor:
        """Connect and start measuring.

        Long range reaches about 3.5 m. Short range reaches about 1.3 m but
        copes better with bright light.
        """
        import adafruit_vl53l1x

        def start() -> Any:
            driver = adafruit_vl53l1x.VL53L1X(bus)
            driver.distance_mode = _LONG_RANGE if long_range else _SHORT_RANGE
            driver.timing_budget = _TIMING_BUDGET_MS
            driver.start_ranging()
            return driver

        return cls(start_with_retries(
            start, "VL53L1X distance sensor", (RuntimeError, OSError, ValueError)))

    def read_cm(self, timeout_s: float = 0.5) -> Optional[float]:
        """Wait for the next measurement and return it.

        None means the sensor is working but has no valid target: nothing is in
        range, or the surface is too dark or shiny to measure. If the sensor
        stops responding, this raises SensorTimeoutError instead, so a failed
        sensor can't be mistaken for a clear path.
        """
        now = time.monotonic()
        deadline = now + timeout_s
        discard_waiting = now - self._last_read > _MAX_WAITING_AGE_S
        last_error: Optional[OSError] = None

        while True:
            try:
                if self._driver.data_ready:
                    distance = self._driver.distance
                    self._driver.clear_interrupt()
                    if not discard_waiting:
                        self._last_read = time.monotonic()
                        return distance
                    discard_waiting = False
            except OSError as error:        # a glitch on the bus: try again
                last_error = error
            if time.monotonic() >= deadline:
                raise SensorTimeoutError(
                    f"No reading from the distance sensor for {timeout_s} s"
                ) from last_error
            time.sleep(_POLL_S)

    def is_closer_than(self, limit_cm: float) -> bool:
        """True if something is measured closer than `limit_cm`.

        Raises SensorTimeoutError if the sensor stops responding.
        """
        distance = self.read_cm()
        return distance is not None and distance < limit_cm

    def close(self) -> None:
        """Stop measuring."""
        self._driver.stop_ranging()

    def __enter__(self) -> DistanceSensor:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
