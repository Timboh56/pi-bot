import unittest
from unittest import mock

from lib.errors import HardwareError, SensorNotReadyError
from lib.i2c import open_bus, start_with_retries
from tests.fakes import fake_module, use_fake_clock, use_fake_modules


class OpenBusTest(unittest.TestCase):
    def test_bus_1_uses_the_normal_pins(self):
        use_fake_modules(self, fake_module("board", I2C=lambda: "normal bus"))
        self.assertEqual(open_bus(1), "normal bus")

    def test_other_numbers_use_the_extended_bus(self):
        extended = mock.Mock(return_value="bus 3")
        use_fake_modules(self, fake_module("adafruit_extended_bus", ExtendedI2C=extended))
        self.assertEqual(open_bus(3), "bus 3")
        extended.assert_called_once_with(3)

    def test_missing_bus_is_a_hardware_error(self):
        extended = mock.Mock(side_effect=ValueError("No device found"))
        use_fake_modules(self, fake_module("adafruit_extended_bus", ExtendedI2C=extended))
        with self.assertRaisesRegex(HardwareError, "bus 3"):
            open_bus(3)


class StartWithRetriesTest(unittest.TestCase):
    def setUp(self):
        self.clock = use_fake_clock(self)

    def test_retries_until_it_works(self):
        start = mock.Mock(side_effect=[OSError("busy"), OSError("busy"), "driver"])
        with self.assertLogs("lib.i2c", "WARNING") as logs:
            self.assertEqual(start_with_retries(start, "sensor", (OSError,)), "driver")
        self.assertEqual(len(logs.output), 2)
        self.assertEqual(self.clock.now, 102.0)

    def test_gives_up_after_the_last_try(self):
        start = mock.Mock(side_effect=OSError("busy"))
        with self.assertLogs("lib.i2c", "WARNING"):
            with self.assertRaises(SensorNotReadyError) as caught:
                start_with_retries(start, "sensor", (OSError,), tries=3)
        self.assertEqual(start.call_count, 3)
        self.assertIsInstance(caught.exception.__cause__, OSError)

    def test_unexpected_errors_are_not_retried(self):
        start = mock.Mock(side_effect=TypeError("a bug"))
        with self.assertRaises(TypeError):
            start_with_retries(start, "sensor", (OSError,))
        start.assert_called_once_with()
