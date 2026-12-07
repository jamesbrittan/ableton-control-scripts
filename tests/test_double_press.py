"""Unit tests for double_press.py in both Remote Script packages."""

import unittest
from pathlib import Path

import tests

# Keep tests imported first so tests/__init__.py adds remote_scripts/ to
# sys.path when `python3 -m unittest discover tests` runs from the repo root.
assert tests

from Faderfox_MX12_Mixer.double_press import (  # noqa: E402
    PRESS_DOUBLE,
    PRESS_FIRST,
    DoublePressDetector,
)

_REPO_ROOT = Path(__file__).resolve().parent.parent


class FakeClock:
    """Controllable clock for deterministic double-press timing tests."""

    def __init__(self, start: float = 0.0) -> None:
        self.now = start

    # Defining __call__ makes each FakeClock instance callable like a function,
    # so it can stand in for time.monotonic.
    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class DoublePressDetectorTests(unittest.TestCase):
    def test_double_press_inside_window(self):
        clock = FakeClock(10.0)
        detector = DoublePressDetector(window_seconds=0.4, clock=clock)

        self.assertEqual(detector.press(), PRESS_FIRST)
        clock.advance(0.25)
        self.assertEqual(detector.press(), PRESS_DOUBLE)

    def test_press_at_exact_window_boundary_counts_as_double(self):
        clock = FakeClock(1.0)
        detector = DoublePressDetector(window_seconds=0.4, clock=clock)

        self.assertEqual(detector.press(), PRESS_FIRST)
        clock.advance(0.4)
        self.assertEqual(detector.press(), PRESS_DOUBLE)

    def test_two_presses_outside_window_give_two_firsts(self):
        clock = FakeClock(5.0)
        detector = DoublePressDetector(window_seconds=0.4, clock=clock)

        self.assertEqual(detector.press(), PRESS_FIRST)
        clock.advance(0.5)
        self.assertEqual(detector.press(), PRESS_FIRST)
        # A quick press after the expired second press still forms a double.
        clock.advance(0.2)
        self.assertEqual(detector.press(), PRESS_DOUBLE)

    def test_three_quick_presses_give_first_double_first(self):
        clock = FakeClock(0.0)
        detector = DoublePressDetector(window_seconds=0.4, clock=clock)

        self.assertEqual(detector.press(), PRESS_FIRST)
        clock.advance(0.1)
        self.assertEqual(detector.press(), PRESS_DOUBLE)
        clock.advance(0.1)
        self.assertEqual(detector.press(), PRESS_FIRST)

    def test_negative_window_raises_value_error(self):
        with self.assertRaises(ValueError):
            DoublePressDetector(window_seconds=-0.1)

    def test_both_remote_script_copies_are_byte_identical(self):
        mx12_copy = (
            _REPO_ROOT / "remote_scripts" / "Faderfox_MX12_Mixer" / "double_press.py"
        )
        e16_copy = (
            _REPO_ROOT / "remote_scripts" / "OXI_E16_Selected" / "double_press.py"
        )
        self.assertEqual(mx12_copy.read_bytes(), e16_copy.read_bytes())


if __name__ == "__main__":
    unittest.main()
