"""Unit tests for Faderfox_MX12_Mixer.recall and package hardware_recall()."""

import importlib
import math
import unittest

import tests

# Keep tests imported first so tests/__init__.py adds remote_scripts/ to
# sys.path when `python3 -m unittest discover tests` runs from the repo root.
assert tests

import Faderfox_MX12_Mixer  # noqa: E402
from Faderfox_MX12_Mixer.columns import Columns  # noqa: E402
from Faderfox_MX12_Mixer.config import DEFAULT_CONFIG  # noqa: E402
from Faderfox_MX12_Mixer.mixer_controls import (  # noqa: E402
    TARGET_VOLUME,
    MixerControl,
    MixerControls,
    midi_to_param_value,
)
from Faderfox_MX12_Mixer.pickup import MODE_PICKUP, PickupControl  # noqa: E402
from Faderfox_MX12_Mixer.recall import (  # noqa: E402
    AUTOMATION_NONE,
    RecallPushHandler,
    RecallResult,
    format_recall_summary,
    run_hardware_recall,
)


class _FakeParam:
    """Minimal stand-in for Live's DeviceParameter with automation state."""

    def __init__(
        self,
        value: float = 0.0,
        *,
        min_val: float = 0.0,
        max_val: float = 1.0,
        automation_state: int = AUTOMATION_NONE,
    ) -> None:
        self._value = value
        self.min = min_val
        self.max = max_val
        self.automation_state = automation_state
        self.write_count = 0
        self._listeners: list = []

    def add_listener(self, fn) -> None:
        self._listeners.append(fn)

    @property
    def value(self) -> float:
        return self._value

    @value.setter
    def value(self, new_value: float) -> None:
        self._value = new_value
        self.write_count += 1
        # Simulate Live firing value listeners synchronously on every write.
        for fn in list(self._listeners):
            fn()


class _UnreadableAutomationParam(_FakeParam):
    @property
    def automation_state(self) -> int:
        raise RuntimeError("automation_state unavailable")

    @automation_state.setter
    def automation_state(self, _value: int) -> None:
        pass


class _ReadOnlyParam(_FakeParam):
    @property
    def value(self) -> float:
        return self._value

    @value.setter
    def value(self, _new_value: float) -> None:
        raise RuntimeError("parameter is disabled")


class _DeletedLiveObj:
    """Mimics a deleted Boost.Python Live object: not None, yet == None."""

    def __eq__(self, other: object) -> bool:
        return other is None


class _FakeMixerDevice:
    def __init__(self, volume: _FakeParam, sends: tuple[_FakeParam, ...] = ()) -> None:
        self.volume = volume
        self.sends = sends


class _FakeTrack:
    def __init__(
        self,
        name: str,
        *,
        volume: _FakeParam | None = None,
        sends: tuple[_FakeParam, ...] = (),
    ) -> None:
        self.name = name
        self.is_grouped = False
        self.mixer_device = _FakeMixerDevice(
            volume if volume is not None else _FakeParam(),
            sends=sends,
        )


def _make_control(
    name: str,
    target,
    *,
    cc: int = 25,
    column_index: int = 0,
    hardware_position: int | None = None,
    engaged: bool = False,
    log=None,
) -> MixerControl:
    pickup = PickupControl(mode=MODE_PICKUP)
    pickup.hardware_position = hardware_position
    pickup.engaged = engaged
    control = MixerControl(
        name=name,
        cc=cc,
        column_index=column_index,
        target_kind=TARGET_VOLUME,
        pickup=pickup,
        log=log,
    )
    control.target = target
    if isinstance(target, _FakeParam):
        target.add_listener(control.on_live_value_changed)
    return control


class RunHardwareRecallTests(unittest.TestCase):
    def test_applies_known_positions_and_marks_controls_engaged(self):
        vol_1 = _FakeParam(0.1)
        vol_2 = _FakeParam(0.9)
        ctrl_1 = _make_control("MX12_Fader_1", vol_1, hardware_position=100)
        ctrl_2 = _make_control("MX12_Fader_2", vol_2, hardware_position=20)

        result = run_hardware_recall([ctrl_1, ctrl_2])

        self.assertEqual(
            result, RecallResult(applied=2, skipped_unknown=0, skipped_automated=0)
        )
        self.assertAlmostEqual(vol_1.value, midi_to_param_value(100, 0.0, 1.0))
        self.assertAlmostEqual(vol_2.value, midi_to_param_value(20, 0.0, 1.0))
        # Re-entrancy guard prevents Live's synchronous value notification from
        # disengaging Pick-up; on_recalled() leaves both controls engaged.
        self.assertTrue(ctrl_1.pickup.engaged)
        self.assertTrue(ctrl_2.pickup.engaged)

    def test_skips_unknown_controls_without_touching_live(self):
        vol = _FakeParam(0.75)
        ctrl = _make_control("MX12_Fader_1", vol, hardware_position=None)

        result = run_hardware_recall([ctrl])

        self.assertEqual(
            result, RecallResult(applied=0, skipped_unknown=1, skipped_automated=0)
        )
        self.assertEqual(vol.write_count, 0)
        self.assertAlmostEqual(vol.value, 0.75)
        self.assertFalse(ctrl.pickup.engaged)

    def test_skips_active_and_overridden_automation_without_writing(self):
        vol_active = _FakeParam(0.5, automation_state=1)
        vol_overridden = _FakeParam(0.5, automation_state=2)
        vol_plain = _FakeParam(0.5, automation_state=0)

        c_active = _make_control("MX12_Fader_1", vol_active, hardware_position=10)
        c_overridden = _make_control(
            "MX12_Fader_2", vol_overridden, hardware_position=20
        )
        c_plain = _make_control("MX12_Fader_3", vol_plain, hardware_position=127)

        result = run_hardware_recall([c_active, c_overridden, c_plain])

        self.assertEqual(
            result, RecallResult(applied=1, skipped_unknown=0, skipped_automated=2)
        )
        self.assertEqual(vol_active.write_count, 0)
        self.assertEqual(vol_overridden.write_count, 0)
        self.assertEqual(vol_active.automation_state, 1)
        self.assertEqual(vol_overridden.automation_state, 2)
        self.assertFalse(c_active.pickup.engaged)
        self.assertFalse(c_overridden.pickup.engaged)
        self.assertAlmostEqual(vol_plain.value, 1.0)
        self.assertTrue(c_plain.pickup.engaged)

    def test_skips_missing_and_deleted_targets_silently(self):
        logs: list[str] = []
        c_none_unknown = _make_control(
            "MX12_Fader_6", None, hardware_position=None, log=logs.append
        )
        c_none_known = _make_control(
            "MX12_Fader_7", None, hardware_position=64, log=logs.append
        )
        c_deleted = _make_control(
            "MX12_Fader_8", _DeletedLiveObj(), hardware_position=64, log=logs.append
        )

        result = run_hardware_recall(
            [c_none_unknown, c_none_known, c_deleted], log=logs.append
        )

        self.assertEqual(
            result, RecallResult(applied=0, skipped_unknown=0, skipped_automated=0)
        )
        self.assertEqual(logs, [])

    def test_unreadable_automation_or_failed_write_logs_and_continues(self):
        logs: list[str] = []
        bad_auto = _UnreadableAutomationParam(0.3)
        read_only = _ReadOnlyParam(0.4)
        good = _FakeParam(0.2)

        c_bad_auto = _make_control(
            "MX12_Fader_1", bad_auto, hardware_position=90, log=logs.append
        )
        c_read_only = _make_control(
            "MX12_Fader_2", read_only, hardware_position=90, log=logs.append
        )
        c_good = _make_control(
            "MX12_Fader_3", good, hardware_position=127, log=logs.append
        )

        result = run_hardware_recall([c_bad_auto, c_read_only, c_good], log=logs.append)

        self.assertEqual(
            result, RecallResult(applied=1, skipped_unknown=0, skipped_automated=0)
        )
        self.assertEqual(bad_auto.write_count, 0)
        self.assertFalse(c_bad_auto.pickup.engaged)
        self.assertFalse(c_read_only.pickup.engaged)
        self.assertAlmostEqual(good.value, 1.0)
        self.assertTrue(c_good.pickup.engaged)
        self.assertEqual(len(logs), 2)

    def test_end_to_end_with_mixer_controls_after_external_mouse_edit(self):
        track_1 = _FakeTrack("Drums", volume=_FakeParam(0.0), sends=(_FakeParam(0.0),))
        main = _FakeTrack("Main", volume=_FakeParam(0.0))
        columns = Columns(num_track_columns=DEFAULT_CONFIG.num_track_columns)
        columns.update([track_1], main)
        mixer = MixerControls(columns=columns, config=DEFAULT_CONFIG)
        mixer.refresh_targets(columns_rebuilt=True)

        fader_1 = mixer.controls[0]
        main_fader = mixer.controls[11]
        send_a_1 = mixer.controls[12]

        # Move fader 1 and send A 1 so their Hardware Positions are known;
        # leave Main fader unmoved (unknown).
        fader_1.on_hardware_value(0)  # engages near 0.0
        fader_1.on_hardware_value(100)
        send_a_1.on_hardware_value(0)
        send_a_1.on_hardware_value(50)

        # Mouse moves both in Live and disengages Pick-up.
        track_1.mixer_device.volume.value = 0.1
        fader_1.on_live_value_changed()
        track_1.mixer_device.sends[0].value = 0.9
        send_a_1.on_live_value_changed()
        self.assertFalse(fader_1.pickup.engaged)
        self.assertFalse(send_a_1.pickup.engaged)

        result = run_hardware_recall(mixer.controls)

        self.assertEqual(
            result, RecallResult(applied=2, skipped_unknown=1, skipped_automated=0)
        )
        self.assertAlmostEqual(
            track_1.mixer_device.volume.value, midi_to_param_value(100, 0.0, 1.0)
        )
        self.assertAlmostEqual(
            track_1.mixer_device.sends[0].value, midi_to_param_value(50, 0.0, 1.0)
        )
        self.assertAlmostEqual(main.mixer_device.volume.value, 0.0)
        self.assertTrue(fader_1.pickup.engaged)
        self.assertTrue(send_a_1.pickup.engaged)
        self.assertIsNone(main_fader.pickup.hardware_position)

    def test_format_recall_summary_matches_spec_format(self):
        summary = format_recall_summary(
            RecallResult(applied=20, skipped_unknown=3, skipped_automated=1)
        )
        self.assertEqual(summary, "Hardware Recall: 20 applied, 3 unknown, 1 automated")


class RecallPushHandlerTests(unittest.TestCase):
    def test_single_press_does_nothing_and_double_press_triggers_recall(self):
        now = 10.0
        calls = 0
        expected = RecallResult(applied=4, skipped_unknown=1, skipped_automated=0)

        def on_recall() -> RecallResult:
            nonlocal calls
            calls += 1
            return expected

        handler = RecallPushHandler(
            double_press_seconds=0.4,
            on_recall=on_recall,
            clock=lambda: now,
        )

        # First press + release does nothing.
        self.assertIsNone(handler.on_cc_value(127))
        now = 10.1
        self.assertIsNone(handler.on_cc_value(0))
        self.assertEqual(calls, 0)

        # Second press within 0.4 s triggers Hardware Recall.
        now = 10.35
        self.assertEqual(handler.on_cc_value(127), expected)
        self.assertEqual(calls, 1)

        # Release and immediate third press do not re-trigger.
        now = 10.4
        self.assertIsNone(handler.on_cc_value(0))
        now = 10.45
        self.assertIsNone(handler.on_cc_value(127))
        self.assertEqual(calls, 1)

    def test_press_after_window_expires_starts_fresh_sequence(self):
        now = 1.0
        calls = 0

        def on_recall() -> RecallResult:
            nonlocal calls
            calls += 1
            return RecallResult(applied=1, skipped_unknown=0, skipped_automated=0)

        handler = RecallPushHandler(
            double_press_seconds=0.4,
            on_recall=on_recall,
            clock=lambda: now,
        )

        self.assertIsNone(handler.on_cc_value(127))
        now = 1.5
        self.assertIsNone(handler.on_cc_value(127))
        self.assertEqual(calls, 0)

        now = 1.8
        self.assertIsNotNone(handler.on_cc_value(127))
        self.assertEqual(calls, 1)

    def test_invalid_double_press_seconds_logs_once_and_falls_back_to_default(self):
        bad_values = [
            0,
            -0.2,
            5.1,
            math.nan,
            math.inf,
            True,
            "0.4",
            None,
            10**5000,
        ]
        for bad in bad_values:
            with self.subTest(bad=type(bad).__name__):
                logs: list[str] = []
                handler = RecallPushHandler(
                    double_press_seconds=bad,
                    on_recall=lambda: RecallResult(0, 0, 0),
                    log=logs.append,
                )
                self.assertEqual(
                    handler.window_seconds, DEFAULT_CONFIG.double_press_seconds
                )
                self.assertEqual(len(logs), 1)
                self.assertIn("DOUBLE_PRESS_SECONDS", logs[0])


class PackageHardwareRecallTests(unittest.TestCase):
    def setUp(self) -> None:
        # Ensure module state starts clean and is always restored after each test.
        Faderfox_MX12_Mixer._active_instance = None
        self.addCleanup(setattr, Faderfox_MX12_Mixer, "_active_instance", None)

    def test_cross_script_import_returns_none_when_no_instance_active(self):
        pkg = importlib.import_module("Faderfox_MX12_Mixer")
        self.assertIsNone(pkg.hardware_recall())

    def test_cross_script_import_calls_active_instance_and_clears_on_disconnect(self):
        expected = RecallResult(applied=12, skipped_unknown=2, skipped_automated=1)

        class _FakeSurface:
            def __init__(self) -> None:
                self.calls = 0

            def hardware_recall(self) -> RecallResult:
                self.calls += 1
                return expected

        surface = _FakeSurface()
        Faderfox_MX12_Mixer._set_active_instance(surface)

        pkg = importlib.import_module("Faderfox_MX12_Mixer")
        self.assertEqual(pkg.hardware_recall(), expected)
        self.assertEqual(surface.calls, 1)

        Faderfox_MX12_Mixer._clear_active_instance(surface)
        self.assertIsNone(pkg.hardware_recall())

    def test_clearing_old_instance_does_not_clear_newer_instance(self):
        first_result = RecallResult(applied=1, skipped_unknown=0, skipped_automated=0)
        second_result = RecallResult(applied=2, skipped_unknown=0, skipped_automated=0)

        class _FakeSurface:
            def __init__(self, result: RecallResult) -> None:
                self._result = result

            def hardware_recall(self) -> RecallResult:
                return self._result

        first = _FakeSurface(first_result)
        second = _FakeSurface(second_result)

        Faderfox_MX12_Mixer._set_active_instance(first)
        Faderfox_MX12_Mixer._set_active_instance(second)
        Faderfox_MX12_Mixer._clear_active_instance(first)

        self.assertEqual(Faderfox_MX12_Mixer.hardware_recall(), second_result)


if __name__ == "__main__":
    unittest.main()
