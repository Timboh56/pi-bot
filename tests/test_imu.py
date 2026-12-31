import unittest
from unittest import mock

from lib import Imu, SensorTimeoutError
from lib.imu import wrap_degrees
from tests.fakes import fake_module, quaternion, use_fake_clock, use_fake_modules


class FakeDriver:
    """Like the real driver, returns the same report object until a new one arrives."""

    def __init__(self, heading=0.0):
        self.missed = 0
        self.face(heading)

    def face(self, heading):
        self.report = quaternion(heading)

    @property
    def game_quaternion(self):
        if self.missed:
            self.missed -= 1
            raise RuntimeError("no report")
        return self.report


class WrapDegreesTest(unittest.TestCase):
    def test_wraps_into_range(self):
        for angle, expected in [(0, 0), (179, 179), (180, -180), (181, -179),
                                (-181, 179), (360, 0), (725, 5)]:
            with self.subTest(angle=angle):
                self.assertEqual(wrap_degrees(angle), expected)


class ImuTest(unittest.TestCase):
    def setUp(self):
        self.clock = use_fake_clock(self)
        self.driver = FakeDriver()
        self.imu = Imu(self.driver)

    def test_heading(self):
        for heading in (-179, -90, 0, 45, 90, 179):
            with self.subTest(heading=heading):
                self.driver.face(heading)
                self.assertAlmostEqual(self.imu.heading(), heading)

    def test_zero(self):
        self.driver.face(170)
        self.imu.zero()
        self.assertAlmostEqual(self.imu.heading(), 0)
        self.driver.face(-170)
        self.assertAlmostEqual(self.imu.heading(), 20)

    def test_turned_since_across_the_180_jump(self):
        self.driver.face(170)
        start = self.imu.heading()
        self.driver.face(-100)
        self.assertAlmostEqual(self.imu.turned_since(start), 90)

    def test_right_turn_is_negative(self):
        start = self.imu.heading()
        self.driver.face(-90)
        self.assertAlmostEqual(self.imu.turned_since(start), -90)

    def test_reading_faster_than_the_sensor_reports_is_fine(self):
        self.imu.heading()
        self.clock.sleep(0.04)
        self.assertAlmostEqual(self.imu.heading(), 0)
        self.assertAlmostEqual(self.clock.now, 100.04)

    def test_frozen_sensor_times_out(self):
        self.imu.heading()
        self.clock.sleep(1)
        with self.assertRaises(SensorTimeoutError):
            self.imu.heading()

    def test_identical_values_in_a_new_report_are_fresh(self):
        self.imu.heading()
        self.clock.sleep(1)
        self.driver.face(0)
        self.assertAlmostEqual(self.imu.heading(), 0)

    def test_retries_missed_readings(self):
        self.driver.missed = 3
        self.assertAlmostEqual(self.imu.heading(), 0)

    def test_startup_placeholder_is_not_a_heading(self):
        for placeholder in ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0)):
            with self.subTest(placeholder=placeholder):
                self.driver.report = placeholder
                with self.assertRaises(SensorTimeoutError):
                    self.imu.heading()

    def test_open_retries_packet_errors(self):
        class PacketError(Exception):
            pass

        driver = mock.Mock()
        driver.enable_feature.side_effect = [PacketError("bad packet"), None]
        use_fake_modules(
            self,
            fake_module("adafruit_bno08x", BNO_REPORT_GAME_ROTATION_VECTOR=8,
                        PacketError=PacketError),
            fake_module("adafruit_bno08x.i2c", BNO08X_I2C=mock.Mock(return_value=driver)))
        with self.assertLogs("lib.i2c", "WARNING"):
            Imu.open("bus")
        self.assertEqual(driver.enable_feature.call_args_list, [mock.call(8)] * 2)
