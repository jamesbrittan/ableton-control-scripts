"""Pure fader and pot controller logic for Faderfox_MX12_Mixer.

Manages the 12 faders (Columns 1-11 volume + Column 12 Main Track volume),
11 top pots (Columns 1-11 Send A) and 11 bottom pots (Columns 1-11 Send B).

Per docs/adr/0001-mx12-hardware-is-truth.md, this module never uses Live's
native parameter mapping and never sends MIDI back to faders or pots. Each
control owns a ``PickupControl`` that tracks its Hardware Position and guards
writes to Live's ``DeviceParameter.value`` with a re-entrancy flag so our own
writes are not mistaken for external changes.

This module imports only the Python standard library and sibling pure modules
(never ``Live`` or ``ableton``) so it can be unit-tested outside Live.
"""

from collections.abc import Callable
from typing import Any

from .columns import Columns
from .config import MixerConfig
from .pickup import MODE_PICKUP, VALID_MODES, PickupControl

# Named target kinds so callers never pass bare strings (Primitive Obsession).
TARGET_VOLUME = "volume"
TARGET_SEND_A = "send_a"
TARGET_SEND_B = "send_b"

_SEND_INDEX_BY_KIND = {
    TARGET_SEND_A: 0,
    TARGET_SEND_B: 1,
}

_MIDI_MAX = 127


def _is_live_object(obj: Any) -> bool:
    """Return True if ``obj`` is a Live (or stub) object that still exists.

    Mirrors ``ableton.v2.base.liveobj_valid`` (``obj != None``). A deleted
    Live object is still a Python object, but Live's ``!=`` operator reports it
    as equal to ``None``.
    """
    try:
        return obj != None  # noqa: E711 (deliberate: see docstring)
    except Exception:
        return False


def _same_object(left: Any, right: Any) -> bool:
    """Compare two Live (or stub) objects the way ``liveobj_changed`` does."""
    try:
        return left == right and type(left) is type(right)
    except Exception:
        return False


def midi_to_param_value(midi_value: int, param_min: float, param_max: float) -> float:
    """Scale a 7-bit MIDI value (0-127) linearly into ``[param_min, param_max]``."""
    # Clamp incoming MIDI to 0-127 in case a caller passes an out-of-range int.
    clamped = max(0, min(_MIDI_MAX, int(midi_value)))
    return param_min + (clamped / _MIDI_MAX) * (param_max - param_min)


def param_to_midi_value(value: float, param_min: float, param_max: float) -> int:
    """Convert Live's float parameter value to a 7-bit MIDI value (0-127)."""
    span = param_max - param_min
    if span <= 0:
        return 0
    # round() converts the scaled float to the nearest integer MIDI step;
    # max(0, min(127, ...)) keeps the result inside 0-127.
    scaled = round((value - param_min) / span * _MIDI_MAX)
    return max(0, min(_MIDI_MAX, scaled))


def resolve_target_parameter(track: Any, target_kind: str) -> Any:
    """Look up the target ``DeviceParameter`` on ``track``, or ``None`` if absent.

    A missing track, missing ``mixer_device``, or missing send (for example a
    Set with fewer return tracks than pots) is a normal state and returns
    ``None`` without raising.
    """
    if not _is_live_object(track):
        return None
    try:
        mixer_device = track.mixer_device
    except Exception:
        return None
    if not _is_live_object(mixer_device):
        return None

    if target_kind == TARGET_VOLUME:
        try:
            volume = mixer_device.volume
        except Exception:
            return None
        return volume if _is_live_object(volume) else None

    send_index = _SEND_INDEX_BY_KIND.get(target_kind)
    if send_index is None:
        return None

    try:
        sends = mixer_device.sends
        if send_index >= len(sends):
            return None
        send_param = sends[send_index]
    except Exception:
        return None
    return send_param if _is_live_object(send_param) else None


class MixerControl:
    """State and Live-parameter binding for one MX12 fader or pot."""

    def __init__(
        self,
        *,
        name: str,
        cc: int,
        column_index: int,
        target_kind: str,
        pickup: PickupControl,
        log: Callable[[str], None] | None = None,
    ) -> None:
        self.name = name
        self.cc = cc
        self.column_index = column_index
        self.target_kind = target_kind
        self.pickup = pickup
        self.target: Any = None
        self._log = log
        # Re-entrancy flag: True while write_to_live() is mutating target.value
        # so Live's synchronous value listener doesn't treat our own write as an
        # external change.
        self._writing_to_live = False

    def set_target(self, new_target: Any, *, disengage: bool) -> bool:
        """Bind a new target parameter; return True if the target changed.

        When ``disengage`` is True (after a Columns rebuild) or when the target
        parameter itself changed, Pick-up is disengaged while keeping the
        control's known Hardware Position because the physical control did not
        move.
        """
        valid_target = new_target if _is_live_object(new_target) else None
        changed = not _same_object(self.target, valid_target)
        self.target = valid_target
        if disengage or changed:
            self.pickup.on_live_changed_externally()
        return changed

    def on_hardware_value(self, midi_value: int) -> bool:
        """Handle a raw 0-127 CC value sent by this physical MX12 control.

        Always records the Hardware Position. When a target parameter exists
        and Pick-up allows it, writes the scaled value to Live and returns True.
        """
        clamped = max(0, min(_MIDI_MAX, int(midi_value)))

        if not _is_live_object(self.target):
            # Still record the physical Hardware Position so it is known if a
            # track or return track is added later, without engaging.
            self.pickup.hardware_position = clamped
            self.pickup.engaged = False
            return False

        try:
            live_7bit = param_to_midi_value(
                self.target.value, self.target.min, self.target.max
            )
        except Exception as exc:
            self._report(f"Could not read parameter for {self.name}: {exc}")
            self.pickup.hardware_position = clamped
            self.pickup.engaged = False
            return False

        if not self.pickup.on_hardware_value(clamped, live_7bit):
            return False

        if not self.write_to_live(clamped):
            # Live did not accept the value, so disengage Pick-up rather than
            # leaving it engaged out of sync with Live.
            self.pickup.on_live_changed_externally()
            return False
        return True

    def write_to_live(self, midi_value: int) -> bool:
        """Write ``midi_value`` (0-127) to ``self.target`` under the re-entrancy guard."""
        if not _is_live_object(self.target):
            return False

        # try/finally guarantees _writing_to_live resets to False even if Live
        # raises while setting target.value (for example a disabled parameter).
        self._writing_to_live = True
        try:
            self.target.value = midi_to_param_value(
                midi_value, self.target.min, self.target.max
            )
            return True
        except Exception as exc:
            self._report(f"Could not write parameter for {self.name}: {exc}")
            return False
        finally:
            self._writing_to_live = False

    def on_live_value_changed(self) -> None:
        """Handle a Live ``DeviceParameter.value`` notification for ``self.target``."""
        if self._writing_to_live:
            return
        self.pickup.on_live_changed_externally()

    def _report(self, message: str) -> None:
        if self._log is not None:
            self._log(message)


class MixerControls:
    """All MX12 faders and pots, kept aligned with ``Columns``."""

    def __init__(
        self,
        columns: Columns,
        config: MixerConfig,
        log: Callable[[str], None] | None = None,
    ) -> None:
        self._columns = columns
        self._log = log

        # Validate PICKUP_MODE before creating any PickupControl so a raw or
        # misconfigured mode can never raise ValueError into Live.
        mode = config.pickup_mode
        if not (isinstance(mode, str) and mode in VALID_MODES):
            # !r shows the raw value with quotes/type so bad config is obvious.
            if self._log is not None:
                self._log(
                    f"PICKUP_MODE must be one of {sorted(VALID_MODES)} "
                    f"(got {mode!r}); using default {MODE_PICKUP!r}"
                )
            mode = MODE_PICKUP

        control_groups = (
            ("MX12_Fader", config.fader_ccs, TARGET_VOLUME),
            ("MX12_SendA", config.send_a_ccs, TARGET_SEND_A),
            ("MX12_SendB", config.send_b_ccs, TARGET_SEND_B),
        )
        controls: list[MixerControl] = []
        for name_prefix, ccs, target_kind in control_groups:
            for col_idx, cc in enumerate(ccs):
                controls.append(
                    MixerControl(
                        name=f"{name_prefix}_{col_idx + 1}",
                        cc=cc,
                        column_index=col_idx,
                        target_kind=target_kind,
                        pickup=PickupControl(mode=mode),
                        log=log,
                    )
                )
        self._controls: tuple[MixerControl, ...] = tuple(controls)

    @property
    def controls(self) -> tuple[MixerControl, ...]:
        """All fader and pot controls in deterministic order."""
        return self._controls

    def refresh_targets(self, *, columns_rebuilt: bool = False) -> None:
        """Re-resolve every control's target parameter from ``Columns``.

        When ``columns_rebuilt`` is True, every control disengages Pick-up
        while keeping its known Hardware Position.
        """
        for control in self._controls:
            track = self._columns.track_for_column(control.column_index)
            target = resolve_target_parameter(track, control.target_kind)
            control.set_target(target, disengage=columns_rebuilt)
