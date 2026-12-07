"""Pure Pick-up state machine for one Faderfox MX12 fader or pot.

This module intentionally imports only the Python standard library (never
``Live`` or ``ableton``) so it can be unit-tested outside Live.
"""

MODE_PICKUP = "pickup"
MODE_JUMP = "jump"
# Immutable set of valid modes so membership checks are fast and cannot be mutated.
VALID_MODES = frozenset((MODE_PICKUP, MODE_JUMP))

# A control within +/- 1 MIDI step of Live's 7-bit value engages straight away,
# avoiding missed Pick-up when rounding between Live's float range and 0-127.
PICKUP_TOLERANCE = 1


def _crosses_or_touches(previous: int, current: int, target: int) -> bool:
    """Return True if moving from ``previous`` to ``current`` crosses or touches ``target``."""
    return min(previous, current) <= target <= max(previous, current)


class PickupControl:
    """Tracks Hardware Position and Pick-up engagement for one MX12 control.

    Attributes:
        hardware_position: Last 7-bit MIDI value (0-127) physically sent by
            the control, or ``None`` until it has moved or been reported by an
            MX12 snapshot since Live started.
        engaged: True when physical movements are currently applied to Live.
        mode: Either ``MODE_PICKUP`` (``"pickup"``) or ``MODE_JUMP`` (``"jump"``).
    """

    def __init__(self, mode: str = MODE_PICKUP) -> None:
        if mode not in VALID_MODES:
            # !r formats mode with repr() so quotes and non-string values are clear.
            raise ValueError(
                f"Unknown Pick-up mode {mode!r}; expected one of {sorted(VALID_MODES)}"
            )
        self.hardware_position: int | None = None
        self.engaged: bool = False
        self.mode: str = mode

    def on_hardware_value(self, value: int, live_value_7bit: int) -> bool:
        """Record a new Hardware Position and report whether to apply it to Live.

        Args:
            value: Incoming 7-bit MIDI value (0-127) from the physical control.
            live_value_7bit: Live's current parameter value converted to 0-127.

        Returns:
            True if the script should write ``value`` to Live, False if the
            control is still waiting to pick up Live's value.
        """
        previous_position = self.hardware_position
        self.hardware_position = value

        if self.mode == MODE_JUMP:
            self.engaged = True
            return True

        if self.engaged:
            return True

        within_tolerance = abs(value - live_value_7bit) <= PICKUP_TOLERANCE
        crossed_target = previous_position is not None and _crosses_or_touches(
            previous_position, value, live_value_7bit
        )
        if within_tolerance or crossed_target:
            self.engaged = True
            return True

        return False

    def on_live_changed_externally(self) -> None:
        """Disengage Pick-up after Live's parameter changed from elsewhere.

        The recorded ``hardware_position`` is kept because the physical fader
        or pot has not moved.
        """
        self.engaged = False

    def on_recalled(self) -> None:
        """Mark the control engaged after Hardware Recall applies its position."""
        self.engaged = True
