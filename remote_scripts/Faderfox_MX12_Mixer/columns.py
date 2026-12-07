"""MX12 12-Column track mapping and Live track-list tracking.

Columns 1-11 map to the first 11 Top-level Tracks in order (tracks where
``track.is_grouped`` is false). Column 12 is always the Main Track
(``song.master_track``). Folding or unfolding a Group Track never changes
the Column mapping.

This module uses duck-typed Live ``Song`` and ``Track`` objects and imports
only the Python standard library so it can be unit-tested outside Live.
"""

from collections.abc import Callable, Sequence
from typing import Any

from .config import NUM_TRACK_COLUMNS


def _is_valid_track(track: Any) -> bool:
    """Return True when a Live Track object is present and still alive.

    In Live's Python API, a deleted Track proxy still exists as a Python object
    (so ``track is not None`` is True), but comparing ``track != None`` invokes
    Live's C++ equality check and returns False once the track is deleted.
    """
    return track != None  # noqa: E711


def _same_track(left: Any, right: Any) -> bool:
    """Compare two Column entries safely (matching ``ableton.v2.base.liveobj_changed``)."""
    return left == right and type(left) is type(right)


def _column_tuples_equal(left: tuple[Any, ...], right: tuple[Any, ...]) -> bool:
    """Return True when two Column track tuples hold the exact same tracks."""
    if len(left) != len(right):
        return False
    return all(_same_track(a, b) for a, b in zip(left, right))


def select_column_tracks(
    tracks: Sequence[Any],
    master_track: Any,
    num_track_columns: int = NUM_TRACK_COLUMNS,
) -> tuple[Any, ...]:
    """Build the fixed Column tuple from Live's track list and Main Track.

    Returns a tuple of length ``num_track_columns + 1``:
    - indices ``0 .. num_track_columns - 1``: the first ``num_track_columns``
      Top-level Tracks (``not track.is_grouped``), padded with ``None`` when
      the Live Set has fewer Top-level Tracks;
    - index ``num_track_columns`` (Column 12 by default): the Main Track
      (``master_track``), or ``None`` if unavailable.
    """
    top_level: list[Any] = [
        track for track in tracks if _is_valid_track(track) and not track.is_grouped
    ][:num_track_columns]

    missing_count = num_track_columns - len(top_level)
    if missing_count > 0:
        top_level.extend([None] * missing_count)

    main_track = master_track if _is_valid_track(master_track) else None
    top_level.append(main_track)
    return tuple(top_level)


class Columns:
    """Maintains the 12 MX12 Columns and notifies dependents when they change."""

    def __init__(
        self,
        song: Any,
        num_track_columns: int = NUM_TRACK_COLUMNS,
        on_rebuild: Callable[[], None] | None = None,
        log_error: Callable[[str], None] | None = None,
    ) -> None:
        self._song = song
        self._num_track_columns = num_track_columns
        self._log_error = log_error
        self._callbacks: list[Callable[[], None]] = []
        if on_rebuild is not None:
            self._callbacks.append(on_rebuild)

        self._tracks: tuple[Any, ...] = self._compute_tracks()
        self._attach_listeners()

    @property
    def tracks(self) -> tuple[Any, ...]:
        """All Columns (Columns 1-11 followed by the Main Track in Column 12)."""
        return self._tracks

    @property
    def track_columns(self) -> tuple[Any, ...]:
        """Top-level Track Columns only (Columns 1-11; missing slots are ``None``)."""
        return self._tracks[: self._num_track_columns]

    @property
    def main_track(self) -> Any:
        """The Main Track in the final Column (Column 12)."""
        return self._tracks[self._num_track_columns]

    def column_for_index(self, column_index: int) -> Any:
        """Return the Track for a 0-based Column index, or ``None`` if empty."""
        if 0 <= column_index < len(self._tracks):
            return self._tracks[column_index]
        return None

    def index_for_track(self, track: Any) -> int | None:
        """Return the 0-based Column index holding ``track``, or ``None``."""
        if not _is_valid_track(track):
            return None
        for idx, column_track in enumerate(self._tracks):
            if _is_valid_track(column_track) and _same_track(column_track, track):
                return idx
        return None

    def add_rebuild_callback(self, callback: Callable[[], None]) -> None:
        """Register a callback to run after the Column mapping changes."""
        if callback not in self._callbacks:
            self._callbacks.append(callback)

    def remove_rebuild_callback(self, callback: Callable[[], None]) -> None:
        """Unregister a previously registered rebuild callback."""
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def rebuild(self, force: bool = False) -> bool:
        """Recompute Columns from ``song`` and notify callbacks if changed.

        Args:
            force: When True, notify callbacks even if the Column tracks did
                not change (useful after a Set load or explicit refresh).

        Returns:
            True if callbacks were notified, False if the mapping was unchanged.
        """
        new_tracks = self._compute_tracks()
        if not force and _column_tuples_equal(self._tracks, new_tracks):
            return False

        self._tracks = new_tracks
        for callback in list(self._callbacks):
            try:
                callback()
            except Exception as exc:
                self._report_error(f"Columns rebuild callback failed: {exc}")
        return True

    def disconnect(self) -> None:
        """Remove Live listeners and drop registered callbacks."""
        self._detach_listeners()
        self._callbacks.clear()

    def _compute_tracks(self) -> tuple[Any, ...]:
        """Read ``song.tracks`` and ``song.master_track`` without raising."""
        try:
            song_tracks = self._song.tracks
            master_track = self._song.master_track
        except Exception as exc:
            self._report_error(f"Could not read song tracks: {exc}")
            return (None,) * (self._num_track_columns + 1)
        return select_column_tracks(song_tracks, master_track, self._num_track_columns)

    def _attach_listeners(self) -> None:
        """Listen to ``song.tracks`` (and ``song.visible_tracks`` as a fallback).

        In Live's LOM, ``Track.is_grouped`` is not observable. *verify*:
        regrouping a track is expected to fire ``song.tracks``; we also listen
        to ``song.visible_tracks`` as a safety net in case dragging a track
        into or out of an existing group only notifies ``visible_tracks``.
        Because ``rebuild()`` always reads ``song.tracks`` and ignores no-op
        rebuilds, folding or unfolding a group produces no callbacks.
        """
        self._safe_add_listener("tracks", self._on_tracks_changed)
        self._safe_add_listener("visible_tracks", self._on_tracks_changed)

    def _detach_listeners(self) -> None:
        """Safely remove song listeners during shutdown."""
        self._safe_remove_listener("tracks", self._on_tracks_changed)
        self._safe_remove_listener("visible_tracks", self._on_tracks_changed)

    def _safe_add_listener(
        self, property_name: str, callback: Callable[[], None]
    ) -> None:
        add_fn = getattr(self._song, f"add_{property_name}_listener", None)
        has_fn = getattr(self._song, f"{property_name}_has_listener", None)
        if add_fn is None:
            return
        try:
            if has_fn is None or not has_fn(callback):
                add_fn(callback)
        except RuntimeError as exc:
            self._report_error(f"Could not add song.{property_name} listener: {exc}")

    def _safe_remove_listener(
        self, property_name: str, callback: Callable[[], None]
    ) -> None:
        remove_fn = getattr(self._song, f"remove_{property_name}_listener", None)
        has_fn = getattr(self._song, f"{property_name}_has_listener", None)
        if remove_fn is None:
            return
        try:
            if has_fn is None or has_fn(callback):
                remove_fn(callback)
        except RuntimeError:
            # Live can invalidate the song object while closing a Set; ignore.
            pass

    def _on_tracks_changed(self) -> None:
        """Handle Live's ``song.tracks`` / ``song.visible_tracks`` notifications."""
        self.rebuild(force=False)

    def _report_error(self, message: str) -> None:
        if self._log_error is not None:
            self._log_error(message)
