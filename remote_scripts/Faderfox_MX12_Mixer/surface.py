"""Ableton Live 12 Control Surface for Faderfox_MX12_Mixer.

Subclasses ``ableton.v2.control_surface.SimpleControlSurface`` per
``docs/adr/0002-framework-choice.md``. Receives raw unmapped CCs from the MX12
faders, pots and recall encoder push (never sending fader/pot feedback back to
the controller; see ``docs/adr/0001-mx12-hardware-is-truth.md``), routes faders
and pots through ``MixerControls`` and ``PickupControl``, handles Mute Row,
Grey 12 Shift and Select Row buttons and LED feedback via ``ButtonsWatcher``,
and runs Hardware Recall on a double press of ``RECALL_PUSH_CC``.
"""

import traceback

import Live
from ableton.v2.base import listens, listens_group, liveobj_valid, task
from ableton.v2.control_surface import MIDI_CC_TYPE, SimpleControlSurface
from ableton.v2.control_surface.elements import EncoderElement

from .buttons_watcher import ButtonsWatcher
from .columns import Columns
from .columns_watcher import ColumnsWatcher
from .config import DEFAULT_CONFIG, MixerConfig, load_config
from .log_once import SCRIPT_NAME, OnceLogger
from .mixer_controls import MixerControl, MixerControls
from .recall import (
    RecallPushHandler,
    RecallResult,
    format_recall_summary,
    run_hardware_recall,
)


class FaderfoxMX12MixerSurface(SimpleControlSurface):
    """Control Surface for the fixed 12-Column Faderfox MX12 mixer."""

    def __init__(self, c_instance=None):
        super().__init__(c_instance=c_instance)
        # Set safe values first so disconnect() and listeners remain safe even
        # if startup fails part-way through.
        self._log_once = OnceLogger(self._c_instance.log_message, SCRIPT_NAME)
        self._config: MixerConfig = DEFAULT_CONFIG
        self._columns: Columns | None = None
        self._columns_watcher: ColumnsWatcher | None = None
        self._buttons_watcher: ButtonsWatcher | None = None
        self._mixer_controls: MixerControls | None = None
        self._recall_push_handler: RecallPushHandler | None = None
        self._recall_push_element: EncoderElement | None = None
        self._return_tracks_task = None
        self._raw_elements: list[EncoderElement] = []

        try:
            config, errors = load_config()
            self._config = config
            for error in errors:
                self._log_once(f"Invalid config: {error}")

            # Control elements and listeners must be created inside
            # component_guard() so SimpleControlSurface registers each element
            # with Live (ADR 0002).
            with self.component_guard():
                self._columns = Columns(
                    num_track_columns=self._config.num_track_columns,
                    log=self._log_once,
                )
                self._mixer_controls = MixerControls(
                    columns=self._columns,
                    config=self._config,
                    log=self._log_once,
                )
                self._recall_push_handler = RecallPushHandler(
                    double_press_seconds=self._config.double_press_seconds,
                    on_recall=self.hardware_recall,
                    log=self._log_once,
                )

                # register_disconnectable() ensures SimpleControlSurface
                # disconnects ColumnsWatcher automatically when unloading.
                # ColumnsWatcher populates self._columns straight away and fires
                # rebuild callbacks on later track/group changes via self._tasks.
                self._columns_watcher = self.register_disconnectable(
                    ColumnsWatcher(
                        song=self.song,
                        columns=self._columns,
                        tasks=self._tasks,
                        log=self._log_once,
                    )
                )
                # Register after ColumnsWatcher's initial fill so startup resolves
                # targets once below instead of twice.
                self._columns.add_rebuild_callback(self._on_columns_rebuilt)

                # Adding or removing return tracks changes track.mixer_device.sends
                # without firing song.tracks, so refresh targets on the next tick.
                self._return_tracks_task = self._tasks.add(
                    task.run(self._on_return_tracks_refreshed)
                )
                self._return_tracks_task.kill()
                self._on_return_tracks_changed.subject = self.song

                self._create_raw_cc_elements()
                self._create_recall_push_element()
                self._refresh_mixer_targets(columns_rebuilt=True)

                # ButtonsWatcher owns the momentary Mute Row, Shift and Select
                # Row buttons and their track.mute / selected_track listeners.
                self._buttons_watcher = self.register_disconnectable(
                    ButtonsWatcher(
                        song=self.song,
                        columns=self._columns,
                        config=self._config,
                        log=self._log_once,
                    )
                )

            if self._buttons_watcher is not None:
                self._buttons_watcher.refresh_all_leds()

            self._c_instance.log_message(f"[{SCRIPT_NAME}] Started.")
        except Exception:  # Never raise into Live.
            self._log_once(f"Could not start:\n{traceback.format_exc()}")

    def _create_raw_cc_elements(self) -> None:
        """Create unmapped raw CC elements for every MX12 fader and pot.

        Never calls connect_to() and sets is_feedback_enabled=False so Live
        forwards raw 0-127 CCs to our listener without mapping them or sending
        fader/pot feedback back to the MX12 (see ADR 0001 and ADR 0002).
        """
        channel = self._config.midi_channel_index
        elements: list[EncoderElement] = []
        controls = self._mixer_controls.controls
        for control in controls:
            element = EncoderElement(
                MIDI_CC_TYPE,
                channel,
                control.cc,
                Live.MidiMap.MapMode.absolute,
                is_feedback_enabled=False,
                name=control.name,
            )
            elements.append(element)

        self._raw_elements = elements
        # Passing identifiers=controls delivers the matching MixerControl as
        # the second argument of _on_control_cc_value(value, control).
        self._on_control_cc_value.replace_subjects(elements, identifiers=controls)

    def _create_recall_push_element(self) -> None:
        """Create the unmapped raw CC element for the MX12 recall encoder push.

        Uses ``EncoderElement(..., is_feedback_enabled=False)`` rather than
        ``ButtonElement`` so Live never sends LED reset messages to the encoder
        push CC (see ADR 0002).
        """
        self._recall_push_element = EncoderElement(
            MIDI_CC_TYPE,
            self._config.midi_channel_index,
            self._config.recall_push_cc,
            Live.MidiMap.MapMode.absolute,
            is_feedback_enabled=False,
            name="MX12_Recall_Push",
        )
        self._on_recall_push_value.subject = self._recall_push_element

    def _rebind_parameter_listeners(self) -> None:
        """Attach ``DeviceParameter.value`` listeners for all active targets."""
        targets = []
        controls = []
        for control in self._mixer_controls.controls:
            if liveobj_valid(control.target):
                targets.append(control.target)
                controls.append(control)
        self._on_parameter_value_changed.replace_subjects(targets, identifiers=controls)

    def _refresh_mixer_targets(self, *, columns_rebuilt: bool) -> None:
        """Re-resolve fader/pot targets and re-attach parameter listeners."""
        if self._mixer_controls is None:
            return
        try:
            self._mixer_controls.refresh_targets(columns_rebuilt=columns_rebuilt)
            self._rebind_parameter_listeners()
        except Exception:  # Never raise into Live.
            self._log_once(
                f"Unexpected error refreshing mixer targets:\n{traceback.format_exc()}"
            )

    def hardware_recall(self) -> RecallResult:
        """Force every known MX12 Hardware Position onto Live, skipping automation."""
        if self._mixer_controls is None:
            return RecallResult(applied=0, skipped_unknown=0, skipped_automated=0)
        try:
            result = run_hardware_recall(
                self._mixer_controls.controls, log=self._log_once
            )
            # Log every intentional Hardware Recall directly (not via OnceLogger)
            # so repeated recalls with identical counts still appear in Log.txt.
            self._c_instance.log_message(
                f"[{SCRIPT_NAME}] {format_recall_summary(result)}"
            )
            return result
        except Exception:  # Never raise into Live.
            self._log_once(
                f"Unexpected error during Hardware Recall:\n{traceback.format_exc()}"
            )
            return RecallResult(applied=0, skipped_unknown=0, skipped_automated=0)

    def _on_columns_rebuilt(self) -> None:
        self._refresh_mixer_targets(columns_rebuilt=True)

    @listens("return_tracks")
    def _on_return_tracks_changed(self) -> None:
        # Defer work onto the next tick so we never mutate state during a
        # Live notification burst.
        try:
            if self._return_tracks_task is not None:
                self._return_tracks_task.restart()
        except Exception:  # Never raise into Live.
            self._log_once(
                f"Unexpected error scheduling return-track refresh:\n"
                f"{traceback.format_exc()}"
            )

    def _on_return_tracks_refreshed(self) -> None:
        self._refresh_mixer_targets(columns_rebuilt=False)

    @listens_group("value")
    def _on_control_cc_value(self, value: int, control: MixerControl) -> None:
        try:
            control.on_hardware_value(value)
        except Exception:  # Never raise into Live.
            self._log_once(
                f"Unexpected error handling {control.name} CC {control.cc}:\n"
                f"{traceback.format_exc()}"
            )

    @listens("value")
    def _on_recall_push_value(self, value: int) -> None:
        if self._recall_push_handler is None:
            return
        try:
            self._recall_push_handler.on_cc_value(value)
        except Exception:  # Never raise into Live.
            self._log_once(
                f"Unexpected error handling recall push CC "
                f"{self._config.recall_push_cc}:\n{traceback.format_exc()}"
            )

    @listens_group("value")
    def _on_parameter_value_changed(self, control: MixerControl) -> None:
        # DeviceParameter.value notifications pass no value argument (unlike
        # EncoderElement.value above), so only our identifier arrives here.
        # Listeners only update Python Pick-up state, never the Live Set.
        try:
            control.on_live_value_changed()
        except Exception:  # Never raise into Live.
            self._log_once(
                f"Unexpected error handling Live value change for {control.name}:\n"
                f"{traceback.format_exc()}"
            )

    def update_display(self) -> None:
        """Keep Grey 12's Shift/pin LED in sync when the E16 unpins externally."""
        try:
            if self._buttons_watcher is not None:
                self._buttons_watcher.sync_shift_led()
        except Exception:  # Never raise into Live.
            self._log_once(
                f"Unexpected error syncing Shift LED:\n{traceback.format_exc()}"
            )
        super().update_display()

    def refresh_state(self) -> None:
        """Re-send all button LEDs when Live loads a Set or MIDI ports change."""
        try:
            super().refresh_state()
            if self._buttons_watcher is not None:
                self._buttons_watcher.refresh_all_leds()
        except Exception:  # Never raise into Live.
            self._log_once(
                f"Unexpected error during refresh_state:\n{traceback.format_exc()}"
            )

    def disconnect(self) -> None:
        """Clean up tasks, listeners and controls when Live unloads the script."""
        try:
            if self._return_tracks_task is not None:
                self._return_tracks_task.kill()
            if self._columns is not None:
                self._columns.remove_rebuild_callback(self._on_columns_rebuilt)
            self._c_instance.log_message(f"[{SCRIPT_NAME}] Disconnected.")
        except Exception:  # Never raise into Live.
            self._log_once(
                f"Unexpected error during disconnect:\n{traceback.format_exc()}"
            )
        finally:
            super().disconnect()
