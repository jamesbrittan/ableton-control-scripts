"""Unit tests for Faderfox_MX12_Mixer.buttons."""

import unittest

import tests

# Keep tests imported first so tests/__init__.py adds remote_scripts/ to
# sys.path when `python3 -m unittest discover tests` runs from the repo root.
assert tests

from Faderfox_MX12_Mixer.buttons import ButtonRows  # noqa: E402
from Faderfox_MX12_Mixer.columns import Columns  # noqa: E402
from Faderfox_MX12_Mixer.config import DEFAULT_CONFIG, validate_config  # noqa: E402


class _StubTrack:
    def __init__(self, name: str, *, mute: bool = False, is_grouped: bool = False):
        self.name = name
        self.mute = mute
        self.is_grouped = is_grouped


class _StubSongView:
    def __init__(self, selected_track=None):
        self.selected_track = selected_track


class ButtonRowsTests(unittest.TestCase):
    def _build_setup(
        self,
        *,
        config=DEFAULT_CONFIG,
        on_pin_select=None,
        on_normal_select=None,
        is_e16_pinned=None,
    ):
        columns = Columns(config.num_track_columns)
        t1 = _StubTrack("Drums", mute=False)
        t2 = _StubTrack("Bass", mute=True)
        t3 = _StubTrack("Synth", mute=False)
        main = _StubTrack("Main")
        columns.update([t1, t2, t3], main)

        sent_leds: dict[int, int] = {}
        sent_history: list[tuple[int, int]] = []
        logs: list[str] = []

        def record_led(cc: int, value: int) -> None:
            sent_leds[cc] = value
            sent_history.append((cc, value))

        rows = ButtonRows(
            columns=columns,
            config=config,
            send_led=record_led,
            log=logs.append,
            on_pin_select=on_pin_select,
            on_normal_select=on_normal_select,
            is_e16_pinned=is_e16_pinned,
        )
        song_view = _StubSongView(selected_track=t1)
        return (
            columns,
            rows,
            (t1, t2, t3, main),
            song_view,
            sent_leds,
            sent_history,
            logs,
        )

    def test_mute_button_is_momentary_and_toggles_track_mute(self):
        _, rows, (t1, _, _, _), _, _, _, logs = self._build_setup()

        # Release (value 0) does not toggle mute.
        self.assertFalse(rows.on_mute_button(0, 0))
        self.assertFalse(t1.mute)

        # Press (value > 0) toggles mute on, then back off.
        self.assertTrue(rows.on_mute_button(0, 127))
        self.assertTrue(t1.mute)
        self.assertFalse(rows.on_mute_button(0, 0))
        self.assertTrue(t1.mute)
        self.assertTrue(rows.on_mute_button(0, 64))
        self.assertFalse(t1.mute)
        self.assertEqual(logs, [])

    def test_mute_button_release_resends_current_led_state(self):
        _, rows, (t1, _, _, _), _, _, sent_history, logs = self._build_setup()
        cc1 = DEFAULT_CONFIG.mute_button_ccs[0]
        cc_empty = DEFAULT_CONFIG.mute_button_ccs[5]

        # Release while unmuted re-sends LED_ON.
        self.assertFalse(rows.on_mute_button(0, 0))
        self.assertEqual(sent_history, [(cc1, DEFAULT_CONFIG.led_on)])

        # Mute via press, then release -> re-sends LED_OFF.
        sent_history.clear()
        self.assertTrue(rows.on_mute_button(0, 127))
        self.assertTrue(t1.mute)
        self.assertFalse(rows.on_mute_button(0, 0))
        self.assertEqual(sent_history, [(cc1, DEFAULT_CONFIG.led_off)])

        # Unmute via press, then release -> re-sends LED_ON.
        sent_history.clear()
        self.assertTrue(rows.on_mute_button(0, 127))
        self.assertFalse(t1.mute)
        self.assertFalse(rows.on_mute_button(0, 0))
        self.assertEqual(sent_history, [(cc1, DEFAULT_CONFIG.led_on)])

        # Release on an empty Column re-sends LED_OFF; out-of-range does nothing.
        sent_history.clear()
        self.assertFalse(rows.on_mute_button(5, 0))
        self.assertFalse(rows.on_mute_button(99, 0))
        self.assertEqual(sent_history, [(cc_empty, DEFAULT_CONFIG.led_off)])
        self.assertEqual(logs, [])

    def test_mute_led_is_on_when_unmuted_and_off_when_muted_or_empty(self):
        _, rows, (t1, _, _, _), _, sent_leds, _, _ = self._build_setup()

        rows.send_all_mute_leds()
        # Column 1 (Drums) unmuted -> LED_ON; Column 2 (Bass) muted -> LED_OFF.
        self.assertEqual(
            sent_leds[DEFAULT_CONFIG.mute_button_ccs[0]], DEFAULT_CONFIG.led_on
        )
        self.assertEqual(
            sent_leds[DEFAULT_CONFIG.mute_button_ccs[1]], DEFAULT_CONFIG.led_off
        )
        self.assertEqual(
            sent_leds[DEFAULT_CONFIG.mute_button_ccs[2]], DEFAULT_CONFIG.led_on
        )
        # Empty Columns 4-11 -> LED_OFF.
        for col_idx in range(3, DEFAULT_CONFIG.num_track_columns):
            self.assertEqual(
                sent_leds[DEFAULT_CONFIG.mute_button_ccs[col_idx]],
                DEFAULT_CONFIG.led_off,
            )

        # External mute change on Column 1 updates its LED.
        t1.mute = True
        rows.send_mute_led(0)
        self.assertEqual(
            sent_leds[DEFAULT_CONFIG.mute_button_ccs[0]], DEFAULT_CONFIG.led_off
        )

    def test_select_button_sets_song_view_selected_track_and_ignores_release(self):
        _, rows, (_, _, t3, main), song_view, _, _, logs = self._build_setup()

        # Release does not change selection.
        self.assertFalse(rows.on_select_button(2, 0, song_view))
        self.assertIsNot(song_view.selected_track, t3)

        # Button 3 (0-based index 2) selects Column 3.
        self.assertTrue(rows.on_select_button(2, 127, song_view))
        self.assertIs(song_view.selected_track, t3)

        # Button 12 (0-based index 11) selects Main Track.
        self.assertTrue(rows.on_select_button(11, 127, song_view))
        self.assertIs(song_view.selected_track, main)
        self.assertEqual(logs, [])

    def test_select_button_release_resends_only_that_buttons_led(self):
        _, rows, (t1, _, t3, _), song_view, _, sent_history, logs = self._build_setup()
        cc1 = DEFAULT_CONFIG.select_button_ccs[0]
        cc3 = DEFAULT_CONFIG.select_button_ccs[2]

        # Prime Shift LED cache so normal select press does not emit Shift LED.
        rows.send_shift_led()
        sent_history.clear()

        # Column 1 is selected: releasing button 1 re-sends LED_ON for CC 1 only.
        self.assertFalse(rows.on_select_button(0, 0, song_view))
        self.assertEqual(sent_history, [(cc1, DEFAULT_CONFIG.led_on)])

        # Releasing unselected button 3 re-sends LED_OFF for CC 3 only.
        sent_history.clear()
        self.assertFalse(rows.on_select_button(2, 0, song_view))
        self.assertEqual(sent_history, [(cc3, DEFAULT_CONFIG.led_off)])

        # Select Column 3 via press, then release -> re-sends LED_ON for CC 3.
        sent_history.clear()
        self.assertTrue(rows.on_select_button(2, 127, song_view))
        self.assertIs(song_view.selected_track, t3)
        self.assertFalse(rows.on_select_button(2, 0, song_view))
        self.assertEqual(sent_history, [(cc3, DEFAULT_CONFIG.led_on)])
        self.assertIsNot(song_view.selected_track, t1)
        self.assertEqual(logs, [])

    def test_select_leds_are_radio_style_and_all_off_outside_columns(self):
        _, rows, (_, _, t3, main), _, sent_leds, _, _ = self._build_setup()

        # Column 3 selected -> only LED 3 is lit.
        rows.send_select_leds(t3)
        for col_idx, cc in enumerate(DEFAULT_CONFIG.select_button_ccs):
            expected = DEFAULT_CONFIG.led_on if col_idx == 2 else DEFAULT_CONFIG.led_off
            self.assertEqual(sent_leds[cc], expected)

        # Main Track selected -> only LED 12 (index 11) is lit.
        rows.send_select_leds(main)
        for col_idx, cc in enumerate(DEFAULT_CONFIG.select_button_ccs):
            expected = (
                DEFAULT_CONFIG.led_on if col_idx == 11 else DEFAULT_CONFIG.led_off
            )
            self.assertEqual(sent_leds[cc], expected)

        # Return track or group child (not in any Column) -> all 12 LEDs off.
        return_track = _StubTrack("A-Reverb")
        rows.send_select_leds(return_track)
        for cc in DEFAULT_CONFIG.select_button_ccs:
            self.assertEqual(sent_leds[cc], DEFAULT_CONFIG.led_off)

    def test_empty_column_press_does_nothing(self):
        _, rows, (t1, _, _, _), song_view, _, _, logs = self._build_setup()

        # Column 6 (index 5) has no track.
        self.assertFalse(rows.on_mute_button(5, 127))
        self.assertFalse(rows.on_select_button(5, 127, song_view))
        self.assertIs(song_view.selected_track, t1)
        self.assertEqual(logs, [])

    def test_send_all_leds_sends_both_rows_and_shift_button(self):
        _, rows, (t1, _, _, _), _, sent_leds, sent_history, _ = self._build_setup()

        rows.send_all_leds(t1)
        # 11 Mute Row LEDs + 12 Select Row LEDs + 1 Shift LED = 24 LED messages.
        self.assertEqual(len(sent_history), 24)
        self.assertEqual(
            sent_leds[DEFAULT_CONFIG.mute_button_ccs[0]], DEFAULT_CONFIG.led_on
        )
        self.assertEqual(
            sent_leds[DEFAULT_CONFIG.select_button_ccs[0]], DEFAULT_CONFIG.led_on
        )
        self.assertEqual(
            sent_leds[DEFAULT_CONFIG.select_button_ccs[1]], DEFAULT_CONFIG.led_off
        )
        self.assertEqual(
            sent_leds[DEFAULT_CONFIG.shift_button_cc], DEFAULT_CONFIG.led_off
        )

    def test_shift_button_pins_on_select_and_syncs_led(self):
        pinned = [False]
        pin_calls: list[object] = []
        normal_calls: list[object] = []

        def on_pin(track):
            pin_calls.append(track)
            pinned[0] = True
            return True

        def on_normal(track):
            normal_calls.append(track)
            pinned[0] = False

        _, rows, (t1, t2, _, _), song_view, sent_leds, sent_history, logs = (
            self._build_setup(
                on_pin_select=on_pin,
                on_normal_select=on_normal,
                is_e16_pinned=lambda: pinned[0],
            )
        )
        shift_cc = DEFAULT_CONFIG.shift_button_cc

        # Holding Grey 12 lights its LED; releasing without pinning turns it off.
        self.assertTrue(rows.on_shift_button(127))
        self.assertTrue(rows.shift_held)
        self.assertEqual(sent_leds[shift_cc], DEFAULT_CONFIG.led_on)
        self.assertTrue(rows.on_shift_button(0))
        self.assertFalse(rows.shift_held)
        self.assertEqual(sent_leds[shift_cc], DEFAULT_CONFIG.led_off)

        # Pressing Shift + already-selected Column 1 when not pinned does not pin.
        rows.on_shift_button(127)
        rows.on_select_button(0, 127, song_view)
        self.assertEqual(pin_calls, [])
        rows.on_shift_button(0)
        self.assertEqual(sent_leds[shift_cc], DEFAULT_CONFIG.led_off)

        # Pressing Shift + Column 2 requests a pin and keeps Shift LED on after release.
        rows.on_shift_button(127)
        self.assertTrue(rows.on_select_button(1, 127, song_view))
        self.assertIs(song_view.selected_track, t2)
        self.assertEqual(pin_calls, [t2])
        rows.on_shift_button(0)
        self.assertEqual(sent_leds[shift_cc], DEFAULT_CONFIG.led_on)

        # Unshifted press on Column 2 calls on_normal_select and turns Shift LED off.
        self.assertTrue(rows.on_select_button(1, 127, song_view))
        self.assertEqual(normal_calls, [t2])
        self.assertEqual(sent_leds[shift_cc], DEFAULT_CONFIG.led_off)

        # External unpin is picked up by sync_shift_led() without redundant sends.
        pinned[0] = True
        sent_history.clear()
        rows.sync_shift_led()
        self.assertEqual(sent_history, [(shift_cc, DEFAULT_CONFIG.led_on)])
        rows.sync_shift_led()
        self.assertEqual(len(sent_history), 1)

        pinned[0] = False
        rows.sync_shift_led()
        self.assertEqual(sent_history[-1], (shift_cc, DEFAULT_CONFIG.led_off))
        self.assertEqual(logs, [])

    def test_disabled_shift_button_sends_no_shift_led(self):
        cfg, errors = validate_config({"SHIFT_BUTTON_CC": None})
        self.assertEqual(errors, [])
        _, rows, (t1, _, _, _), _, _, sent_history, _ = self._build_setup(config=cfg)

        rows.send_all_leds(t1)
        # 11 Mute + 12 Select = 23 LEDs (no Shift LED).
        self.assertEqual(len(sent_history), 23)
        sent_history.clear()
        rows.sync_shift_led()
        self.assertEqual(sent_history, [])


if __name__ == "__main__":
    unittest.main()
