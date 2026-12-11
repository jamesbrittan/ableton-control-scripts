"""Unit tests for E16 pin coordination (MX12 Grey 12 + Green <-> E16)."""

import unittest
from pathlib import Path

import tests

# Keep tests imported first so tests/__init__.py adds remote_scripts/ to
# sys.path when `python3 -m unittest discover tests` runs from the repo root.
assert tests

from Faderfox_MX12_Mixer import e16_pin as mx12_pin  # noqa: E402
from Faderfox_MX12_Mixer.buttons import ButtonRows  # noqa: E402
from Faderfox_MX12_Mixer.columns import Columns  # noqa: E402
from Faderfox_MX12_Mixer.config import DEFAULT_CONFIG  # noqa: E402
from OXI_E16_Selected import e16_pin as e16_pin  # noqa: E402


class _StubTrack:
    def __init__(self, track_id: int, name: str, *, alive: bool = True):
        self.track_id = track_id
        self.name = name
        self.alive = alive
        self.mute = False
        self.is_grouped = False

    def __eq__(self, other):
        if other is None:
            return not self.alive
        if isinstance(other, _StubTrack):
            return self.alive and other.alive and self.track_id == other.track_id
        return NotImplemented


class _StubSongView:
    def __init__(self, selected_track=None):
        self.selected_track = selected_track


class E16PinCopySyncTests(unittest.TestCase):
    def test_mx12_and_e16_copies_stay_identical(self):
        repo_root = Path(__file__).resolve().parent.parent
        mx12_src = (
            repo_root / "remote_scripts" / "Faderfox_MX12_Mixer" / "e16_pin.py"
        ).read_text(encoding="utf-8")
        e16_src = (
            repo_root / "remote_scripts" / "OXI_E16_Selected" / "e16_pin.py"
        ).read_text(encoding="utf-8")
        self.assertEqual(mx12_src, e16_src)


class E16PinBridgeTests(unittest.TestCase):
    def setUp(self):
        mx12_pin.reset_bridge()

    def tearDown(self):
        mx12_pin.reset_bridge()

    def test_request_pin_ignored_when_e16_inactive(self):
        t2 = _StubTrack(2, "Bass")
        self.assertFalse(mx12_pin.is_e16_active())
        self.assertFalse(mx12_pin.request_pin(t2))
        self.assertFalse(mx12_pin.is_e16_pinned())
        self.assertEqual(mx12_pin.current_generation(), 0)

    def test_bridge_shared_between_mx12_and_e16_modules(self):
        t2 = _StubTrack(2, "Bass")
        e16_pin.set_e16_active(True)
        self.assertTrue(mx12_pin.is_e16_active())

        self.assertTrue(mx12_pin.request_pin(t2))
        self.assertTrue(mx12_pin.is_e16_pinned())
        handoff = e16_pin.read_handoff()
        self.assertEqual(handoff.generation, 1)
        self.assertEqual(handoff.action, e16_pin.ACTION_PIN)
        self.assertEqual(handoff.target_track, t2)

        mx12_pin.request_follow()
        self.assertFalse(mx12_pin.is_e16_pinned())
        handoff = e16_pin.read_handoff()
        self.assertEqual(handoff.generation, 2)
        self.assertEqual(handoff.action, e16_pin.ACTION_FOLLOW)

        # Calling request_follow() again when already unpinned does not bump generation.
        mx12_pin.request_follow()
        self.assertEqual(e16_pin.current_generation(), 2)

    def test_e16_disconnect_clears_pin_state(self):
        t2 = _StubTrack(2, "Bass")
        e16_pin.set_e16_active(True)
        mx12_pin.request_pin(t2)
        self.assertTrue(mx12_pin.is_e16_pinned())

        e16_pin.set_e16_active(False)
        self.assertFalse(mx12_pin.is_e16_active())
        self.assertFalse(mx12_pin.is_e16_pinned())


class PinControllerTests(unittest.TestCase):
    def setUp(self):
        e16_pin.reset_bridge()
        e16_pin.set_e16_active(True)
        self.t1 = _StubTrack(1, "Drums")
        self.t2 = _StubTrack(2, "Bass")
        self.t3 = _StubTrack(3, "Synth")
        self.ret_a = _StubTrack(10, "A-Reverb")
        self.main = _StubTrack(99, "Main")
        self.tracks = (self.t1, self.t2, self.t3)
        self.returns = (self.ret_a,)
        self.ctrl = e16_pin.PinController()

    def tearDown(self):
        e16_pin.reset_bridge()

    def _resolve(self, selected):
        effective, pinned = self.ctrl.resolve(
            selected,
            tracks=self.tracks,
            return_tracks=self.returns,
            main_track=self.main,
            handoff=e16_pin.read_handoff(),
        )
        e16_pin.set_e16_pinned(pinned)
        return effective, pinned

    def test_shift_select_pins_e16_and_second_unshifted_press_brings_in_line(self):
        # Start on Drums.
        self.assertEqual(self._resolve(self.t1), (self.t1, False))

        # Grey 12 + Green 2 -> Live moves to Bass, E16 stays pinned to Drums.
        mx12_pin.request_pin(self.t2)
        self.assertTrue(self.ctrl.needs_sync(e16_pin.current_generation()))
        self.assertEqual(self._resolve(self.t2), (self.t1, True))
        self.assertTrue(mx12_pin.is_e16_pinned())

        # Second press of Green 2 (without Shift) -> Live stays on Bass, E16 snaps to Bass.
        mx12_pin.request_follow()
        self.assertTrue(self.ctrl.needs_sync(e16_pin.current_generation()))
        self.assertEqual(self._resolve(self.t2), (self.t2, False))
        self.assertFalse(mx12_pin.is_e16_pinned())

    def test_multiple_shifted_selects_keep_original_pinned_track(self):
        self._resolve(self.t1)

        # Shift + Bass -> pinned to Drums.
        mx12_pin.request_pin(self.t2)
        self.assertEqual(self._resolve(self.t2), (self.t1, True))

        # Shift + Synth -> still pinned to Drums (not Bass).
        mx12_pin.request_pin(self.t3)
        self.assertEqual(self._resolve(self.t3), (self.t1, True))

        # Shift + Drums (back to the pinned track itself) -> back in sync, unpins.
        mx12_pin.request_pin(self.t1)
        self.assertEqual(self._resolve(self.t1), (self.t1, False))
        self.assertFalse(mx12_pin.is_e16_pinned())

    def test_non_selection_refresh_while_pinned_keeps_pin(self):
        self._resolve(self.t1)
        mx12_pin.request_pin(self.t2)
        self.assertEqual(self._resolve(self.t2), (self.t1, True))

        # Macro rename / device add / E16 04 Hello triggers refresh with same selected_track.
        self.assertFalse(self.ctrl.needs_sync(e16_pin.current_generation()))
        self.assertEqual(self._resolve(self.t2), (self.t1, True))

    def test_external_selection_change_unpins_e16(self):
        self._resolve(self.t1)
        mx12_pin.request_pin(self.t2)
        self.assertEqual(self._resolve(self.t2), (self.t1, True))

        # Push 3 or mouse selects Synth (no MX12 pin request).
        self.assertEqual(self._resolve(self.t3), (self.t3, False))
        self.assertFalse(mx12_pin.is_e16_pinned())

    def test_deleted_pinned_track_falls_back_cleanly(self):
        self._resolve(self.t1)
        mx12_pin.request_pin(self.t2)
        self.assertEqual(self._resolve(self.t2), (self.t1, True))

        # Track 1 is deleted in Live.
        self.t1.alive = False
        self.tracks = (self.t2, self.t3)
        self.assertEqual(self._resolve(self.t2), (self.t2, False))
        self.assertFalse(mx12_pin.is_e16_pinned())

    def test_distinct_boost_python_wrappers_compare_by_equality(self):
        self._resolve(self.t1)

        # MX12 passes one wrapper for Bass; Live's song.view.selected_track returns another.
        t2_wrapper_a = _StubTrack(2, "Bass")
        t2_wrapper_b = _StubTrack(2, "Bass")
        self.assertIsNot(t2_wrapper_a, t2_wrapper_b)

        mx12_pin.request_pin(t2_wrapper_a)
        effective, pinned = self._resolve(t2_wrapper_b)
        self.assertEqual(effective, self.t1)
        self.assertTrue(pinned)

        # Non-selection refresh with another wrapper for Bass stays pinned.
        t2_wrapper_c = _StubTrack(2, "Bass")
        effective, pinned = self._resolve(t2_wrapper_c)
        self.assertEqual(effective, self.t1)
        self.assertTrue(pinned)

    def test_pinning_return_track_and_main_track(self):
        # Pinning while on a Return Track keeps the Return Track active.
        self.assertEqual(self._resolve(self.ret_a), (self.ret_a, False))
        mx12_pin.request_pin(self.t2)
        self.assertEqual(self._resolve(self.t2), (self.ret_a, True))

        # Reset (e.g. Set load) clears the pin cleanly.
        self.ctrl.reset(e16_pin.current_generation())
        self.assertEqual(self._resolve(self.main), (self.main, False))

        # Pinning while on Main Track keeps Main Track active.
        mx12_pin.request_pin(self.t1)
        self.assertEqual(self._resolve(self.t1), (self.main, True))

    def test_rapid_same_tick_pin_then_external_select_does_not_pin(self):
        self._resolve(self.t1)
        mx12_pin.request_pin(self.t2)
        # Before E16 ticks, Push selects Synth (doesn't match target_track=Bass).
        self.assertEqual(self._resolve(self.t3), (self.t3, False))
        self.assertFalse(mx12_pin.is_e16_pinned())

    def test_end_to_end_mx12_buttons_and_e16_pin_controller(self):
        columns = Columns(DEFAULT_CONFIG.num_track_columns)
        columns.update([self.t1, self.t2, self.t3], self.main)
        song_view = _StubSongView(selected_track=self.t1)
        sent_leds: dict[int, int] = {}

        rows = ButtonRows(
            columns=columns,
            config=DEFAULT_CONFIG,
            send_led=lambda cc, val: sent_leds.__setitem__(cc, val),
            on_pin_select=mx12_pin.request_pin,
            on_normal_select=lambda _track: mx12_pin.request_follow(),
            is_e16_pinned=mx12_pin.is_e16_pinned,
        )
        shift_cc = DEFAULT_CONFIG.shift_button_cc
        self.assertEqual(shift_cc, 48)

        # Initial E16 refresh on Drums.
        self.assertEqual(self._resolve(song_view.selected_track), (self.t1, False))

        # Hold Grey 12 -> LED on; press Green 2 -> Live selects Bass, E16 stays Drums.
        rows.on_shift_button(127)
        self.assertEqual(sent_leds[shift_cc], DEFAULT_CONFIG.led_on)
        rows.on_select_button(1, 127, song_view)
        self.assertEqual(song_view.selected_track, self.t2)
        rows.on_select_button(1, 0, song_view)
        # Release Grey 12 -> LED stays on because E16 is pinned.
        rows.on_shift_button(0)
        self.assertEqual(sent_leds[shift_cc], DEFAULT_CONFIG.led_on)

        self.assertEqual(self._resolve(song_view.selected_track), (self.t1, True))

        # Second press of Green 2 without Grey 12 -> E16 snaps to Bass, Grey 12 LED off.
        rows.on_select_button(1, 127, song_view)
        self.assertEqual(song_view.selected_track, self.t2)
        self.assertEqual(sent_leds[shift_cc], DEFAULT_CONFIG.led_off)
        self.assertTrue(self.ctrl.needs_sync(e16_pin.current_generation()))
        self.assertEqual(self._resolve(song_view.selected_track), (self.t2, False))


if __name__ == "__main__":
    unittest.main()
