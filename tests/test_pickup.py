"""Unit tests for Faderfox_MX12_Mixer.pickup."""

import unittest

import tests

# Keep tests imported first so tests/__init__.py adds remote_scripts/ to
# sys.path when `python3 -m unittest discover tests` runs from the repo root.
assert tests

from Faderfox_MX12_Mixer.pickup import (  # noqa: E402
    MODE_JUMP,
    MODE_PICKUP,
    PickupControl,
)


class PickupControlTests(unittest.TestCase):
    def test_initial_state_unknown_and_disengaged(self):
        control = PickupControl()
        self.assertIsNone(control.hardware_position)
        self.assertFalse(control.engaged)
        self.assertEqual(control.mode, MODE_PICKUP)

    def test_first_value_far_from_live_does_not_engage_but_records_position(self):
        control = PickupControl(MODE_PICKUP)
        applied = control.on_hardware_value(20, live_value_7bit=80)
        self.assertFalse(applied)
        self.assertFalse(control.engaged)
        self.assertEqual(control.hardware_position, 20)

    def test_first_value_within_plus_or_minus_one_engages(self):
        for start_value in (79, 80, 81):
            with self.subTest(start_value=start_value):
                control = PickupControl(MODE_PICKUP)
                self.assertTrue(
                    control.on_hardware_value(start_value, live_value_7bit=80)
                )
                self.assertTrue(control.engaged)
                self.assertEqual(control.hardware_position, start_value)

    def test_engages_when_crossing_live_upwards(self):
        control = PickupControl(MODE_PICKUP)
        self.assertFalse(control.on_hardware_value(20, live_value_7bit=60))
        self.assertFalse(control.on_hardware_value(45, live_value_7bit=60))
        # A fast fader move goes straight past 60 -> engages.
        self.assertTrue(control.on_hardware_value(75, live_value_7bit=60))
        self.assertTrue(control.engaged)
        # Subsequent moves stay engaged.
        self.assertTrue(control.on_hardware_value(90, live_value_7bit=75))

    def test_engages_when_crossing_live_downwards(self):
        control = PickupControl(MODE_PICKUP)
        self.assertFalse(control.on_hardware_value(100, live_value_7bit=60))
        self.assertFalse(control.on_hardware_value(70, live_value_7bit=60))
        self.assertTrue(control.on_hardware_value(50, live_value_7bit=60))
        self.assertTrue(control.engaged)

    def test_engages_when_reaching_within_one_after_initial_move(self):
        control = PickupControl(MODE_PICKUP)
        self.assertFalse(control.on_hardware_value(10, live_value_7bit=60))
        self.assertTrue(control.on_hardware_value(59, live_value_7bit=60))
        self.assertTrue(control.engaged)

    def test_jump_mode_applies_immediately(self):
        control = PickupControl(MODE_JUMP)
        self.assertTrue(control.on_hardware_value(10, live_value_7bit=120))
        self.assertTrue(control.engaged)
        self.assertEqual(control.hardware_position, 10)

    def test_external_change_disengages_without_losing_hardware_position(self):
        control = PickupControl(MODE_PICKUP)
        self.assertTrue(control.on_hardware_value(50, live_value_7bit=50))
        self.assertTrue(control.engaged)

        control.on_live_changed_externally()
        self.assertFalse(control.engaged)
        self.assertEqual(control.hardware_position, 50)

        # Mouse moved Live to 100; nudging fader from 50 to 55 does not engage.
        self.assertFalse(control.on_hardware_value(55, live_value_7bit=100))
        self.assertFalse(control.engaged)
        # Crossing 100 engages again.
        self.assertTrue(control.on_hardware_value(105, live_value_7bit=100))
        self.assertTrue(control.engaged)

    def test_on_recalled_marks_engaged(self):
        control = PickupControl(MODE_PICKUP)
        control.on_hardware_value(30, live_value_7bit=90)
        self.assertFalse(control.engaged)

        control.on_recalled()
        self.assertTrue(control.engaged)
        self.assertTrue(control.on_hardware_value(32, live_value_7bit=30))

    def test_invalid_mode_raises_value_error(self):
        with self.assertRaises(ValueError):
            PickupControl("snap")


if __name__ == "__main__":
    unittest.main()
