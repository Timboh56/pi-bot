import unittest
from unittest import mock

from lib import DistanceSensor, SensorTimeoutError
from tests.fakes import fake_module, use_fake_clock, use_fake_modules


class FakeDriver:
    """Measures every 0.1 s, and holds each result until it is cleared."""

    def __init__(self, clock, distances):
        self._clock = clock
        self._distances = list(distances)
        self._ready_at = clock.now
        self.glitches = 0
        self.stopped = False

    @property
    def data_ready(self):
        if self.glitches:
            self.glitches -= 1
            raise OSError("bus glitch")
        return bool(self._distances) and self._clock.now >= self._ready_at

    @property
    def distance(self):
        return self._distances[0]

    def clear_interrupt(self):
        self._distances.pop(0)
        self._ready_at = self._clock.now + 0.1

    def stop_ranging(self):
        self.stopped = True


class DistanceSensorTest(unittest.TestCase):
    def setUp(self):
        self.clock = use_fake_clock(self)

    def sensor(self, *distances):
        self.driver = FakeDriver(self.clock, distances)
        return DistanceSensor(self.driver)

    def test_each_read_returns_a_new_measurement(self):
        sensor = self.sensor(30.0, 20.0)
        self.assertEqual([sensor.read_cm(), sensor.read_cm()], [30.0, 20.0])

    def test_no_target_is_none(self):
        self.assertIsNone(self.sensor(None).read_cm())

    def test_silent_sensor_times_out(self):
        with self.assertRaises(SensorTimeoutError):
            self.sensor().read_cm(timeout_s=0.5)
        self.assertAlmostEqual(self.clock.now, 100.5, delta=0.02)

    def test_measurement_left_waiting_too_long_is_discarded(self):
        sensor = self.sensor(200.0, 10.0)
        self.clock.sleep(5)
        self.assertEqual(sensor.read_cm(), 10.0)

    def test_recovers_from_a_bus_glitch(self):
        sensor = self.sensor(30.0)
        self.driver.glitches = 3
        self.assertEqual(sensor.read_cm(), 30.0)

    def test_unplugged_sensor_times_out_with_the_cause(self):
        sensor = self.sensor(30.0)
        self.driver.glitches = 10_000
        with self.assertRaises(SensorTimeoutError) as caught:
            sensor.read_cm()
        self.assertIsInstance(caught.exception.__cause__, OSError)

    def test_is_closer_than(self):
        sensor = self.sensor(14.9, 15.0, None)
        self.assertEqual([sensor.is_closer_than(15) for _ in range(3)], [True, False, False])

    def test_is_closer_than_does_not_hide_a_failed_sensor(self):
        with self.assertRaises(SensorTimeoutError):
            self.sensor().is_closer_than(15)

    def test_stops_measuring_even_after_an_error(self):
        with self.assertRaises(ZeroDivisionError):
            with self.sensor():
                1 / 0
        self.assertTrue(self.driver.stopped)

    def test_open_configures_and_starts_the_driver(self):
        driver = mock.Mock()
        make_driver = mock.Mock(return_value=driver)
        use_fake_modules(self, fake_module("adafruit_vl53l1x", VL53L1X=make_driver))
        DistanceSensor.open("bus", long_range=False)
        make_driver.assert_called_once_with("bus")
        self.assertEqual((driver.distance_mode, driver.timing_budget), (1, 50))
        driver.start_ranging.assert_called_once_with()
