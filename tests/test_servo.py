import math
import unittest
from unittest import mock

from lib import Servo
from tests.fakes import fake_module, use_fake_modules


class ServoTest(unittest.TestCase):
    def setUp(self):
        self.driver = mock.Mock(angle=None)

    def test_move_and_center(self):
        servo = Servo(self.driver)
        servo.move_to(45)
        self.assertEqual(self.driver.angle, 45)
        servo.center()
        self.assertEqual(self.driver.angle, 0)

    def test_inverted_servo_mirrors_the_angle(self):
        Servo(self.driver, inverted=True).move_to(30)
        self.assertEqual(self.driver.angle, -30)

    def test_limits_apply_before_inverting(self):
        servo = Servo(self.driver, min_angle=-10, max_angle=60, inverted=True)
        servo.move_to(60)
        self.assertEqual(self.driver.angle, -60)
        with self.assertRaises(ValueError):
            servo.move_to(-60)

    def test_bad_angle_leaves_the_servo_alone(self):
        servo = Servo(self.driver, min_angle=-45, max_angle=45)
        for angle in (-46, 46, math.nan):
            with self.subTest(angle=angle):
                with self.assertRaises(ValueError):
                    servo.move_to(angle)
                self.assertIsNone(self.driver.angle)

    def test_bad_limits_are_rejected(self):
        for low, high in ((10, -10), (0, 0), (-91, 90), (-90, 91)):
            with self.subTest(low=low, high=high):
                with self.assertRaises(ValueError):
                    Servo(self.driver, min_angle=low, max_angle=high)

    def test_released_even_after_an_error(self):
        with self.assertRaises(ZeroDivisionError):
            with Servo(self.driver) as servo:
                servo.move_to(45)
                1 / 0
        self.assertIsNone(self.driver.angle)
        self.driver.close.assert_called_once_with()

    def test_from_gpio_does_not_move_on_opening(self):
        angular_servo = mock.Mock(return_value=self.driver)
        use_fake_modules(self, fake_module("gpiozero", AngularServo=angular_servo))
        Servo.from_gpio(18)
        self.assertEqual(angular_servo.call_args[0], (18,))
        self.assertIsNone(angular_servo.call_args[1]["initial_angle"])

    def test_from_gpio_frees_the_pin_if_the_limits_are_bad(self):
        use_fake_modules(self, fake_module(
            "gpiozero", AngularServo=mock.Mock(return_value=self.driver)))
        with self.assertRaises(ValueError):
            Servo.from_gpio(18, min_angle=50, max_angle=10)
        self.driver.close.assert_called_once_with()
