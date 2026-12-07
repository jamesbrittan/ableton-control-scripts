"""Unit tests for Faderfox_MX12_Mixer.mixer_controls."""

import unittest
from dataclasses import replace

import tests

# Keep tests imported first so tests/__init__.py adds remote_scripts/ to
# sys.path when `python3 -m unittest discover tests` runs from the repo root.
assert tests

from Faderfox_MX12_Mixer.columns import Columns  # noqa: E402
from Faderfox_MX12_Mixer.config import DEFAULT_CONFIG  # noqa: E402
from Faderfox_MX12_Mixer.mixer_controls import (  # noqa: E402
    TARGET_SEND_A,
    TARGET_SEND_B,
    TARGET_VOLUME,
    MixerControls,
    midi_to_param_value,
    param_to_midi_value,
    resolve_target_parameter,
)
from Faderfox_MX12_Mixer.pickup import MODE_JUMP, MODE_PICKUP  # noqa: E402


class _StubParam:
    """Minimal Live DeviceParameter stub with synchronous value listeners."""

    def __init__(
        self,
        value: float = 0.0,
        *,
        param_min: float = 0.0,
        param_max: float = 1.0,
        fail_on_write: bool = False,
    ) -> None:
        self._value = value
        self.min = param_min
        self.max = param_max
        self.fail_on_write = fail_on_write
        self.listeners: list = []

    @property
    def value(self) -> float:
        return self._value

    @value.setter
    def value(self, new_value: float) -> None:
        if self.fail_on_write:
            raise RuntimeError("parameter is disabled")
        self._value = new_value
        for listener in list(self.listeners):
            listener()


class _StubMixer:
    def __init__(self, volume: _StubParam, sends: tuple[_StubParam, ...] = ()) -> None:
        self.volume = volume
        self.sends = sends


class _StubTrack:
    def __init__(
        self,
        name: str,
        *,
        volume: float = 0.5,
        sends: tuple[float, ...] = (),
        is_grouped: bool = False,
    ) -> None:
        self.name = name
        self.is_grouped = is_grouped
        self.mixer_device = _StubMixer(
            volume=_StubParam(volume),
            sends=tuple(_StubParam(v) for v in sends),
        )


def _attach_listeners(mixer_controls: MixerControls) -> None:
    """Wire each active stub parameter's listener to its MixerControl."""
    for control in mixer_controls.controls:
        if control.target is not None:
            control.target.listeners.clear()
            control.target.listeners.append(control.on_live_value_changed)


class ValueConversionTests(unittest.TestCase):
    def test_midi_to_param_value_scales_and_clamps(self):
        self.assertAlmostEqual(midi_to_param_value(0, 0.0, 1.0), 0.0)
        self.assertAlmostEqual(midi_to_param_value(127, 0.0, 1.0), 1.0)
        self.assertAlmostEqual(
            midi_to_param_value(64, -1.0, 1.0), -1.0 + (64 / 127) * 2.0
        )
        self.assertAlmostEqual(midi_to_param_value(-5, 0.0, 1.0), 0.0)
        self.assertAlmostEqual(midi_to_param_value(200, 0.0, 1.0), 1.0)

    def test_param_to_midi_value_rounds_and_clamps(self):
        self.assertEqual(param_to_midi_value(0.0, 0.0, 1.0), 0)
        self.assertEqual(param_to_midi_value(1.0, 0.0, 1.0), 127)
        self.assertEqual(param_to_midi_value(0.5, 0.0, 1.0), 64)
        self.assertEqual(param_to_midi_value(2.0, 0.0, 1.0), 127)
        self.assertEqual(param_to_midi_value(-1.0, 0.0, 1.0), 0)
        # Degenerate range (max == min) returns 0 without ZeroDivisionError.
        self.assertEqual(param_to_midi_value(0.5, 1.0, 1.0), 0)


class TargetResolutionTests(unittest.TestCase):
    def test_resolves_volume_and_sends_and_handles_missing_sends(self):
        track = _StubTrack("Bass", volume=0.7, sends=(0.25,))
        self.assertIs(
            resolve_target_parameter(track, TARGET_VOLUME), track.mixer_device.volume
        )
        self.assertIs(
            resolve_target_parameter(track, TARGET_SEND_A), track.mixer_device.sends[0]
        )
        # Only 1 return track exists, so Send B is absent.
        self.assertIsNone(resolve_target_parameter(track, TARGET_SEND_B))
        self.assertIsNone(resolve_target_parameter(None, TARGET_VOLUME))


class MixerControlsTests(unittest.TestCase):
    def _build_setup(
        self, *, mode: str = MODE_PICKUP, sends: tuple[float, ...] = (0.0, 0.0)
    ):
        columns = Columns(DEFAULT_CONFIG.num_track_columns)
        t1 = _StubTrack("Track 1", volume=60 / 127, sends=sends)
        t2 = _StubTrack("Track 2", volume=100 / 127, sends=sends)
        main = _StubTrack("Main", volume=80 / 127, sends=())
        columns.update([t1, t2], main)

        cfg = replace(DEFAULT_CONFIG, pickup_mode=mode)
        logs: list[str] = []
        mixer = MixerControls(columns=columns, config=cfg, log=logs.append)
        mixer.refresh_targets(columns_rebuilt=True)
        _attach_listeners(mixer)
        return columns, mixer, (t1, t2, main), logs

    def _control_by_name(self, mixer: MixerControls, name: str):
        for control in mixer.controls:
            if control.name == name:
                return control
        raise AssertionError(f"Control {name!r} not found")

    def test_creates_twelve_faders_and_twenty_two_pots(self):
        _, mixer, (t1, t2, main), _ = self._build_setup()
        self.assertEqual(len(mixer.controls), 34)
        self.assertIs(
            self._control_by_name(mixer, "MX12_Fader_1").target, t1.mixer_device.volume
        )
        self.assertIs(
            self._control_by_name(mixer, "MX12_Fader_2").target, t2.mixer_device.volume
        )
        self.assertIsNone(self._control_by_name(mixer, "MX12_Fader_3").target)
        self.assertIs(
            self._control_by_name(mixer, "MX12_Fader_12").target,
            main.mixer_device.volume,
        )
        self.assertIs(
            self._control_by_name(mixer, "MX12_SendA_1").target,
            t1.mixer_device.sends[0],
        )
        self.assertIs(
            self._control_by_name(mixer, "MX12_SendB_1").target,
            t1.mixer_device.sends[1],
        )

    def test_pickup_waits_for_crossing_and_own_writes_stay_engaged(self):
        _, mixer, (t1, _, _), _ = self._build_setup(mode=MODE_PICKUP)
        fader1 = self._control_by_name(mixer, "MX12_Fader_1")

        # Track 1 starts at 60/127. Moving fader to 20 records position but does not write.
        self.assertFalse(fader1.on_hardware_value(20))
        self.assertEqual(fader1.pickup.hardware_position, 20)
        self.assertFalse(fader1.pickup.engaged)
        self.assertAlmostEqual(t1.mixer_device.volume.value, 60 / 127)

        # Crossing 60 engages and writes; synchronous value listener must NOT disengage us.
        self.assertTrue(fader1.on_hardware_value(75))
        self.assertTrue(fader1.pickup.engaged)
        self.assertAlmostEqual(t1.mixer_device.volume.value, 75 / 127)

        # Subsequent moves follow immediately.
        self.assertTrue(fader1.on_hardware_value(90))
        self.assertAlmostEqual(t1.mixer_device.volume.value, 90 / 127)

        # External change (mouse) disengages Pick-up without losing Hardware Position.
        t1.mixer_device.volume.value = 30 / 127
        self.assertFalse(fader1.pickup.engaged)
        self.assertEqual(fader1.pickup.hardware_position, 90)

        # Moving away from 30 does nothing; crossing 30 re-engages.
        self.assertFalse(fader1.on_hardware_value(80))
        self.assertAlmostEqual(t1.mixer_device.volume.value, 30 / 127)
        self.assertTrue(fader1.on_hardware_value(25))
        self.assertTrue(fader1.pickup.engaged)
        self.assertAlmostEqual(t1.mixer_device.volume.value, 25 / 127)

    def test_jump_mode_applies_straight_away(self):
        _, mixer, (t1, _, _), _ = self._build_setup(mode=MODE_JUMP)
        fader1 = self._control_by_name(mixer, "MX12_Fader_1")

        self.assertTrue(fader1.on_hardware_value(10))
        self.assertTrue(fader1.pickup.engaged)
        self.assertAlmostEqual(t1.mixer_device.volume.value, 10 / 127)

    def test_no_return_tracks_pots_move_without_error_and_record_position(self):
        _, mixer, _, logs = self._build_setup(sends=())
        send_a1 = self._control_by_name(mixer, "MX12_SendA_1")
        send_b1 = self._control_by_name(mixer, "MX12_SendB_1")

        self.assertIsNone(send_a1.target)
        self.assertIsNone(send_b1.target)
        self.assertFalse(send_a1.on_hardware_value(42))
        self.assertFalse(send_b1.on_hardware_value(99))
        self.assertEqual(send_a1.pickup.hardware_position, 42)
        self.assertEqual(send_b1.pickup.hardware_position, 99)
        self.assertEqual(logs, [])

    def test_reordering_tracks_keeps_hardware_positions_and_disengages(self):
        columns, mixer, (t1, t2, main), _ = self._build_setup(mode=MODE_PICKUP)
        fader1 = self._control_by_name(mixer, "MX12_Fader_1")

        # Engage fader 1 on Track 1 at 60.
        self.assertTrue(fader1.on_hardware_value(60))
        self.assertTrue(fader1.pickup.engaged)

        # Reorder Track 2 ahead of Track 1 (Track 2 volume is 100/127).
        columns.update([t2, t1], main)
        mixer.refresh_targets(columns_rebuilt=True)
        _attach_listeners(mixer)

        # Hardware Position is kept (60), engaged is reset to False, target is Track 2.
        self.assertIs(fader1.target, t2.mixer_device.volume)
        self.assertEqual(fader1.pickup.hardware_position, 60)
        self.assertFalse(fader1.pickup.engaged)

        # Nudging to 70 does not jump Track 2 (at 100); crossing 100 engages.
        self.assertFalse(fader1.on_hardware_value(70))
        self.assertAlmostEqual(t2.mixer_device.volume.value, 100 / 127)
        self.assertTrue(fader1.on_hardware_value(105))
        self.assertAlmostEqual(t2.mixer_device.volume.value, 105 / 127)

    def test_invalid_pickup_mode_logs_and_falls_back_to_pickup(self):
        columns = Columns(DEFAULT_CONFIG.num_track_columns)
        bad_cfg = replace(DEFAULT_CONFIG, pickup_mode="snap")
        logs: list[str] = []

        mixer = MixerControls(columns=columns, config=bad_cfg, log=logs.append)
        self.assertEqual(len(logs), 1)
        self.assertIn("PICKUP_MODE", logs[0])
        self.assertEqual(mixer.controls[0].pickup.mode, MODE_PICKUP)

    def test_write_error_logs_disengages_pickup_and_resets_reentrancy_flag(self):
        _, mixer, (t1, _, _), logs = self._build_setup(mode=MODE_PICKUP)
        fader1 = self._control_by_name(mixer, "MX12_Fader_1")

        # Prime Hardware Position below Live (60), then fail on the crossing write.
        self.assertFalse(fader1.on_hardware_value(20))
        t1.mixer_device.volume.fail_on_write = True

        self.assertFalse(fader1.on_hardware_value(80))
        self.assertEqual(len(logs), 1)
        self.assertEqual(fader1.pickup.hardware_position, 80)
        self.assertFalse(fader1.pickup.engaged)
        self.assertAlmostEqual(t1.mixer_device.volume.value, 60 / 127)

        # Once Live accepts writes again, moving on the same side of 60 must
        # still wait for Pick-up rather than jumping.
        t1.mixer_device.volume.fail_on_write = False
        self.assertFalse(fader1.on_hardware_value(90))
        self.assertAlmostEqual(t1.mixer_device.volume.value, 60 / 127)

        # Crossing 60 engages and writes; re-entrancy flag must have been
        # cleared so a subsequent external change still disengages Pick-up.
        self.assertTrue(fader1.on_hardware_value(50))
        self.assertTrue(fader1.pickup.engaged)
        t1.mixer_device.volume.value = 10 / 127
        self.assertFalse(fader1.pickup.engaged)


if __name__ == "__main__":
    unittest.main()
