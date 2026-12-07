"""Ableton Live 12 Control Surface for OXI_E16_Selected.

Subclasses ``ableton.v2.control_surface.SimpleControlSurface`` per
``docs/adr/0002-framework-choice.md``. Creates 16 absolute CC encoders with
Live-native parameter mapping and feedback, and refreshes their assignments
whenever the Selected Track changes.
"""

import traceback

import Live
from ableton.v2.base import listens, task
from ableton.v2.control_surface import MIDI_CC_TYPE, SimpleControlSurface
from ableton.v2.control_surface.elements import EncoderElement

from .config import E16Config, load_config
from .mapping import apply_encoder_plan, build_encoder_plan

_LOG_PREFIX = "[OXI_E16_Selected]"


class OXIE16SelectedSurface(SimpleControlSurface):
    """Control Surface mapping E16 encoders to Selected/Main Tagged Parameters."""

    def __init__(self, c_instance=None):
        super().__init__(c_instance=c_instance)
        self._logged_messages: set[str] = set()
        self._config: E16Config
        self._encoders: dict[int, EncoderElement] = {}

        config, errors = load_config()
        self._config = config
        for error in errors:
            self._log_once(f"Invalid config: {error}")
        if errors:
            self._log_once("Falling back to default configuration.")

        # Control elements and listeners must be created inside component_guard()
        # so SimpleControlSurface registers each control and batches rebuilds.
        with self.component_guard():
            self._create_encoders()
            # Coalesced refresh task: restarting it inside listeners schedules
            # a single refresh on Live's next display tick, avoiding re-entrant
            # changes during LOM notifications (see ADR 0002).
            self._refresh_task = self._tasks.add(task.run(self.refresh))
            self._refresh_task.kill()
            self._on_selected_track_changed.subject = self.song.view

        self._log("Started.")
        self.refresh()

    def _log(self, message: str) -> None:
        """Write one prefixed line to Live's ``Log.txt``."""
        self._c_instance.log_message(f"{_LOG_PREFIX} {message}")

    def _log_once(self, message: str) -> None:
        """Write ``message`` to ``Log.txt`` at most once per session."""
        if message not in self._logged_messages:
            self._logged_messages.add(message)
            self._log(message)

    def _create_encoders(self) -> None:
        """Create the 16 absolute CC EncoderElements with Live-native feedback."""
        channel = self._config.midi_channel_index
        for index, cc in enumerate(self._config.encoder_ccs, start=1):
            self._encoders[index] = EncoderElement(
                MIDI_CC_TYPE,
                channel,
                cc,
                Live.MidiMap.MapMode.absolute,
                is_feedback_enabled=True,
                name=f"E16_Encoder_{index}",
            )

    def schedule_refresh(self) -> None:
        """Schedule one batched refresh on Live's next tick."""
        self._refresh_task.restart()

    @listens("selected_track")
    def _on_selected_track_changed(self) -> None:
        self.schedule_refresh()

    def refresh(self) -> None:
        """Rebuild encoder-to-parameter bindings for the current Live state."""
        try:
            plan = build_encoder_plan(
                sections=self._config.sections,
                selected_track=self.song.view.selected_track,
                main_track=self.song.master_track,
                tag_prefix=self._config.tag_prefix,
            )
            for warning in plan.warnings:
                self._log_once(warning)

            # Wrapping all connect_to / release_parameter calls in one
            # component_guard() produces a single MIDI map rebuild.
            with self.component_guard():
                apply_encoder_plan(self._encoders, plan)
        except Exception:  # Never raise into Live.
            self._log_once(
                f"Unexpected error during refresh:\n{traceback.format_exc()}"
            )

    def disconnect(self) -> None:
        """Release all mapped parameters cleanly before Live unloads the script."""
        try:
            for encoder in self._encoders.values():
                encoder.release_parameter()
            self._log("Disconnected.")
        except Exception:  # Never raise into Live.
            self._log_once(
                f"Unexpected error during disconnect:\n{traceback.format_exc()}"
            )
        finally:
            super().disconnect()
