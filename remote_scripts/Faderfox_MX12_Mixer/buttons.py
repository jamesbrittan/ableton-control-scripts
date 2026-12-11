"""Pure Mute Row, Shift button and Select Row logic for Faderfox_MX12_Mixer.

Handles momentary button presses and LED feedback for the two MX12 button rows:
- Mute Row (Columns 1-11): toggles ``track.mute``; LED is ``LED_ON`` when
  unmuted and ``LED_OFF`` when muted or when the Column is empty.
- Shift button (Grey button 12, optional ``SHIFT_BUTTON_CC``): hold while
  pressing a Select Row button to select that track in Live and on Push
  without moving ``OXI_E16_Selected``. Grey 12's LED stays lit while held or
  while the E16 is pinned; a subsequent unshifted Select press brings the E16
  back in line and turns the LED off.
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


def _tracks_equal(first: Any, second: Any) -> bool:
    """Compare two Live (or stub) tracks safely using ``==`` (never ``is``)."""
    if not _is_live_object(first) or not _is_live_object(second):
        return False
    try:
        return bool(first == second)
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
        *,
        on_pin_select: Callable[[Any], Any] | None = None,
        on_normal_select: Callable[[Any], None] | None = None,
        is_e16_pinned: Callable[[], bool] | None = None,
    ) -> None:
        self._columns = columns
        self._config = config
        self._send_led = send_led
        self._log = log
        self._on_pin_select = on_pin_select
        self._on_normal_select = on_normal_select
        self._is_e16_pinned = is_e16_pinned
        self._shift_held = False
        self._last_shift_led: int | None = None

    @property
    def shift_held(self) -> bool:
        """Return True while the Grey 12 Shift button is held down."""
        return self._shift_held

    def _is_pinned(self) -> bool:
        if self._is_e16_pinned is None:
            return False
        try:
            return bool(self._is_e16_pinned())
        except Exception as exc:
            self._report(f"Could not read E16 pin state: {exc}")
            return False

    def on_shift_button(self, value: int) -> bool:
        """Handle the momentary Grey 12 Shift button CC.

        Updates held state and always re-sends Grey 12's LED so momentary
        releases never leave the LED dark while the E16 is pinned. Returns
        True when the held state changed.
        """
        is_pressed = value > 0
        changed = is_pressed != self._shift_held
        self._shift_held = is_pressed
        self.send_shift_led()
        return changed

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
        When Grey 12 Shift is held, signals the E16 pin bridge first so the E16
        stays on its current track while Live and Push move; an unshifted press
        signals the E16 to follow again (even when re-pressing the already
        selected Column).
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
            current_track = song_view.selected_track
        except Exception:
            current_track = None

        if self._shift_held:
            if self._on_pin_select is not None and (
                not _tracks_equal(current_track, track) or self._is_pinned()
            ):
                try:
                    self._on_pin_select(track)
                except Exception as exc:
                    self._report(f"Could not request E16 pin: {exc}")
        elif self._on_normal_select is not None:
            try:
                self._on_normal_select(track)
            except Exception as exc:
                self._report(f"Could not request E16 follow: {exc}")

        try:
            song_view.selected_track = track
        except Exception as exc:
            self._report(f"Could not select Column {column_index + 1}: {exc}")
            return False

        self.sync_shift_led()
        return True

    def shift_led_value(self) -> int:
        """Return ``LED_ON`` while Grey 12 Shift is held or E16 is pinned."""
        return (
            self._config.led_on
            if (self._shift_held or self._is_pinned())
            else self._config.led_off
        )

    def send_shift_led(self) -> None:
        """Send the current LED state for the optional Grey 12 Shift button."""
        cc = self._config.shift_button_cc
        if cc is None:
            return
        value = self.shift_led_value()
        self._last_shift_led = value
        self._emit_led(cc, value)

    def sync_shift_led(self) -> None:
        """Send Grey 12's LED only when its target state changed."""
        cc = self._config.shift_button_cc
        if cc is None:
            return
        value = self.shift_led_value()
        if value != self._last_shift_led:
            self._last_shift_led = value
            self._emit_led(cc, value)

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
        """Send every Mute Row, Select Row and Shift button LED."""
        self.send_all_mute_leds()
        self.send_select_leds(selected_track)
        self.send_shift_led()

    def _emit_led(self, cc: int, value: int) -> None:
        try:
            self._send_led(cc, value)
        except Exception as exc:
            self._report(f"Could not send LED value {value} on CC {cc}: {exc}")

    def _report(self, message: str) -> None:
        if self._log is not None:
            self._log(message)
