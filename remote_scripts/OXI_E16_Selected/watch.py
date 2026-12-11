"""Live-side structure watcher for OXI_E16_Selected.

Subclasses ``ableton.v2.base.EventObject`` per ``docs/adr/0002-framework-choice.md``.
Owns every Live listener that triggers an E16 refresh:

- static Song listeners (``song.view.selected_track``, ``song.return_tracks``
  and ``song.tracks``);
- dynamic listeners rebuilt on every refresh for the Selected Track, optional
  mirrored track (e.g. ``FX Bus`` while on a Return Track), and Main Track
  (track ``devices``, Selected Track ``name`` for the Title, Rack ``chains``
  and ``visible_macro_count``, chain ``devices``, and visible macro ``name``),
  plus the Overbridge Host Track's ``name`` and ``devices``.

Every listener only calls ``on_change()`` (which schedules a single batched
refresh on Live's next tick); listeners never change the Live Set.

This module imports ``ableton.v2``, so unlike ``watch_targets.py`` it only runs
inside Live and has no unit tests.
"""

from ableton.v2.base import EventObject, Slot, has_event, listens, liveobj_valid

from .watch_targets import (
    EVENT_RETURN_TRACKS,
    EVENT_SELECTED_TRACK,
    EVENT_TRACKS,
    collect_watch_subscriptions,
)


class StructureWatcher(EventObject):
    """Watch Live's Song, Selected Track and Main Track for refresh triggers."""

    def __init__(self, song, on_change, log=None, *a, **k):
        """Attach static Song listeners; call ``rebuild()`` to watch tracks.

        Args:
            song: Live's ``Song`` (the surface's ``self.song``).
            on_change: zero-argument callback to schedule a batched refresh.
            log: optional ``log_once.OnceLogger`` for unexpected Live errors.

        Create this inside the surface's ``component_guard()`` (docs/adr/0002).
        """
        # *a and **k forward any extra positional/keyword arguments required by
        # ableton.v2's EventObject base class.
        super().__init__(*a, **k)
        self._on_change = on_change
        self._log = log
        self._dynamic_slots: list[Slot] = []

        if liveobj_valid(song):
            try:
                # @listens turns each method below into an ableton.v2 slot
                # descriptor; setting .subject attaches the Live listener and
                # EventObject disconnects it automatically on teardown.
                # Both Song.View.selected_track and Song.return_tracks are
                # confirmed observable in the Cycling '74 Live Object Model docs.
                if liveobj_valid(song.view):
                    self.__on_selected_track_changed.subject = song.view
                self.__on_return_tracks_changed.subject = song
                # Song.tracks is confirmed observable; it fires when a track
                # is added, removed or moved, which can create or remove the
                # Overbridge Host Track.
                self.__on_tracks_changed.subject = song
            except Exception as exc:  # Never raise into Live.
                self._log_problem(f"Could not attach Song listeners: {exc}")

    @listens(EVENT_SELECTED_TRACK)
    def __on_selected_track_changed(self) -> None:
        self._notify_change()

    @listens(EVENT_RETURN_TRACKS)
    def __on_return_tracks_changed(self) -> None:
        self._notify_change()

    @listens(EVENT_TRACKS)
    def __on_tracks_changed(self) -> None:
        self._notify_change()

    def _notify_change(self) -> None:
        """Schedule a refresh without mutating Live inside a notification."""
        try:
            self._on_change()
        except Exception as exc:  # Never raise into Live.
            self._log_problem(f"Could not schedule refresh from listener: {exc}")

    def _log_problem(self, message: str) -> None:
        if self._log is not None:
            self._log(message)

    def _clear_dynamic_slots(self) -> None:
        """Disconnect every track/Rack/chain/macro slot so none leak on deselection."""
        slots = self._dynamic_slots
        self._dynamic_slots = []
        for slot in slots:
            try:
                slot.disconnect()
            except Exception as exc:  # Keep disconnecting the rest.
                self._log_problem(f"Could not remove a structure listener: {exc}")

    def _attach_dynamic_slot(self, subject, event_name: str) -> None:
        """Attach one Slot for ``(subject, event_name)`` if Live supports it.

        Track.devices, Track.name, RackDevice.chains, RackDevice.visible_macro_count
        and Chain.devices are confirmed observable in the Live Object Model docs.
        *verify*: DeviceParameter.name exposes add_name_listener in Live 12's
        Python API (midiremotescripts.structure-void.com) but is listed as get-only
        in Cycling '74's Max LOM docs; check on real Live 12 whether macro renames
        fire it. Guarding with has_event handles any unsupported object cleanly.
        """
        if not liveobj_valid(subject):
            return
        try:
            if not has_event(subject, event_name):
                self._log_problem(
                    f"Live does not expose '{event_name}' listener on "
                    f"{type(subject).__name__}; skipping"
                )
                return
            # Slot.__init__ connects immediately. We manage these standalone
            # Slots in self._dynamic_slots (rather than register_slot, which
            # keeps disconnectables for the object's full lifetime) so rebuild()
            # can disconnect and discard old track/device listeners cleanly.
            slot = Slot(
                subject=subject,
                listener=self._notify_change,
                event_name=event_name,
            )
        except Exception as exc:  # Never raise into Live.
            self._log_problem(f"Could not watch '{event_name}': {exc}")
            return
        self._dynamic_slots.append(slot)

    def rebuild(
        self,
        selected_track,
        main_track,
        host_track=None,
        mode_parameters=(),
        mirror_track=None,
    ) -> None:
        """Drop all old dynamic listeners and attach listeners for watched tracks.

        Safe to call after a track or device is deleted: dead Live objects are
        skipped without raising.
        """
        self._clear_dynamic_slots()
        for subscription in collect_watch_subscriptions(
            selected_track,
            main_track,
            host_track,
            mode_parameters,
            mirror_track=mirror_track,
        ):
            self._attach_dynamic_slot(subscription.subject, subscription.event_name)

    @property
    def listener_count(self) -> int:
        """Return the number of currently connected dynamic listeners (for debug checks)."""
        # Generator expression: counts connected slots without building a temp list.
        return sum(1 for slot in self._dynamic_slots if slot.is_connected)

    def disconnect(self) -> None:
        """Disconnect every dynamic and static listener before Live unloads the script."""
        self._clear_dynamic_slots()
        super().disconnect()
