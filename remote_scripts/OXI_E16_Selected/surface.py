"""Ableton Live 12 Control Surface for OXI_E16_Selected.

Subclasses ``ableton.v2.control_surface.SimpleControlSurface`` per
``docs/adr/0002-framework-choice.md``. Creates 16 absolute CC encoders with
Live-native parameter mapping and feedback, watches Live's Song, Selected Track
and Main Track via ``StructureWatcher``, sends OLED Labels, Title and optional
14-bit Values over SysEx via ``E16Display``, responds to incoming ``04`` Hello
messages with a full refresh and resend, and triggers MX12 Hardware Recall on
a double press of ``RECALL_TRIGGER_CC`` or incoming SysEx ``05``.
"""

import traceback

import Live
from ableton.v2.base import has_event, listens, listens_group, liveobj_valid, task
from ableton.v2.control_surface import MIDI_CC_TYPE, SimpleControlSurface
from ableton.v2.control_surface.elements import EncoderElement, SysexElement

from .config import DEFAULT_CONFIG, load_config
from .display import E16Display
from .log_once import OnceLogger
from .mapping import apply_encoder_plan, build_encoder_plan, read_items
from .recall_trigger import RecallTrigger
from .sysex import SYSEX_START, MessageKind
from .watch import StructureWatcher


class OXIE16SelectedSurface(SimpleControlSurface):
    """Control Surface mapping E16 encoders to Selected/Main Tagged Parameters."""

    def __init__(self, c_instance=None):
        super().__init__(c_instance=c_instance)
        # Set safe values first, so disconnect() and refresh() work even if
        # something below fails part-way through.
        self._log = OnceLogger(self._c_instance.log_message)
        self._config = DEFAULT_CONFIG
        self._encoders: dict[int, EncoderElement] = {}
        self._recall_trigger_element: EncoderElement | None = None
        self._recall_trigger: RecallTrigger | None = None
        self._sysex_element: SysexElement | None = None
        self._display: E16Display | None = None
        self._refresh_task = None
        self._title_restore_task = None
        self._force_resend = False
        self._watcher: StructureWatcher | None = None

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
                self._display = E16Display(
                    send_midi=self._send_midi,
                    short_names=self._config.short_names_dict(),
                    manufacturer_id=self._config.sysex_manufacturer_id,
                    send_sysex_values=self._config.send_sysex_values,
                    log=self._log,
                )
                self._recall_trigger = RecallTrigger(
                    double_press_seconds=self._config.double_press_seconds,
                    mx12_script_package=self._config.mx12_script_package,
                    show_temporary_title=self._display.show_temporary_title,
                    restore_normal_title=self._restore_normal_title,
                    schedule_restore=self._schedule_title_restore,
                    log=self._log,
                )
                self._create_recall_trigger_element()
                self._create_sysex_element()
                # A task that runs refresh() once, then stops. kill() parks it
                # until a listener calls restart(); several restarts in one
                # tick still refresh only once, on the next tick, outside any
                # Live notification (docs/adr/0002).
                self._refresh_task = self._tasks.add(task.run(self.refresh))
                self._refresh_task.kill()
                # register_disconnectable ensures super().disconnect() tears
                # down all static and dynamic listeners on script unload.
                self._watcher = self.register_disconnectable(
                    StructureWatcher(self.song, self.schedule_refresh, log=self._log)
                )

            self._log("Started.")
            # Script start always sends all 16 Labels and the Title.
            self.refresh(force_resend=True)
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

    def _create_recall_trigger_element(self) -> None:
        """Create the unmapped raw CC element for the Hardware Recall trigger.

        Never calls connect_to() and sets is_feedback_enabled=False so Live
        forwards raw CC values to ``_on_recall_trigger_value`` without mapping
        the CC to any parameter or sending feedback back to the E16 (ADR 0002).
        """
        self._recall_trigger_element = EncoderElement(
            MIDI_CC_TYPE,
            self._config.midi_channel_index,
            self._config.recall_trigger_cc,
            Live.MidiMap.MapMode.absolute,
            is_feedback_enabled=False,
            name="E16_Recall_Trigger",
        )
        self._on_recall_trigger_value.subject = self._recall_trigger_element

    def _create_sysex_element(self) -> None:
        """Create the incoming SysEx listener for our manufacturer ID.

        Using SysexElement with sysex_identifier=(0xF0, mfr_id) routes incoming
        SysEx through SimpleControlSurface's forwarding registry and suppresses
        Live's "Got unknown sysex message" log warnings (docs/adr/0002).
        """
        self._sysex_element = SysexElement(
            sysex_identifier=(SYSEX_START, self._config.sysex_manufacturer_id),
            name="E16_SysEx",
        )
        # @listens turns _on_sysex_value into an ableton.v2 slot descriptor;
        # assigning .subject attaches the listener and EventObject disconnects
        # it automatically when the script unloads.
        self._on_sysex_value.subject = self._sysex_element

    def _schedule_title_restore(self, seconds: float, callback) -> None:
        """Cancel any pending Title restore and schedule a new one after ``seconds``."""
        if self._title_restore_task is not None:
            try:
                self._title_restore_task.kill()
            except Exception as exc:  # Never raise into Live.
                self._log(f"Could not cancel previous Title restore task: {exc}")
        # task.sequence(task.wait(s), task.run(fn)) waits s seconds on Live's
        # TaskGroup timer, runs fn once, then auto-removes itself (ADR 0002).
        self._title_restore_task = self._tasks.add(
            task.sequence(task.wait(seconds), task.run(callback))
        )

    def _restore_normal_title(self) -> None:
        """Clear any temporary recall Title and resend the current track Title."""
        if self._display is None:
            return
        try:
            self._display.clear_temporary_title()
        except Exception:  # Never raise into Live.
            self._log(
                f"Unexpected error restoring normal Title:\n{traceback.format_exc()}"
            )

    def _rebind_value_listeners(self, parameters) -> None:
        """Watch mapped parameter values when ``SEND_SYSEX_VALUES`` is enabled."""
        if not self._config.send_sysex_values:
            return
        subjects = []
        identifiers = []
        # sorted() visits encoder numbers in ascending order (1-16).
        for encoder_num, parameter in sorted(parameters.items()):
            try:
                if liveobj_valid(parameter) and has_event(parameter, "value"):
                    subjects.append(parameter)
                    identifiers.append((encoder_num, parameter))
            except Exception as exc:  # Skip a deleted/unreadable parameter.
                self._log(
                    f"Could not inspect value listener for encoder {encoder_num}: {exc}"
                )
        try:
            # replace_subjects disconnects every old parameter listener first,
            # then passes each (encoder_num, parameter) tuple to the callback.
            self._on_mapped_parameter_value_changed.replace_subjects(
                subjects, identifiers=identifiers
            )
        except Exception as exc:  # Never raise into Live.
            self._log(f"Could not bind SysEx parameter value listeners: {exc}")

    def schedule_refresh(self, *, force_resend: bool = False) -> None:
        """Schedule one batched refresh on Live's next tick."""
        if force_resend:
            # Sticky flag: if a normal listener also calls schedule_refresh()
            # in the same tick, the full resend is preserved.
            self._force_resend = True
        if self._refresh_task is not None:
            try:
                self._refresh_task.restart()
            except Exception as exc:  # Never raise into Live.
                self._log(f"Could not schedule refresh: {exc}")

    def refresh_state(self) -> None:
        """Re-sync mappings, listeners and SysEx on Set load or MIDI port change."""
        try:
            super().refresh_state()
            self.schedule_refresh(force_resend=True)
        except Exception:  # Never raise into Live.
            self._log(
                f"Unexpected error during refresh_state:\n{traceback.format_exc()}"
            )

    @listens("value")
    def _on_recall_trigger_value(self, value: int) -> None:
        """Handle raw CC input from ``RECALL_TRIGGER_CC`` (value > 0 = press)."""
        if self._recall_trigger is None:
            return
        try:
            self._recall_trigger.on_cc_value(value)
        except Exception:  # Never raise into Live.
            self._log(
                f"Unexpected error handling recall trigger CC "
                f"{self._config.recall_trigger_cc}:\n{traceback.format_exc()}"
            )

    @listens("value")
    def _on_sysex_value(self, payload) -> None:
        """Handle incoming E16 SysEx messages (``04`` Hello and ``05`` Recall press)."""
        if self._display is None:
            return
        try:
            message = self._display.decode_incoming_sysex(payload)
            if message is None:
                return
            if message.kind is MessageKind.HELLO:
                # Defer full refresh + resend onto Live's next tick so the
                # listener never mutates Live state directly.
                self.schedule_refresh(force_resend=True)
            elif message.kind is MessageKind.RECALL_PRESS:
                if self._recall_trigger is not None:
                    self._recall_trigger.on_press()
        except Exception:  # Never raise into Live.
            self._log(
                f"Unexpected error handling incoming SysEx:\n{traceback.format_exc()}"
            )

    # @listens_group manages a dynamic SlotGroup of parameter value listeners;
    # EventObject disconnects all of them automatically when the script unloads.
    @listens_group("value")
    def _on_mapped_parameter_value_changed(self, binding) -> None:
        """Send a ``02`` Value SysEx update when a mapped parameter moves.

        Live's DeviceParameter.value notification passes no value argument, so
        only our ``(encoder_num, parameter)`` identifier arrives here. This
        listener only reads parameter state and sends SysEx MIDI.
        """
        if self._display is None or not self._config.send_sysex_values:
            return
        try:
            encoder_num, parameter = binding
            self._display.send_parameter_value(encoder_num, parameter)
        except Exception:  # Never raise into Live.
            self._log(
                f"Unexpected error sending SysEx parameter value:\n"
                f"{traceback.format_exc()}"
            )

    def refresh(self, *, force_resend: bool = False) -> None:
        """Rebuild listeners, encoder bindings and OLED Labels/Title."""
        try:
            force = force_resend or self._force_resend
            self._force_resend = False

            selected_track = self.song.view.selected_track
            main_track = self.song.master_track
            return_tracks = read_items(self.song, "return_tracks")

            if self._watcher is not None:
                self._watcher.rebuild(selected_track, main_track)

            plan = build_encoder_plan(
                sections=self._config.sections,
                selected_track=selected_track,
                main_track=main_track,
                tag_prefix=self._config.tag_prefix,
                return_tracks=return_tracks,
            )
            for warning in plan.warnings:
                self._log(warning)

            # Wrapping all connect_to / release_parameter calls in one
            # component_guard() produces a single MIDI map rebuild.
            with self.component_guard():
                problems = apply_encoder_plan(self._encoders, plan)
                self._rebind_value_listeners(plan.parameters)
            for problem in problems:
                self._log(problem)

            if self._display is not None:
                self._display.refresh(plan, selected_track, force=force)
        except Exception:  # Never raise into Live.
            self._log(f"Unexpected error during refresh:\n{traceback.format_exc()}")

    def disconnect(self) -> None:
        """Release all mapped parameters cleanly before Live unloads the script."""
        try:
            if self._refresh_task is not None:
                try:
                    self._refresh_task.kill()
                except Exception:  # Keep cleaning up and never raise into Live.
                    self._log(
                        f"Could not stop refresh task on disconnect:\n"
                        f"{traceback.format_exc()}"
                    )
            if self._title_restore_task is not None:
                try:
                    self._title_restore_task.kill()
                except Exception:  # Keep releasing encoders and never raise into Live.
                    self._log(
                        f"Could not stop Title restore task on disconnect:\n"
                        f"{traceback.format_exc()}"
                    )
            for encoder_num, encoder in self._encoders.items():
                try:
                    encoder.release_parameter()
                except Exception:  # Keep releasing the others.
                    self._log(
                        f"Encoder {encoder_num} could not be released on disconnect"
                    )
            self._log("Disconnected.")
        except Exception:  # Never raise into Live.
            self._log(f"Unexpected error during disconnect:\n{traceback.format_exc()}")
        finally:
            super().disconnect()
