"""Pure collection of Live listener targets for OXI_E16_Selected.

Walks the Selected Track, optional mirrored Return Track target (e.g. ``FX Bus``),
and Main Track (reusing ``mapping.py``'s Rack walk) to decide which Live objects
and properties need listeners on each rebuild:

- Selected Track: ``name`` (for the Title) and ``devices``;
- Mirrored track (when a Return Track mirrors another track): ``name`` and
  ``devices`` (plus its Racks/chains/macros);
- Main Track: ``devices`` (deduplicated when the Main Track is also selected);
- every Rack on those tracks (including nested Racks): ``chains``,
  ``visible_macro_count``, and ``name`` on each visible macro;
- every chain inside those Racks: ``devices``.

This module imports only the Python standard library and ``mapping.py`` (never
``Live`` or ``ableton``), so it can be unit-tested outside Live.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from .mapping import is_valid_obj, iter_racks, read_items, visible_rack_macros

# Live Object Model event names watched by ``watch.py``.
EVENT_SELECTED_TRACK = "selected_track"
EVENT_RETURN_TRACKS = "return_tracks"
EVENT_TRACKS = "tracks"
EVENT_DEVICES = "devices"
EVENT_CHAINS = "chains"
EVENT_VISIBLE_MACRO_COUNT = "visible_macro_count"
EVENT_NAME = "name"
EVENT_VALUE = "value"


@dataclass(frozen=True)
class WatchSubscription:
    """One ``(subject, event_name)`` listener pair to attach inside Live."""

    subject: Any
    event_name: str


def _watched_tracks(
    selected_track: Any, main_track: Any, mirror_track: Any = None
) -> tuple[Any, ...]:
    """Return the unique valid tracks to watch (Selected, mirrored, and Main)."""
    tracks: list[Any] = []
    # Use ``==`` rather than ``is`` because Live's Boost.Python API can return
    # distinct Python wrapper objects referring to the same underlying Track.
    for candidate in (selected_track, mirror_track, main_track):
        if is_valid_obj(candidate) and not any(candidate == seen for seen in tracks):
            tracks.append(candidate)
    return tuple(tracks)


def collect_watch_subscriptions(
    selected_track: Any,
    main_track: Any,
    host_track: Any = None,
    mode_parameters: Sequence[Any] = (),
    mirror_track: Any = None,
) -> tuple[WatchSubscription, ...]:
    """Collect every dynamic listener needed for the current Selected and Main Tracks.

    Walks those tracks using the same Rack-traversal rules as ``mapping.py``, so
    the watched tree always matches the devices and visible macros that can
    produce Tagged Parameters. Both tagged and untagged visible macros are
    watched so renaming any macro to add or remove the tag prefix triggers a
    refresh.

    Args:
        selected_track: Live's current ``song.view.selected_track`` (or None).
        main_track: Live's ``song.master_track`` (or None).
        host_track: the Overbridge Host Track (or None). Its ``name`` and
            ``devices`` are watched so the E16 notices the plug-in being
            added, removed or the track renamed.
        mode_parameters: the Voice Track's Overbridge mode parameters. Their
            ``value`` is watched so changing a mode re-maps the encoders.
        mirror_track: optional track mirrored while a Return Track is selected
            (for example ``FX Bus``). Its ``name``, ``devices`` and Racks are
            watched so macro edits on it update the E16 live.

    Returns:
        An ordered tuple of :class:`WatchSubscription` entries. Missing or
        deleted objects are skipped silently.
    """
    subscriptions: list[WatchSubscription] = []

    if is_valid_obj(selected_track):
        # Track rename updates the E16 Title (T12).
        subscriptions.append(WatchSubscription(selected_track, EVENT_NAME))

    if is_valid_obj(mirror_track) and not (
        is_valid_obj(selected_track) and mirror_track == selected_track
    ):
        subscriptions.append(WatchSubscription(mirror_track, EVENT_NAME))

    watched = _watched_tracks(selected_track, main_track, mirror_track)
    for track in watched:
        subscriptions.append(WatchSubscription(track, EVENT_DEVICES))
        for rack in iter_racks(read_items(track, "devices")):
            subscriptions.append(WatchSubscription(rack, EVENT_CHAINS))
            subscriptions.append(WatchSubscription(rack, EVENT_VISIBLE_MACRO_COUNT))

            for chain in read_items(rack, "chains"):
                if is_valid_obj(chain):
                    subscriptions.append(WatchSubscription(chain, EVENT_DEVICES))

            for macro in visible_rack_macros(rack):
                if is_valid_obj(macro):
                    subscriptions.append(WatchSubscription(macro, EVENT_NAME))

    # ``==`` again, not ``in`` with ``is``: see _watched_tracks.
    if is_valid_obj(host_track) and not any(host_track == track for track in watched):
        subscriptions.append(WatchSubscription(host_track, EVENT_NAME))
        subscriptions.append(WatchSubscription(host_track, EVENT_DEVICES))

    for parameter in mode_parameters:
        if is_valid_obj(parameter):
            subscriptions.append(WatchSubscription(parameter, EVENT_VALUE))

    return tuple(subscriptions)
