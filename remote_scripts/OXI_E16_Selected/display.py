"""Pure OLED Label, Title, Value and Hello SysEx controller for OXI_E16_Selected.

Builds the 16 deduplicated Labels and Title on each refresh, sends only what
changed since the last send (or resends everything on script start, Set load
and incoming ``04`` Hello), optionally sends 14-bit ``02`` Value messages when
``SEND_SYSEX_VALUES`` is enabled, supports temporary Title overrides (such as
Hardware Recall prompts and results), and validates every outgoing SysEx frame
with ``sysex.is_valid_frame`` before sending.

This module intentionally imports only the Python standard library and sibling
pure modules (never ``Live`` or ``ableton``) so it can be unit-tested outside
Live.
"""

import math
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from .config import NUM_ENCODERS
from .labels import dedupe_labels, make_label, make_title
from .mapping import MappingPlan, is_valid_obj, read_attr
from .sysex import (
    DEFAULT_MANUFACTURER_ID,
    SYSEX_END,
    SYSEX_START,
    VALUE14_MAX,
    VALUE14_MIN,
    Message,
    decode,
    encode_label,
    encode_title,
    encode_value,
    is_valid_frame,
)


def _is_finite_number(value: Any) -> bool:
    """Return True for a finite int or float (excluding bools, NaN and inf)."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def scale_parameter_value14(parameter: Any) -> int | None:
    """Scale a Live ``DeviceParameter`` position linearly to a 14-bit int (0-16383).

    Returns ``None`` if the parameter is missing, deleted or unreadable. Uses
    half-up rounding (matching ``sysex.encode_value``) so repeated reads of the
    same position produce the exact same integer for diffing.
    """
    if not is_valid_obj(parameter):
        return None

    value = read_attr(parameter, "value")
    param_min = read_attr(parameter, "min")
    param_max = read_attr(parameter, "max")
    if not (
        _is_finite_number(value)
        and _is_finite_number(param_min)
        and _is_finite_number(param_max)
    ):
        return None

    span = param_max - param_min
    if not math.isfinite(span) or span <= 0:
        return VALUE14_MIN

    raw_ratio = (value - param_min) / span
    if not math.isfinite(raw_ratio):
        return None

    # Clamp ratio into 0.0..1.0 in case Live reports a value slightly outside
    # [min, max], then round half up with floor(x + 0.5) (Python's round()
    # rounds .5 to even).
    ratio = max(0.0, min(1.0, raw_ratio))
    return math.floor(ratio * VALUE14_MAX + 0.5)


def build_labels(
    plan: MappingPlan,
    short_names: Mapping[str, str],
) -> dict[int, str]:
    """Build and disambiguate the 16 E16 OLED Labels for ``plan``."""
    raw_labels = {
        encoder_num: make_label(plan.source_names.get(encoder_num, ""), short_names)
        for encoder_num in range(1, NUM_ENCODERS + 1)
    }
    return dedupe_labels(raw_labels)


class E16Display:
    """Tracks sent E16 SysEx state and sends Labels, Title and optional Values."""

    def __init__(
        self,
        *,
        send_midi: Callable[[tuple[int, ...]], Any],
        short_names: Mapping[str, str] | None = None,
        manufacturer_id: int = DEFAULT_MANUFACTURER_ID,
        send_sysex_values: bool = False,
        log: Callable[[str], None] | None = None,
    ) -> None:
        self._send_midi = send_midi
        # Copy into a plain dict (or an empty dict if None was passed).
        self._short_names: dict[str, str] = dict(short_names or ())
        self._manufacturer_id = manufacturer_id
        self._send_sysex_values = bool(send_sysex_values)
        self._log = log

        # Caches of the last successfully sent state so normal refreshes only
        # send messages that actually changed.
        self._last_labels: dict[int, str] = {}
        self._last_title: str | None = None
        self._last_values: dict[int, int] = {}

        # Latest track Title and optional temporary override (for example
        # "RECALL?" or "Recalled 12"). Keeping them separate ensures track
        # changes during a temporary Title restore the *latest* track Title.
        self._normal_title: str | None = None
        self._temporary_title: str | None = None

    def _report(self, message: str) -> None:
        if self._log is not None:
            self._log(message)

    def _send_frame(self, frame: tuple[int, ...]) -> bool:
        """Validate ``frame`` with ``sysex.is_valid_frame`` and send it."""
        if not is_valid_frame(frame):
            # !r formats the frame with repr() so invalid values are clearly visible.
            self._report(f"Refusing to send invalid SysEx frame: {frame!r}")
            return False
        try:
            result = self._send_midi(frame)
        except Exception as exc:  # Never raise into Live.
            self._report(f"Could not send E16 SysEx message: {exc}")
            return False
        # Treat an explicit False from send_midi as failure; None/True means sent.
        return result is not False

    def _send_label(self, encoder_num: int, label: str, *, force: bool = False) -> None:
        if not force and self._last_labels.get(encoder_num) == label:
            return
        try:
            # Protocol uses 0-based encoder indices (0-15); encoder_num is 1-16.
            frame = encode_label(encoder_num - 1, label, self._manufacturer_id)
        except Exception as exc:  # Never raise into Live.
            self._report(f"Could not encode Label for encoder {encoder_num}: {exc}")
            return
        if self._send_frame(frame):
            self._last_labels[encoder_num] = label

    def _send_title(self, title: str, *, force: bool = False) -> None:
        if not force and self._last_title == title:
            return
        try:
            frame = encode_title(title, self._manufacturer_id)
        except Exception as exc:  # Never raise into Live.
            self._report(f"Could not encode Title: {exc}")
            return
        if self._send_frame(frame):
            self._last_title = title

    def _send_value14(
        self, encoder_num: int, value14: int, *, force: bool = False
    ) -> None:
        if not force and self._last_values.get(encoder_num) == value14:
            return
        try:
            # Protocol uses 0-based encoder indices (0-15); encoder_num is 1-16.
            frame = encode_value(encoder_num - 1, value14, self._manufacturer_id)
        except Exception as exc:  # Never raise into Live.
            self._report(f"Could not encode Value for encoder {encoder_num}: {exc}")
            return
        if self._send_frame(frame):
            self._last_values[encoder_num] = value14

    def show_temporary_title(self, title: str) -> None:
        """Temporarily override the OLED Title without losing the normal Title."""
        self._temporary_title = title
        self._send_title(title)

    def clear_temporary_title(self) -> None:
        """End any temporary Title override and restore the latest normal Title."""
        self._temporary_title = None
        if self._normal_title is not None:
            self._send_title(self._normal_title)

    def send_parameter_value(
        self, encoder_num: int, parameter: Any, *, force: bool = False
    ) -> None:
        """Send a ``02`` Value SysEx message for ``parameter`` when enabled."""
        if not self._send_sysex_values:
            return
        value14 = scale_parameter_value14(parameter)
        if value14 is None:
            return
        self._send_value14(encoder_num, value14, force=force)

    def refresh(
        self,
        plan: MappingPlan,
        selected_track: Any,
        *,
        force: bool = False,
    ) -> None:
        """Send changed Labels, Title and (if enabled) Values to the E16.

        When ``force`` is True (script start, Set load or incoming ``04``
        Hello), all 16 Labels, the Title and (if enabled) all 16 Values are
        resent regardless of cached values.
        """
        labels = build_labels(plan, self._short_names)
        for encoder_num in range(1, NUM_ENCODERS + 1):
            self._send_label(encoder_num, labels.get(encoder_num, ""), force=force)

        raw_track_name = (
            read_attr(selected_track, "name", "")
            if is_valid_obj(selected_track)
            else ""
        )
        track_name = raw_track_name if isinstance(raw_track_name, str) else ""
        self._normal_title = make_title(track_name, plan.selected_is_main)
        active_title = (
            self._temporary_title
            if self._temporary_title is not None
            else self._normal_title
        )
        self._send_title(active_title, force=force)

        if not self._send_sysex_values:
            return

        for encoder_num in range(1, NUM_ENCODERS + 1):
            parameter = plan.parameters.get(encoder_num)
            if is_valid_obj(parameter):
                self.send_parameter_value(encoder_num, parameter, force=force)
            else:
                # Clear unmapped encoder rings to 0 in script-encoder mode.
                self._send_value14(encoder_num, VALUE14_MIN, force=force)

    def decode_incoming_sysex(self, payload: Any) -> Message | None:
        """Decode a ``SysexElement`` payload tuple into a :class:`Message`.

        ``ableton.v2.control_surface.elements.SysexElement`` strips the
        matched ``(0xF0, manufacturer_id)`` prefix and trailing ``0xF7`` before
        passing the payload to its ``value`` listener (see docs/adr/0002).
        Rebuilding the full wire frame keeps ``sysex.decode`` operating on
        complete SysEx messages.
        """
        # str and bytes are Sequence types in Python, so reject them explicitly.
        if isinstance(payload, (str, bytes)) or not isinstance(payload, Sequence):
            return None
        # *payload unpacks the payload bytes between the framing/ID bytes.
        full_message = (SYSEX_START, self._manufacturer_id, *payload, SYSEX_END)
        try:
            return decode(full_message, manufacturer_id=self._manufacturer_id)
        except Exception as exc:  # Never raise into Live.
            self._report(f"Could not decode incoming E16 SysEx: {exc}")
            return None
