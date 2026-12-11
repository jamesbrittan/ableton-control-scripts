"""Live-side button elements and LED listeners for Faderfox_MX12_Mixer.

Bridges Live's ``ButtonElement``s and track/selection listeners to the pure
``buttons.ButtonRows`` logic. Follows docs/adr/0002-framework-choice.md:

- ``@listens`` and ``@listens_group`` on an ``EventObject`` disconnect all
  Live listeners automatically when ``disconnect()`` runs.
- Live LOM listeners (``track.mute`` and ``song.view.selected_track``) only
  read state and send MIDI LED feedback, never mutating the Set.

This module imports ``ableton.v2``, so unlike ``buttons.py`` it only runs
inside Live and has no unit tests.
"""

import traceback

from ableton.v2.base import EventObject, listens, listens_group, liveobj_valid
from ableton.v2.control_surface import MIDI_CC_TYPE
from ableton.v2.control_surface.elements import ButtonElement

from .buttons import ButtonRows
from .e16_pin import is_e16_pinned, request_follow, request_pin


class ButtonsWatcher(EventObject):
    """Owns the MX12 Mute Row, Shift and Select Row buttons and their Live listeners."""

    def __init__(self, song, columns, config, log=None, *a, **k):
        """Create the button elements and wire track/selection listeners.

        Create this inside the surface's ``component_guard()`` (docs/adr/0002),
        then call ``refresh_all_leds()`` after ``component_guard()`` exits (and
        from ``refresh_state()``) to send the initial button LED states.
        """
        # *a and **k forward any extra positional/keyword arguments expected by
        # ableton.v2's EventObject base class.
        super().__init__(*a, **k)
        self._song = song
        self._columns = columns
        self._config = config
        self._log = log
        self._elements_by_cc: dict[int, ButtonElement] = {}
        self._shift_element: ButtonElement | None = None
        self._rows = ButtonRows(
            columns=columns,
            config=config,
            send_led=self._send_led,
            log=log,
            on_pin_select=request_pin,
            on_normal_select=self._on_normal_select,
            is_e16_pinned=is_e16_pinned,
        )

        try:
            self._create_button_elements()
            self._columns.add_rebuild_callback(self._on_columns_rebuilt)
            if liveobj_valid(song) and liveobj_valid(song.view):
                self._on_selected_track_changed.subject = song.view
            self._rebind_mute_listeners()
        except Exception:  # Never raise into Live.
            self._log_problem(
                f"Could not initialise MX12 buttons:\n{traceback.format_exc()}"
            )

    @staticmethod
    def _on_normal_select(_track) -> None:
        request_follow()

    def _log_problem(self, message: str) -> None:
        if self._log is not None:
            self._log(message)

    def _build_button_row(
        self, ccs: tuple[int, ...], name_prefix: str
    ) -> tuple[list[ButtonElement], list[int]]:
        """Create unmapped momentary ``ButtonElement``s for one row.

        Never calls connect_to(): attaching a value listener installs raw CC
        forwarding while letting us handle presses and LED feedback directly
        (docs/adr/0002). Setting send_should_depend_on_forwarding=False ensures
        LED feedback is sent even before build_midi_map() enables forwarding.
        """
        channel = self._config.midi_channel_index
        elements: list[ButtonElement] = []
        indices: list[int] = []
        for col_idx, cc in enumerate(ccs):
            button = ButtonElement(
                is_momentary=True,
                msg_type=MIDI_CC_TYPE,
                channel=channel,
                identifier=cc,
                send_should_depend_on_forwarding=False,
                name=f"{name_prefix}_{col_idx + 1}",
            )
            self._elements_by_cc[cc] = button
            elements.append(button)
            indices.append(col_idx)
        return elements, indices

    def _create_button_elements(self) -> None:
        mute_elements, mute_indices = self._build_button_row(
            self._config.mute_button_ccs, "MX12_Mute"
        )
        select_elements, select_indices = self._build_button_row(
            self._config.select_button_ccs, "MX12_Select"
        )

        # Passing identifiers= passes the 0-based Column index as the second
        # argument of each button's value listener.
        self._on_mute_button_value.replace_subjects(
            mute_elements, identifiers=mute_indices
        )
        self._on_select_button_value.replace_subjects(
            select_elements, identifiers=select_indices
        )

        shift_cc = self._config.shift_button_cc
        if shift_cc is not None:
            shift_button = ButtonElement(
                is_momentary=True,
                msg_type=MIDI_CC_TYPE,
                channel=self._config.midi_channel_index,
                identifier=shift_cc,
                send_should_depend_on_forwarding=False,
                name="MX12_Shift",
            )
            self._elements_by_cc[shift_cc] = shift_button
            self._shift_element = shift_button
            self._on_shift_button_value.subject = shift_button

    def _send_led(self, cc: int, value: int) -> None:
        element = self._elements_by_cc.get(cc)
        if element is not None:
            try:
                # force=True bypasses ableton.v2's last-sent value cache so full
                # refreshes (start, Columns rebuild, Set load) and momentary
                # button-release LED re-syncs always transmit the MIDI CC.
                element.send_value(value, force=True)
            except Exception as exc:  # Never raise into Live.
                self._log_problem(f"Could not send LED for CC {cc}: {exc}")

    def _rebind_mute_listeners(self) -> None:
        try:
            tracks = []
            indices = []
            for col_idx, track in enumerate(self._columns.track_columns):
                if liveobj_valid(track):
                    tracks.append(track)
                    indices.append(col_idx)
            self._on_track_mute_changed.replace_subjects(tracks, identifiers=indices)
        except Exception:  # Never raise into Live.
            self._log_problem(
                f"Could not rebind mute listeners:\n{traceback.format_exc()}"
            )

    def _current_selected_track(self):
        if not liveobj_valid(self._song):
            return None
        try:
            return self._song.view.selected_track
        except Exception as exc:  # Never raise into Live.
            self._log_problem(f"Could not read selected track: {exc}")
            return None

    def refresh_all_leds(self) -> None:
        """Send every Mute Row, Select Row and Shift button LED."""
        try:
            self._rows.send_all_leds(self._current_selected_track())
        except Exception:  # Never raise into Live.
            self._log_problem(
                f"Unexpected error refreshing button LEDs:\n{traceback.format_exc()}"
            )

    def sync_shift_led(self) -> None:
        """Update Grey 12's LED if the E16 pin state changed externally."""
        try:
            self._rows.sync_shift_led()
        except Exception:  # Never raise into Live.
            self._log_problem(
                f"Unexpected error syncing Shift LED:\n{traceback.format_exc()}"
            )

    def _on_columns_rebuilt(self) -> None:
        self._rebind_mute_listeners()
        self.refresh_all_leds()

    @listens("value")
    def _on_shift_button_value(self, value: int) -> None:
        try:
            self._rows.on_shift_button(value)
        except Exception:  # Never raise into Live.
            self._log_problem(
                f"Unexpected error handling Shift button:\n{traceback.format_exc()}"
            )

    @listens_group("value")
    def _on_mute_button_value(self, value: int, column_index: int) -> None:
        try:
            self._rows.on_mute_button(column_index, value)
        except Exception:  # Never raise into Live.
            self._log_problem(
                f"Unexpected error handling Mute button {column_index + 1}:\n"
                f"{traceback.format_exc()}"
            )

    @listens_group("value")
    def _on_select_button_value(self, value: int, column_index: int) -> None:
        try:
            if liveobj_valid(self._song) and liveobj_valid(self._song.view):
                self._rows.on_select_button(column_index, value, self._song.view)
        except Exception:  # Never raise into Live.
            self._log_problem(
                f"Unexpected error handling Select button {column_index + 1}:\n"
                f"{traceback.format_exc()}"
            )

    @listens_group("mute")
    def _on_track_mute_changed(self, column_index: int) -> None:
        # Track.mute notifications pass no value argument (unlike
        # ButtonElement.value above), so only our identifier arrives here.
        try:
            self._rows.send_mute_led(column_index)
        except Exception:  # Never raise into Live.
            self._log_problem(
                f"Unexpected error updating Mute LED {column_index + 1}:\n"
                f"{traceback.format_exc()}"
            )

    @listens("selected_track")
    def _on_selected_track_changed(self) -> None:
        try:
            self._rows.send_select_leds(self._current_selected_track())
        except Exception:  # Never raise into Live.
            self._log_problem(
                f"Unexpected error updating Select LEDs:\n{traceback.format_exc()}"
            )

    def disconnect(self) -> None:
        try:
            self._columns.remove_rebuild_callback(self._on_columns_rebuilt)
        except Exception:  # Never raise into Live.
            self._log_problem(
                f"Unexpected error disconnecting MX12 buttons:\n"
                f"{traceback.format_exc()}"
            )
        finally:
            super().disconnect()
