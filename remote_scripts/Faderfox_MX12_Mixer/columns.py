"""MX12 Column mapping: which Live track each of the 12 Columns controls.

Columns 1-11 are the first 11 Top-level Tracks in order (tracks where
``track.is_grouped`` is false). Column 12 is always the Main Track
(``song.master_track``). Folding or unfolding a Group Track never changes
the Columns.

This is a pure model: it works on whatever track list it is given and never
listens to Live itself. ``columns_watcher.py`` owns the Live listeners and
calls ``Columns.update()`` on the next tick (docs/adr/0002), so rebuild
callbacks never run inside a Live notification.

This module imports only the Python standard library so it can be unit-tested
outside Live.
"""

from collections.abc import Callable, Iterable
from typing import Any


def _is_live_object(obj: Any) -> bool:
    """Return True if ``obj`` is a Live object that still exists.

    Mirrors ``ableton.v2.base.liveobj_valid`` (``return obj != None`` in
    ``ableton/v2/base/live_api_utils.py``, decompiled Live 12 scripts). A
    deleted Live track is still a Python object, but Live's own ``!=``
    comparison reports it as equal to ``None``.
    """
    try:
        return obj != None  # noqa: E711 (deliberate: see docstring)
    except Exception:
        return False


def _is_top_level(track: Any) -> bool:
    """Return True for a live track that is not inside a group.

    Reading ``is_grouped`` on a track Live has just deleted can raise, so any
    error counts as "not a Top-level Track" rather than escaping into Live.
    """
    try:
        return _is_live_object(track) and not track.is_grouped
    except Exception:
        return False


def _same_track(left: Any, right: Any) -> bool:
    """Compare two Column entries the way ``ableton.v2.base.liveobj_changed`` does."""
    return left == right and type(left) is type(right)


def select_column_tracks(
    tracks: Iterable[Any],
    main_track: Any,
    num_track_columns: int,
) -> tuple[Any, ...]:
    """Build the Column tuple from Live's track list and the Main Track.

    Returns ``num_track_columns + 1`` entries: the first ``num_track_columns``
    Top-level Tracks (``None`` for each Column the Set has no track for),
    then the Main Track (``None`` if unavailable).
    """
    top_level: list[Any] = []
    for track in tracks:
        if len(top_level) == num_track_columns:
            break
        if _is_top_level(track):
            top_level.append(track)

    top_level.extend([None] * (num_track_columns - len(top_level)))
    top_level.append(main_track if _is_live_object(main_track) else None)
    return tuple(top_level)


class Columns:
    """The current Column mapping, plus callbacks run whenever it changes."""

    def __init__(
        self,
        num_track_columns: int,
        log: Callable[[str], None] | None = None,
    ) -> None:
        """Start with every Column empty.

        Args:
            num_track_columns: the validated ``MixerConfig.num_track_columns``.
            log: where to report problems; pass a ``log_once.OnceLogger`` so
                each message is prefixed and logged once per session.
        """
        self._num_track_columns = num_track_columns
        self._log = log
        self._tracks: tuple[Any, ...] = (None,) * (num_track_columns + 1)
        self._callbacks: list[Callable[[], None]] = []

    @property
    def tracks(self) -> tuple[Any, ...]:
        """Every Column's track: Columns 1-11, then the Main Track (Column 12)."""
        return self._tracks

    @property
    def track_columns(self) -> tuple[Any, ...]:
        """Columns 1-11 only; a Column with no track is ``None``."""
        return self._tracks[: self._num_track_columns]

    @property
    def main_track(self) -> Any:
        """The Main Track in the last Column (Column 12)."""
        return self._tracks[self._num_track_columns]

    def track_for_column(self, column_index: int) -> Any:
        """Return the track in 0-based Column ``column_index``, or ``None``."""
        if 0 <= column_index < len(self._tracks):
            return self._tracks[column_index]
        return None

    def column_for_track(self, track: Any) -> int | None:
        """Return the 0-based Column holding ``track``, or ``None`` if it has none."""
        if not _is_live_object(track):
            return None
        for column_index, column_track in enumerate(self._tracks):
            if _is_live_object(column_track) and _same_track(column_track, track):
                return column_index
        return None

    def add_rebuild_callback(self, callback: Callable[[], None]) -> None:
        """Run ``callback`` (no arguments) after every change to the Columns."""
        if callback not in self._callbacks:
            self._callbacks.append(callback)

    def remove_rebuild_callback(self, callback: Callable[[], None]) -> None:
        """Stop running a callback added with ``add_rebuild_callback``."""
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def update(self, tracks: Iterable[Any], main_track: Any) -> bool:
        """Recompute the Columns and run the callbacks if anything changed.

        Returns True if the Columns changed. A callback that raises is logged
        (once per distinct message) and the remaining callbacks still run.
        """
        new_tracks = select_column_tracks(tracks, main_track, self._num_track_columns)
        # zip() pairs up old and new entries; all() is True only if every
        # pair is the same track. Both tuples always have the same length.
        unchanged = all(
            _same_track(old, new) for old, new in zip(self._tracks, new_tracks)
        )
        if unchanged:
            return False

        self._tracks = new_tracks
        # Loop over a copy (list(...)) so a callback can add or remove
        # callbacks without disturbing this loop.
        for callback in list(self._callbacks):
            try:
                callback()
            except Exception as exc:
                self._report(f"Columns rebuild callback failed: {exc}")
        return True

    def _report(self, message: str) -> None:
        if self._log is not None:
            self._log(message)
