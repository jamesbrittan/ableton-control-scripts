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

from ableton.v2.base import EventObject, listens, listens_group, liveobj_valid
from ableton.v2.control_surface import MIDI_CC_TYPE
from ableton.v2.control_surface.elements import ButtonElement

from .buttons import ButtonRows


class ButtonsWatcher(EventObject):
    """Owns the MX12 Mute Row and Select Row buttons and their Live listeners."""

    def __init__(self, song, columns, config, log=None, *a, **k):
        """Create the button elements, wire listeners and send initial LEDs.

        Create this inside the surface's ``component_guard()`` (docs/adr/0002).
        """
        super().__init__(*a, **k)
        self._song = song
        self._columns = columns
        self._config = config
        self._log = log
        self._elements_by_cc: dict[int, ButtonElement] = {}
        self._rows = ButtonRows(
            columns=columns,
            config=config,
            send_led=self._send_led,
            log=log,
        )

        self._create_button_elements()
        self._columns.add_rebuild_callback(self._on_columns_rebuilt)
        self._on_selected_track_changed.subject = song.view
        self._rebind_mute_listeners()
        self.refresh_all_leds()

    def _build_button_row(
        self, ccs: tuple[int, ...], name_prefix: str
    ) -> tuple[list[ButtonElement], list[int]]:
        """Create momentary ``ButtonElement``s for one row and index them by CC."""
        channel = self._config.midi_channel_index
        elements: list[ButtonElement] = []
        indices: list[int] = []
        for col_idx, cc in enumerate(ccs):
            button = ButtonElement(
                is_momentary=True,
                msg_type=MIDI_CC_TYPE,
                channel=channel,
                identifier=cc,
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

    def _send_led(self, cc: int, value: int) -> None:
        element = self._elements_by_cc.get(cc)
        if element is not None:
            # force=True ensures the MX12 LED is always updated on full refreshes
            # (start, Columns rebuild, Set load) regardless of send cache.
            element.send_value(value, force=True)

    def _rebind_mute_listeners(self) -> None:
        tracks = []
        indices = []
        for col_idx, track in enumerate(self._columns.track_columns):
            if liveobj_valid(track):
                tracks.append(track)
                indices.append(col_idx)
        self._on_track_mute_changed.replace_subjects(tracks, identifiers=indices)

    def _current_selected_track(self):
        if not liveobj_valid(self._song):
            return None
        try:
            return self._song.view.selected_track
        except Exception:
            return None

    def refresh_all_leds(self) -> None:
        """Send every Mute Row and Select Row LED (start, rebuild, Set load)."""
        self._rows.send_all_leds(self._current_selected_track())

    def _on_columns_rebuilt(self) -> None:
        self._rebind_mute_listeners()
        self.refresh_all_leds()

    @listens_group("value")
    def _on_mute_button_value(self, value: int, column_index: int) -> None:
        self._rows.on_mute_button(column_index, value)

    @listens_group("value")
    def _on_select_button_value(self, value: int, column_index: int) -> None:
        if liveobj_valid(self._song):
            self._rows.on_select_button(column_index, value, self._song.view)

    @listens_group("mute")
    def _on_track_mute_changed(self, column_index: int) -> None:
        self._rows.send_mute_led(column_index)

    @listens("selected_track")
    def _on_selected_track_changed(self) -> None:
        self._rows.send_select_leds(self._current_selected_track())

    def disconnect(self) -> None:
        self._columns.remove_rebuild_callback(self._on_columns_rebuilt)
        super().disconnect()
