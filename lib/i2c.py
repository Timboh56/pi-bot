"""I2C helpers shared by the sensor classes."""

from __future__ import annotations

import logging
import time
from typing import Any, Callable, Tuple, Type, TypeVar

from .errors import HardwareError, SensorNotReadyError

logger = logging.getLogger(__name__)

T = TypeVar("T")


def open_bus(number: int) -> Any:
    """Open an I2C bus. Open it once and pass it to every sensor on that bus.

    Bus 1 is the Pi's normal I2C (pins 3 and 5). Any other number needs the
    adafruit-extended-bus package, e.g. software bus 3 on the test bench.
    """
    if number == 1:
        import board
        return board.I2C()

    from adafruit_extended_bus import ExtendedI2C
    try:
        return ExtendedI2C(number)
    except (OSError, ValueError) as error:
        raise HardwareError(
            f"Couldn't open I2C bus {number}: {error}. Check the dtoverlay line in "
            "/boot/firmware/config.txt, and reboot after changing it."
        ) from error


def start_with_retries(
    start: Callable[[], T],
    name: str,
    transient_errors: Tuple[Type[Exception], ...],
    tries: int = 5,
    delay_s: float = 1.0,
) -> T:
    """Call `start` until it works, or raise SensorNotReadyError after `tries`."""
    if tries < 1:
        raise ValueError("tries must be at least 1")
    for attempt in range(1, tries + 1):
        try:
            return start()
        except transient_errors as error:
            logger.warning("%s not ready (try %d/%d): %s", name, attempt, tries, error)
            if attempt == tries:
                raise SensorNotReadyError(
                    f"Couldn't start the {name} after {tries} tries: {error}. "
                    "Check the wiring and run i2cdetect."
                ) from error
            time.sleep(delay_s)
    raise AssertionError("unreachable")
