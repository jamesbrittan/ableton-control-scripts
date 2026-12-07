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

from .config import DEFAULT_CONFIG, load_config
from .log_once import OnceLogger
from .mapping import apply_encoder_plan, build_encoder_plan


class OXIE16SelectedSurface(SimpleControlSurface):
    """Control Surface mapping E16 encoders to Selected/Main Tagged Parameters."""

    def __init__(self, c_instance=None):
        super().__init__(c_instance=c_instance)
        # Set safe values first, so disconnect() and refresh() work even if
        # something below fails part-way through.
        self._log = OnceLogger(self._c_instance.log_message)
        self._config = DEFAULT_CONFIG
        self._encoders: dict[int, EncoderElement] = {}
        self._refresh_task = None

        try:
            config, errors = load_config()
            self._config = config
            for error in errors:
                self._log(f"Invalid config: {error}")

            # Control elements and listeners must be created inside
            # component_guard() so SimpleControlSurface registers each control
            # and batches MIDI map rebuilds (docs/adr/0002).
            with self.component_guard():
                self._create_encoders()
                # A task that runs refresh() once, then stops. kill() parks it
                # until a listener calls restart(); several restarts in one
                # tick still refresh only once, on the next tick, outside any
                # Live notification (docs/adr/0002).
                self._refresh_task = self._tasks.add(task.run(self.refresh))
                self._refresh_task.kill()
                self._on_selected_track_changed.subject = self.song.view

            self._log("Started.")
            self.refresh()
        except Exception:  # Never raise into Live.
            self._log(f"Could not start:\n{traceback.format_exc()}")

    def _create_encoders(self) -> None:
        """Create the 16 absolute CC EncoderElements with Live-native feedback."""
        channel = self._config.midi_channel_index
        # enumerate(..., start=1) numbers the encoders 1-16 rather than 0-15.
        for encoder_num, cc in enumerate(self._config.encoder_ccs, start=1):
            self._encoders[encoder_num] = EncoderElement(
                MIDI_CC_TYPE,
                channel,
                cc,
                Live.MidiMap.MapMode.absolute,
                is_feedback_enabled=True,
                name=f"E16_Encoder_{encoder_num}",
            )

    def schedule_refresh(self) -> None:
        """Schedule one batched refresh on Live's next tick."""
        if self._refresh_task is not None:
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
                self._log(warning)

            # Wrapping all connect_to / release_parameter calls in one
            # component_guard() produces a single MIDI map rebuild.
            with self.component_guard():
                problems = apply_encoder_plan(self._encoders, plan)
            for problem in problems:
                self._log(problem)
        except Exception:  # Never raise into Live.
            self._log(f"Unexpected error during refresh:\n{traceback.format_exc()}")

    def disconnect(self) -> None:
        """Release all mapped parameters cleanly before Live unloads the script."""
        try:
            for encoder_num, encoder in self._encoders.items():
                try:
                    encoder.release_parameter()
                except Exception:  # Keep releasing the others.
                    self._log(f"Encoder {encoder_num} could not be released on disconnect")
            self._log("Disconnected.")
        finally:
            super().disconnect()
