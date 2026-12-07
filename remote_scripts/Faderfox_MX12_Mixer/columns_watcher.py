"""Live-side listener that keeps the pure ``Columns`` model up to date.

Follows docs/adr/0002-framework-choice.md:

- ``@listens`` slots on an ``EventObject`` are disconnected automatically when
  ``disconnect()`` runs, so no Live listener is ever left attached.
- Live notifications only *schedule* an update. The update itself runs on the
  next tick from the surface's task group, so ``Columns`` callbacks (T7-T9)
  may change the Set without hitting Live's "Changes cannot be triggered by
  notifications" error, and a burst of notifications (for example both
  ``tracks`` and ``visible_tracks`` firing for one edit) costs one update.

This module imports ``ableton.v2``, so unlike ``columns.py`` it only runs
inside Live and has no unit tests.
"""

from ableton.v2.base import EventObject, listens, liveobj_valid, task


class ColumnsWatcher(EventObject):
    """Update a ``Columns`` model whenever Live's track list changes."""

    def __init__(self, song, columns, tasks, log=None, *a, **k):
        """Start listening and fill ``columns`` straight away.

        Args:
            song: Live's ``Song`` (the surface's ``self.song``).
            columns: the ``columns.Columns`` model to keep up to date.
            tasks: the surface's task group (``self._tasks`` in the surface).
            log: a ``log_once.OnceLogger`` for problems reading the Set.

        Create this inside the surface's ``component_guard()`` (docs/adr/0002).
        """
        super().__init__(*a, **k)
        self._song = song
        self._columns = columns
        self._log = log

        # A task that runs ``_update_columns`` once, then stops. ``kill()``
        # parks it until a listener calls ``restart()``; several restarts in
        # one tick still run it only once on the next tick.
        self._update_task = tasks.add(task.run(self._update_columns))
        self._update_task.kill()

        # Live fires ``tracks`` when tracks are added, deleted or reordered.
        # *verify*: regrouping a track is expected to fire ``tracks`` too;
        # ``visible_tracks`` is a safety net in case it only fires that one.
        # Folding a group fires ``visible_tracks`` but leaves the Columns
        # unchanged, so ``Columns.update`` runs no callbacks for it.
        self.__on_tracks_changed.subject = song
        self.__on_visible_tracks_changed.subject = song

        # Safe to read the Set directly here: this runs at script start, not
        # inside a Live notification.
        self._update_columns()

    @listens("tracks")
    def __on_tracks_changed(self):
        self._update_task.restart()

    @listens("visible_tracks")
    def __on_visible_tracks_changed(self):
        self._update_task.restart()

    def _update_columns(self):
        if not liveobj_valid(self._song):
            return
        try:
            tracks = self._song.tracks
            main_track = self._song.master_track
        except Exception as exc:
            if self._log is not None:
                self._log(f"Could not read the Set's tracks: {exc}")
            return
        self._columns.update(tracks, main_track)

    def disconnect(self):
        self._update_task.kill()
        super().disconnect()
