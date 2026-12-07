"""Unit tests for OXI_E16_Selected.recall_trigger and E16Display temporary Titles."""

import importlib
import types
import unittest
from unittest import mock

import tests

# Keep tests imported first so tests/__init__.py adds remote_scripts/ to
# sys.path when `python3 -m unittest discover tests` runs from the repo root.
assert tests

from OXI_E16_Selected.display import E16Display  # noqa: E402
from OXI_E16_Selected.double_press import PRESS_DOUBLE, PRESS_FIRST  # noqa: E402
from OXI_E16_Selected.mapping import MappingPlan  # noqa: E402
from OXI_E16_Selected.recall_trigger import (  # noqa: E402
    RESULT_DISPLAY_SECONDS,
    TITLE_CONFIRM,
    TITLE_ERROR,
    TITLE_NO_MX12,
    RecallTrigger,
    trigger_mx12_recall,
)
from OXI_E16_Selected.sysex import encode_title, is_valid_frame  # noqa: E402


class _FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class _FakeRestoreScheduler:
    """Records scheduled restore timers, replacing any previous pending one."""

    def __init__(self) -> None:
        self.scheduled: list[tuple[float, object]] = []
        self._pending_callback = None

    def __call__(self, seconds: float, callback) -> None:
        self.scheduled.append((seconds, callback))
        self._pending_callback = callback

    def fire_pending(self) -> None:
        callback = self._pending_callback
        self._pending_callback = None
        if callback is not None:
            callback()


class _StubTrack:
    def __init__(self, name: str) -> None:
        self.name = name


class _StubRecallResult:
    def __init__(self, applied: int) -> None:
        self.applied = applied


class TriggerMX12RecallTests(unittest.TestCase):
    def test_missing_package_returns_no_mx12_without_error_log(self):
        logs: list[str] = []
        title = trigger_mx12_recall("Nonexistent_MX12_Package_XYZ", log=logs.append)
        self.assertEqual(title, TITLE_NO_MX12)
        self.assertEqual(logs, [])

    def test_real_mx12_package_returns_no_mx12_when_no_surface_active(self):
        logs: list[str] = []
        title = trigger_mx12_recall("Faderfox_MX12_Mixer", log=logs.append)
        self.assertEqual(title, TITLE_NO_MX12)
        self.assertEqual(logs, [])

    def test_real_mx12_package_calls_active_instance_hardware_recall(self):
        mx12 = importlib.import_module("Faderfox_MX12_Mixer")

        class _ActiveSurfaceStub:
            def hardware_recall(self):
                return _StubRecallResult(applied=20)

        stub = _ActiveSurfaceStub()
        mx12._set_active_instance(stub)
        try:
            logs: list[str] = []
            title = trigger_mx12_recall("Faderfox_MX12_Mixer", log=logs.append)
            self.assertEqual(title, "Recalled 20")
            self.assertEqual(logs, [])
        finally:
            mx12._clear_active_instance(stub)

    def test_exception_in_hardware_recall_returns_error_and_logs_traceback(self):
        broken_module = types.SimpleNamespace(
            hardware_recall=mock.Mock(side_effect=RuntimeError("boom"))
        )
        logs: list[str] = []
        with mock.patch(
            "OXI_E16_Selected.recall_trigger.importlib.import_module",
            return_value=broken_module,
        ):
            title = trigger_mx12_recall("Faderfox_MX12_Mixer", log=logs.append)

        self.assertEqual(title, TITLE_ERROR)
        self.assertEqual(len(logs), 1)
        self.assertIn("Traceback", logs[0])
        self.assertIn("RuntimeError: boom", logs[0])

    def test_missing_hardware_recall_or_bad_applied_count_returns_recall_error(self):
        for fake_module in (
            types.SimpleNamespace(),
            types.SimpleNamespace(hardware_recall=lambda: _StubRecallResult(True)),
            types.SimpleNamespace(hardware_recall=lambda: _StubRecallResult(-1)),
        ):
            with self.subTest(fake_module=fake_module):
                logs: list[str] = []
                with mock.patch(
                    "OXI_E16_Selected.recall_trigger.importlib.import_module",
                    return_value=fake_module,
                ):
                    title = trigger_mx12_recall("Faderfox_MX12_Mixer", log=logs.append)
                self.assertEqual(title, TITLE_ERROR)
                self.assertEqual(len(logs), 1)
                self.assertIn("Traceback", logs[0])


class RecallTriggerTests(unittest.TestCase):
    def _make_harness(
        self,
        *,
        window_seconds: float = 0.4,
        mx12_package: str = "Faderfox_MX12_Mixer",
        initial_track: str = "Bass Synth",
    ):
        sent: list[tuple[int, ...]] = []
        logs: list[str] = []
        clock = _FakeClock()
        scheduler = _FakeRestoreScheduler()
        display = E16Display(send_midi=sent.append, log=logs.append)
        plan = MappingPlan(
            parameters={}, warnings=(), source_names={}, selected_is_main=False
        )
        display.refresh(plan, _StubTrack(initial_track), force=True)
        sent.clear()

        trigger = RecallTrigger(
            double_press_seconds=window_seconds,
            mx12_script_package=mx12_package,
            show_temporary_title=display.show_temporary_title,
            restore_normal_title=display.clear_temporary_title,
            schedule_restore=scheduler,
            log=logs.append,
            clock=clock,
        )
        return trigger, display, sent, scheduler, clock, logs

    def test_does_not_import_mx12_at_construction_time(self):
        with mock.patch(
            "OXI_E16_Selected.recall_trigger.importlib.import_module"
        ) as mock_import:
            self._make_harness(mx12_package="Not_Loaded_Yet")
            mock_import.assert_not_called()

    def test_single_cc_press_shows_confirm_then_restores_normal_title(self):
        trigger, _display, sent, scheduler, _clock, _logs = self._make_harness()

        result = trigger.on_cc_value(127)
        self.assertEqual(result, PRESS_FIRST)
        self.assertEqual(sent, [encode_title(TITLE_CONFIRM)])
        self.assertTrue(all(is_valid_frame(frame) for frame in sent))
        self.assertEqual(len(scheduler.scheduled), 1)
        self.assertAlmostEqual(scheduler.scheduled[0][0], 0.4)

        # Timer expires without a second press: normal track Title is restored.
        sent.clear()
        scheduler.fire_pending()
        self.assertEqual(sent, [encode_title("Bass Synth")])

    def test_cc_release_and_invalid_values_are_ignored(self):
        trigger, _display, sent, scheduler, _clock, _logs = self._make_harness()

        for ignored in (0, -1, True, False, None, "127"):
            with self.subTest(ignored=ignored):
                self.assertIsNone(trigger.on_cc_value(ignored))
        self.assertEqual(sent, [])
        self.assertEqual(scheduler.scheduled, [])

    def test_double_press_via_cc_recalls_and_restores_after_result_delay(self):
        trigger, _display, sent, scheduler, clock, logs = self._make_harness()
        fake_mx12 = types.SimpleNamespace(
            hardware_recall=mock.Mock(return_value=_StubRecallResult(applied=14))
        )

        with mock.patch(
            "OXI_E16_Selected.recall_trigger.importlib.import_module",
            return_value=fake_mx12,
        ) as mock_import:
            self.assertEqual(trigger.on_cc_value(127), PRESS_FIRST)
            self.assertIsNone(trigger.on_cc_value(0))  # release ignored
            clock.advance(0.2)
            self.assertEqual(trigger.on_cc_value(127), PRESS_DOUBLE)

        mock_import.assert_called_once_with("Faderfox_MX12_Mixer")
        fake_mx12.hardware_recall.assert_called_once_with()
        self.assertEqual(
            sent, [encode_title(TITLE_CONFIRM), encode_title("Recalled 14")]
        )
        self.assertTrue(all(is_valid_frame(frame) for frame in sent))
        self.assertEqual(
            [duration for duration, _ in scheduler.scheduled],
            [0.4, RESULT_DISPLAY_SECONDS],
        )
        self.assertEqual(logs, [])

        # Restore timer returns the OLED to the normal track Title.
        sent.clear()
        scheduler.fire_pending()
        self.assertEqual(sent, [encode_title("Bass Synth")])

    def test_sysex_press_and_mixed_cc_sysex_double_press_work_identically(self):
        trigger, _display, sent, scheduler, clock, _logs = self._make_harness()
        fake_mx12 = types.SimpleNamespace(
            hardware_recall=mock.Mock(return_value=_StubRecallResult(applied=7))
        )

        with mock.patch(
            "OXI_E16_Selected.recall_trigger.importlib.import_module",
            return_value=fake_mx12,
        ):
            # Two SysEx 05 presses trigger Hardware Recall.
            self.assertEqual(trigger.on_press(), PRESS_FIRST)
            clock.advance(0.15)
            self.assertEqual(trigger.on_press(), PRESS_DOUBLE)
            self.assertEqual(
                sent, [encode_title(TITLE_CONFIRM), encode_title("Recalled 7")]
            )

            # Immediate third press starts a fresh sequence (detector reset).
            sent.clear()
            clock.advance(0.1)
            self.assertEqual(trigger.on_cc_value(127), PRESS_FIRST)
            self.assertEqual(sent, [encode_title(TITLE_CONFIRM)])

            # Second press via SysEx 05 completes the double press.
            sent.clear()
            clock.advance(0.2)
            self.assertEqual(trigger.on_press(), PRESS_DOUBLE)
            self.assertEqual(sent, [encode_title("Recalled 7")])

        scheduler.fire_pending()
        self.assertEqual(sent[-1], encode_title("Bass Synth"))

    def test_press_outside_window_starts_new_first_press_instead_of_recalling(self):
        trigger, _display, sent, _scheduler, clock, _logs = self._make_harness()
        with mock.patch(
            "OXI_E16_Selected.recall_trigger.importlib.import_module"
        ) as mock_import:
            self.assertEqual(trigger.on_press(), PRESS_FIRST)
            clock.advance(0.5)  # past the 0.4 s window
            self.assertEqual(trigger.on_press(), PRESS_FIRST)
            mock_import.assert_not_called()
        self.assertEqual(sent, [encode_title(TITLE_CONFIRM)])

    def test_track_change_during_temporary_title_restores_latest_track(self):
        trigger, display, sent, scheduler, clock, _logs = self._make_harness()
        fake_mx12 = types.SimpleNamespace(
            hardware_recall=mock.Mock(return_value=_StubRecallResult(applied=5))
        )

        with mock.patch(
            "OXI_E16_Selected.recall_trigger.importlib.import_module",
            return_value=fake_mx12,
        ):
            trigger.on_press()
            clock.advance(0.1)
            trigger.on_press()

        sent.clear()
        # User selects a different track while "Recalled 5" is still showing.
        plan = MappingPlan(
            parameters={}, warnings=(), source_names={}, selected_is_main=False
        )
        display.refresh(plan, _StubTrack("Drums"))
        # OLED keeps showing "Recalled 5" (no Title overwrite sent yet).
        self.assertEqual(sent, [])

        # When the 1.5 s timer fires, it restores the *new* track Title "Drums".
        scheduler.fire_pending()
        self.assertEqual(sent, [encode_title("Drums")])

    def test_forced_resend_during_temporary_title_keeps_override_until_restore(self):
        trigger, display, sent, scheduler, _clock, _logs = self._make_harness()
        trigger.on_press()
        sent.clear()

        plan = MappingPlan(
            parameters={}, warnings=(), source_names={}, selected_is_main=False
        )
        display.refresh(plan, _StubTrack("Bass Synth"), force=True)
        # Forced resend (e.g. incoming 04 Hello) resends active "RECALL?" Title.
        self.assertEqual(sent[-1], encode_title(TITLE_CONFIRM))

        sent.clear()
        scheduler.fire_pending()
        self.assertEqual(sent, [encode_title("Bass Synth")])

    def test_callback_errors_are_logged_and_never_raised(self):
        logs: list[str] = []
        trigger = RecallTrigger(
            double_press_seconds=0.4,
            mx12_script_package="Faderfox_MX12_Mixer",
            show_temporary_title=mock.Mock(side_effect=RuntimeError("midi down")),
            restore_normal_title=lambda: None,
            schedule_restore=mock.Mock(side_effect=RuntimeError("task dead")),
            log=logs.append,
            clock=_FakeClock(),
        )
        self.assertEqual(trigger.on_press(), PRESS_FIRST)
        self.assertEqual(len(logs), 2)


if __name__ == "__main__":
    unittest.main()
