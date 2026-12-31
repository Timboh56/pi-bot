"""Fake hardware for the unit tests."""

import math
import sys
import types
from unittest import mock


class FakeClock:
    """Replaces time.monotonic and time.sleep, so timeouts take no real time."""

    def __init__(self):
        self.now = 100.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def use_fake_clock(test):
    """Swap in a FakeClock for the duration of one test."""
    clock = FakeClock()
    for name in ("monotonic", "sleep"):
        patcher = mock.patch(f"time.{name}", getattr(clock, name))
        patcher.start()
        test.addCleanup(patcher.stop)
    return clock


def fake_module(name, **contents):
    module = types.ModuleType(name)
    vars(module).update(contents)
    return module


def use_fake_modules(test, *modules):
    """Make `import <name>` find these fakes for the duration of one test."""
    patcher = mock.patch.dict(sys.modules, {m.__name__: m for m in modules})
    patcher.start()
    test.addCleanup(patcher.stop)


def quaternion(heading):
    """A new (x, y, z, w) report for a flat sensor facing `heading` degrees."""
    half = math.radians(heading) / 2
    return (0.0, 0.0, math.sin(half), math.cos(half))
