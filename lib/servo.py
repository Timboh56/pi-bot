"""Hobby servo, such as the MG90S."""

from __future__ import annotations

from typing import Any

_TRAVEL_DEG = 90.0      # an MG90S turns this far each way from its centre


class Servo:
    """A servo positioned in degrees, where 0 is the centre.

    Use `Servo.from_gpio(pin)` for a servo wired straight to the Pi. The
    constructor takes any driver with a settable `angle` in degrees from the
    centre (None = stop driving the servo) and a `close()` method. A servo
    board such as the PCA9685 can be added that way, as can fakes for tests.

    Set `inverted` for a servo mounted as a mirror image of another, so the
    same angle moves both the same way.
    """

    def __init__(
        self,
        driver: Any,
        min_angle: float = -_TRAVEL_DEG,
        max_angle: float = _TRAVEL_DEG,
        inverted: bool = False,
    ) -> None:
        if not -_TRAVEL_DEG <= min_angle < max_angle <= _TRAVEL_DEG:
            raise ValueError(
                f"Limits must satisfy -{_TRAVEL_DEG:g} <= min < max <= {_TRAVEL_DEG:g}, "
                f"got {min_angle} and {max_angle}")
        self._driver = driver
        self._min_angle = min_angle
        self._max_angle = max_angle
        self._inverted = inverted

    @classmethod
    def from_gpio(
        cls,
        pin: int,
        min_angle: float = -_TRAVEL_DEG,
        max_angle: float = _TRAVEL_DEG,
        inverted: bool = False,
        min_pulse_s: float = 0.0005,
        max_pulse_s: float = 0.0025,
    ) -> Servo:
        """Open a servo on a GPIO pin. It doesn't move until you tell it to.

        If the servo buzzes or strains at either end, try pulses of 0.0006 and
        0.0024.
        """
        from gpiozero import AngularServo

        driver = AngularServo(
            pin,
            initial_angle=None,     # gpiozero would otherwise jump to 0 straight away
            min_angle=-_TRAVEL_DEG,
            max_angle=_TRAVEL_DEG,
            min_pulse_width=min_pulse_s,
            max_pulse_width=max_pulse_s,
        )
        try:
            return cls(driver, min_angle, max_angle, inverted)
        except ValueError:
            driver.close()
            raise

    def move_to(self, angle: float) -> None:
        """Start moving to `angle`. Returns at once, before the servo gets there.

        Raises ValueError outside the servo's limits.
        """
        if not self._min_angle <= angle <= self._max_angle:
            raise ValueError(
                f"Angle {angle} is outside {self._min_angle} to {self._max_angle}")
        self._driver.angle = -angle if self._inverted else angle

    def center(self) -> None:
        """Move to 0 degrees."""
        self.move_to(0.0)

    def detach(self) -> None:
        """Stop driving the servo, so it goes quiet and can be turned by hand."""
        self._driver.angle = None

    def close(self) -> None:
        """Release the servo and its pin."""
        self.detach()
        self._driver.close()

    def __enter__(self) -> Servo:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
