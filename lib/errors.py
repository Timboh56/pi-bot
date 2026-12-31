"""Errors raised by the hardware classes. Catch HardwareError to handle them all."""


class HardwareError(Exception):
    """Base class for every hardware problem reported by this package."""


class SensorNotReadyError(HardwareError):
    """A sensor could not be started."""


class SensorTimeoutError(HardwareError):
    """A running sensor stopped giving fresh readings."""
