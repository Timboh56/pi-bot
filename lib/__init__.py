"""Hardware classes for the robot.

    from lib import DistanceSensor, Imu, open_bus

    bus = open_bus(3)
    with DistanceSensor.open(bus) as distance, Imu.open(bus) as imu:
        print(distance.read_cm(), imu.heading())

Raspberry Pi libraries are only loaded when a device is opened, so this
package can be imported (and tested) on any computer.
"""

from .distance_sensor import DistanceSensor
from .errors import HardwareError, SensorNotReadyError, SensorTimeoutError
from .i2c import open_bus
from .imu import Imu
from .servo import Servo

__all__ = [
    "DistanceSensor",
    "HardwareError",
    "Imu",
    "SensorNotReadyError",
    "SensorTimeoutError",
    "Servo",
    "open_bus",
]
