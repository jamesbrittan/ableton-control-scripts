"""Pure Mute Row and Select Row logic for Faderfox_MX12_Mixer.

Handles momentary button presses and LED feedback for the two MX12 button rows:
- Mute Row (Columns 1-11): toggles ``track.mute``; LED is ``LED_ON`` when
  unmuted and ``LED_OFF`` when muted or when the Column is empty.
- Select Row (Columns 1-12): sets ``song.view.selected_track`` via Live's
  standard API (so Push 3 and OXI_E16_Selected follow naturally); LEDs are
  radio-style with only the Selected Track's Column lit, or all off when the
  Selected Track is not in a Column.

On button release (``value <= 0``), the current LED state for that button is
re-sent so momentary releases on the MX12 never leave an active LED dark.

This module imports only the Python standard library and sibling pure modules
(never ``Live`` or ``ableton``) so it can be unit-tested outside Live.
"""

from collections.abc import Callable
from typing import Any

from .columns import Columns
from .config import MixerConfig


def _is_live_object(obj: Any) -> bool:
    """Return True if ``obj`` is a Live (or stub) object that still exists.

    Mirrors ``ableton.v2.base.liveobj_valid`` (``obj != None``). A deleted
    Live object is still a Python object, but Live's ``!=`` operator reports it
    as equal to ``None``.
    """
    try:
        return obj != None  # noqa: E711 (deliberate: see docstring)
    except Exception:
        return False


class ButtonRows:
    """Pure press handling and LED state calculation for MX12 button rows."""

    def __init__(
        self,
        columns: Columns,
        config: MixerConfig,
        send_led: Callable[[int, int], None],
        log: Callable[[str], None] | None = None,
    ) -> None:
        self._columns = columns
        self._config = config
        self._send_led = send_led
        self._log = log

    def on_mute_button(self, column_index: int, value: int) -> bool:
        """Handle a Mute Row button CC for 0-based Column ``column_index``.

        Buttons are momentary: toggles ``track.mute`` on press (``value > 0``)
        and re-sends that button's LED state on release (``value <= 0``). The
        MX12 clears grey-row LEDs on momentary release even in ``EHt`` mode, so
        re-sending on release keeps unmuted tracks lit. Returns True if
        ``track.mute`` was toggled.
        """
        if value <= 0:
            self.send_mute_led(column_index)
            return False
        if not (0 <= column_index < self._config.num_track_columns):
            return False

        track = self._columns.track_for_column(column_index)
        if not _is_live_object(track):
            return False

        try:
            track.mute = not bool(track.mute)
            return True
        except Exception as exc:
            self._report(f"Could not toggle mute for Column {column_index + 1}: {exc}")
            return False

    def on_select_button(self, column_index: int, value: int, song_view: Any) -> bool:
        """Handle a Select Row button CC for 0-based Column ``column_index``.

        Acts on press (``value > 0``) and re-sends that button's LED state on
        release (``value <= 0``) so momentary release cannot leave the active
        LED dark. Sets ``song_view.selected_track`` directly via Live's API so
        Push 3 and the E16 script follow through Live's own selection listener.
        """
        if not (0 <= column_index < len(self._config.select_button_ccs)):
            return False
        if not _is_live_object(song_view):
            return False

        if value <= 0:
            try:
                selected_track = song_view.selected_track
            except Exception as exc:
                self._report(f"Could not read selected track: {exc}")
                return False
            self.send_select_led(column_index, selected_track)
            return False

        track = self._columns.track_for_column(column_index)
        if not _is_live_object(track):
            return False

        try:
            song_view.selected_track = track
            return True
        except Exception as exc:
            self._report(f"Could not select Column {column_index + 1}: {exc}")
            return False

    def mute_led_value(self, column_index: int) -> int:
        """Return ``LED_ON`` when Column ``column_index`` is unmuted, else ``LED_OFF``."""
        if not (0 <= column_index < self._config.num_track_columns):
            return self._config.led_off

        track = self._columns.track_for_column(column_index)
        if not _is_live_object(track):
            return self._config.led_off

        try:
            is_muted = bool(track.mute)
        except Exception as exc:
            self._report(f"Could not read mute for Column {column_index + 1}: {exc}")
            return self._config.led_off

        return self._config.led_off if is_muted else self._config.led_on

    def send_mute_led(self, column_index: int) -> None:
        """Send the current Mute Row LED state for 0-based Column ``column_index``."""
        if not (0 <= column_index < len(self._config.mute_button_ccs)):
            return
        cc = self._config.mute_button_ccs[column_index]
        self._emit_led(cc, self.mute_led_value(column_index))

    def send_all_mute_leds(self) -> None:
        """Send LED states for every Mute Row button (Columns 1-11)."""
        for column_index in range(len(self._config.mute_button_ccs)):
            self.send_mute_led(column_index)

    def _emit_select_led(self, column_index: int, selected_column: int | None) -> None:
        cc = self._config.select_button_ccs[column_index]
        led_value = (
            self._config.led_on
            if column_index == selected_column
            else self._config.led_off
        )
        self._emit_led(cc, led_value)

    def send_select_led(self, column_index: int, selected_track: Any) -> None:
        """Send the current Select Row LED state for 0-based Column ``column_index``."""
        if not (0 <= column_index < len(self._config.select_button_ccs)):
            return
        selected_column = self._columns.column_for_track(selected_track)
        self._emit_select_led(column_index, selected_column)

    def send_select_leds(self, selected_track: Any) -> None:
        """Send radio-style LED states for all 12 Select Row buttons.

        Only the Column holding ``selected_track`` lights up; every LED is
        turned off when ``selected_track`` is not in any Column (for example a
        return track, a group child, or a track beyond Column 11).
        """
        selected_column = self._columns.column_for_track(selected_track)
        for column_index in range(len(self._config.select_button_ccs)):
            self._emit_select_led(column_index, selected_column)

    def send_all_leds(self, selected_track: Any) -> None:
        """Send every Mute Row and Select Row LED (start, rebuild, Set load)."""
        self.send_all_mute_leds()
        self.send_select_leds(selected_track)

    def _emit_led(self, cc: int, value: int) -> None:
        try:
            self._send_led(cc, value)
        except Exception as exc:
            self._report(f"Could not send LED value {value} on CC {cc}: {exc}")

    def _report(self, message: str) -> None:
        if self._log is not None:
            self._log(message)
