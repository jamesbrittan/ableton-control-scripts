"""Pure in-process E16 pin coordination between MX12 and E16 scripts.

Both Remote Scripts run inside Ableton Live's single embedded Python 3.11
interpreter, sharing ``sys.modules``. Rather than importing one script from
the other or calling methods across Control Surfaces (which Live 12 silently
ignores for parameter writes inside another surface's MIDI callback), each
script keeps an identical copy of this pure module and exchanges a tiny
in-process state dict under a private ``sys.modules`` entry:

- ``Faderfox_MX12_Mixer`` writes a ``"pin"`` request on ``Grey 12 + Green``
  (before changing ``song.view.selected_track``) and a ``"follow"`` request on
  an unshifted ``Green`` press.
- ``OXI_E16_Selected`` reads that state on its own tick via
  :class:`PinController`, keeps its pinned track mapped until unpinned, and
  publishes ``pinned`` back so MX12 can light Grey 12's LED while the E16 is
  decoupled.

If only one of the two scripts is loaded, both work independently without error.
This module imports only the Python standard library so it can be unit-tested
outside Live.
"""

import sys
import types
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

# Private sys.modules key holding the shared ModuleType container.
_BRIDGE_KEY = "_ableton_control_scripts_e16_pin"

ACTION_NONE = "none"
ACTION_PIN = "pin"
ACTION_FOLLOW = "follow"


@dataclass(frozen=True)
class HandoffRequest:
    """Snapshot of the latest MX12-to-E16 pin/follow request."""

    generation: int = 0
    action: str = ACTION_NONE
    target_track: Any = None


def _default_state() -> dict[str, Any]:
    return {
        "generation": 0,
        "action": ACTION_NONE,
        "target_track": None,
        "pinned": False,
        "e16_active": False,
    }


def _get_state() -> dict[str, Any]:
    """Return the process-wide state dict, creating it on first access."""
    module = sys.modules.get(_BRIDGE_KEY)
    if module is None or not isinstance(getattr(module, "state", None), dict):
        module = types.ModuleType(_BRIDGE_KEY)
        module.state = _default_state()
        sys.modules[_BRIDGE_KEY] = module
    return module.state


def reset_bridge() -> None:
    """Reset the process-wide bridge state (for unit tests and clean teardown)."""
    state = _get_state()
    state.clear()
    state.update(_default_state())


def set_e16_active(active: bool) -> None:
    """Mark whether ``OXI_E16_Selected`` is currently running in Live."""
    state = _get_state()
    state["e16_active"] = bool(active)
    if not active:
        state["pinned"] = False
        state["action"] = ACTION_NONE
        state["target_track"] = None


def is_e16_active() -> bool:
    """Return True when ``OXI_E16_Selected`` is running."""
    return bool(_get_state()["e16_active"])


def is_e16_pinned() -> bool:
    """Return True when the E16 is pinned (or about to pin) to another track."""
    state = _get_state()
    return bool(state["e16_active"] and state["pinned"])


def set_e16_pinned(pinned: bool) -> None:
    """Publish the E16's confirmed pin state for MX12 LED feedback."""
    state = _get_state()
    state["pinned"] = bool(pinned) if state["e16_active"] else False


def current_generation() -> int:
    """Return the monotonically increasing handoff counter."""
    return int(_get_state()["generation"])


def read_handoff() -> HandoffRequest:
    """Return an immutable snapshot of the current MX12 handoff request."""
    state = _get_state()
    return HandoffRequest(
        generation=int(state["generation"]),
        action=str(state["action"]),
        target_track=state["target_track"],
    )


def request_pin(target_track: Any) -> bool:
    """Ask the E16 to stay pinned when Live selects ``target_track``.

    Returns True when the E16 script is active and accepted the request, or
    False when ``OXI_E16_Selected`` is not loaded (so MX12 does not light a
    stuck pin LED).
    """
    state = _get_state()
    if not state["e16_active"]:
        return False
    state["generation"] = int(state["generation"]) + 1
    state["action"] = ACTION_PIN
    state["target_track"] = target_track
    # Optimistically mark pinned so releasing Grey 12 before E16's ~0.1 s tick
    # keeps the LED lit; E16 confirms or clears this in refresh().
    state["pinned"] = True
    return True


def request_follow() -> None:
    """Ask the E16 to unpin and follow ``song.view.selected_track``.

    Only bumps ``generation`` when a pin is active or pending, so normal
    repeated presses on an already-selected track do not trigger extra E16
    refreshes.
    """
    state = _get_state()
    was_pinned = bool(state["pinned"] or state["action"] == ACTION_PIN)
    state["pinned"] = False
    state["target_track"] = None
    if was_pinned:
        state["generation"] = int(state["generation"]) + 1
        state["action"] = ACTION_FOLLOW
    else:
        state["action"] = ACTION_NONE


def _is_valid_obj(obj: Any) -> bool:
    """Return True when ``obj`` is not None and not a deleted Live object.

    Mirrors ``ableton.v2.base.liveobj_valid`` (``obj != None``).
    """
    try:
        return obj != None  # noqa: E711 (deliberate: deleted Live objects == None)
    except Exception:
        return False


def _tracks_equal(first: Any, second: Any) -> bool:
    """Compare two Live (or stub) tracks safely using ``==`` (never ``is``)."""
    if not _is_valid_obj(first) or not _is_valid_obj(second):
        return False
    try:
        return bool(first == second)
    except Exception:
        return False


def _track_exists_in_song(
    track: Any,
    tracks: Sequence[Any],
    return_tracks: Sequence[Any],
    main_track: Any,
) -> bool:
    """Return True when ``track`` is still alive and part of the current Song."""
    if not _is_valid_obj(track):
        return False
    if _tracks_equal(track, main_track):
        return True
    if any(_tracks_equal(track, candidate) for candidate in tracks):
        return True
    return any(_tracks_equal(track, candidate) for candidate in return_tracks)


class PinController:
    """Pure E16-side state machine deciding whether to stay pinned or follow."""

    def __init__(self) -> None:
        self._pinned_track: Any = None
        self._last_effective_track: Any = None
        self._last_selected_track: Any = None
        self._last_generation: int = 0

    @property
    def is_pinned(self) -> bool:
        return self._pinned_track is not None

    def needs_sync(self, generation: int) -> bool:
        """Return True when a newer handoff arrived since the last refresh."""
        return generation != self._last_generation

    def reset(self, generation: int = 0) -> None:
        """Clear any pinned track (for example on Set load)."""
        self._pinned_track = None
        self._last_effective_track = None
        self._last_selected_track = None
        self._last_generation = generation

    def resolve(
        self,
        selected_track: Any,
        *,
        tracks: Sequence[Any],
        return_tracks: Sequence[Any],
        main_track: Any,
        handoff: HandoffRequest,
    ) -> tuple[Any, bool]:
        """Return ``(effective_track, is_pinned)`` for this E16 refresh.

        - On a new ``ACTION_PIN`` matching ``selected_track``, keeps E16 on its
          previously shown track (unless Live just moved back onto that track).
        - On a new ``ACTION_FOLLOW``, clears any pin and follows ``selected_track``.
        - On any external ``selected_track`` change (Push, Live UI), clears the
          pin and follows ``selected_track``.
        - On non-selection refreshes (macro rename, device add, ``04`` Hello)
          where ``selected_track`` did not change, keeps an existing valid pin.
        - If the pinned track was deleted or left the Song, unpins cleanly.
        """
        has_new_handoff = handoff.generation != self._last_generation
        self._last_generation = handoff.generation

        if self._pinned_track is not None and not _track_exists_in_song(
            self._pinned_track, tracks, return_tracks, main_track
        ):
            self._pinned_track = None

        if has_new_handoff and handoff.action == ACTION_FOLLOW:
            self._pinned_track = None
        elif (
            has_new_handoff
            and handoff.action == ACTION_PIN
            and _tracks_equal(selected_track, handoff.target_track)
        ):
            if self._pinned_track is None:
                candidate = self._last_effective_track
                if (
                    candidate is not None
                    and _track_exists_in_song(
                        candidate, tracks, return_tracks, main_track
                    )
                    and not _tracks_equal(candidate, selected_track)
                ):
                    self._pinned_track = candidate
            elif _tracks_equal(self._pinned_track, selected_track):
                # Live moved back onto the pinned track: they are aligned again.
                self._pinned_track = None
        elif self._pinned_track is not None:
            if not _tracks_equal(selected_track, self._last_selected_track):
                # Track selection changed outside a shifted MX12 press (e.g.
                # Push 3 or Live UI) -> unpin and follow the new selection.
                self._pinned_track = None
            elif _tracks_equal(self._pinned_track, selected_track):
                self._pinned_track = None

        effective_track = (
            self._pinned_track if self._pinned_track is not None else selected_track
        )
        is_pinned = self._pinned_track is not None
        self._last_selected_track = selected_track
        self._last_effective_track = effective_track
        return effective_track, is_pinned
