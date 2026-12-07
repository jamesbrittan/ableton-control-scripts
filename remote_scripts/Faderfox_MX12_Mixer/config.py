"""User-editable configuration and validation for Faderfox_MX12_Mixer.

Edit the constants below to match your MX12 setup. When Live loads the script,
``load_config()`` checks every value and falls back to the factory defaults
if anything is invalid, logging a clear explanation to ``Log.txt``.

CC 12, 24, 48 and 61 are deliberately unclaimed so they stay available for
Live's own MIDI Map mode.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

# MIDI channel shown on the MX12 (1-16). Converted to 0-15 in code.
MIDI_CHANNEL = 2

# Number of Top-level Track Columns (Columns 1-11). Column 12 is always the
# Main Track.
NUM_TRACK_COLUMNS = 11

# Fader CCs for Columns 1-12 (Columns 1-11 volume, Column 12 Main Track volume).
# Python's range(25, 37) stops before 37, giving CCs 25 through 36 inclusive.
FADER_CCS = tuple(range(25, 37))

# Top pot CCs for Columns 1-11 (Send A). CC 12 is deliberately unclaimed.
SEND_A_CCS = tuple(range(1, 12))

# Bottom pot CCs for Columns 1-11 (Send B). CC 24 is deliberately unclaimed.
SEND_B_CCS = tuple(range(13, 24))

# Grey button CCs for Columns 1-11 (Mute Row). CC 48 is deliberately unclaimed.
MUTE_BUTTON_CCS = tuple(range(37, 48))

# Green button CCs for Columns 1-12 (Select Row; Column 12 selects Main Track).
SELECT_BUTTON_CCS = tuple(range(49, 61))

# Encoder push CC used for double-press Hardware Recall.
# Encoder turn (CC 61) is deliberately unclaimed for Live's MIDI Map mode.
RECALL_PUSH_CC = 62

# Pick-up behaviour for faders and pots: "pickup" (wait to cross Live's value)
# or "jump" (apply straight away). See docs/adr/0001-mx12-hardware-is-truth.md.
PICKUP_MODE_PICKUP = "pickup"
PICKUP_MODE_JUMP = "jump"
PICKUP_MODE = PICKUP_MODE_PICKUP

# MIDI values sent back to button LEDs (MX12 buttons must be in LED mode EHt).
LED_ON = 127
LED_OFF = 0

# Maximum gap in seconds between two presses of the recall encoder push to
# count as a double press.
DOUBLE_PRESS_SECONDS = 0.4

_VALID_PICKUP_MODES = frozenset((PICKUP_MODE_PICKUP, PICKUP_MODE_JUMP))


@dataclass(frozen=True)
class MixerConfig:
    """Validated runtime settings for Faderfox_MX12_Mixer."""

    midi_channel: int = MIDI_CHANNEL
    num_track_columns: int = NUM_TRACK_COLUMNS
    fader_ccs: tuple[int, ...] = FADER_CCS
    send_a_ccs: tuple[int, ...] = SEND_A_CCS
    send_b_ccs: tuple[int, ...] = SEND_B_CCS
    mute_button_ccs: tuple[int, ...] = MUTE_BUTTON_CCS
    select_button_ccs: tuple[int, ...] = SELECT_BUTTON_CCS
    recall_push_cc: int = RECALL_PUSH_CC
    pickup_mode: str = PICKUP_MODE
    led_on: int = LED_ON
    led_off: int = LED_OFF
    double_press_seconds: float = DOUBLE_PRESS_SECONDS

    @property
    def midi_channel_index(self) -> int:
        """Return the 0-based MIDI channel (0-15) expected by Live's API."""
        return self.midi_channel - 1


DEFAULT_CONFIG = MixerConfig()


def _is_plain_int(value: Any) -> bool:
    """Return True for an int that is not a bool (bool subclasses int in Python)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _is_midi_value(value: Any) -> bool:
    """Return True for a valid 7-bit MIDI data value (0-127)."""
    return _is_plain_int(value) and 0 <= value <= 127


def _validate_cc_group(
    name: str, values: Any, expected_len: int
) -> tuple[tuple[int, ...], str | None]:
    """Validate one sequence of CC numbers and return ``(ccs, error_message)``."""
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        return (), f"{name} must be a sequence of {expected_len} CC numbers"

    if len(values) != expected_len:
        return (
            (),
            f"{name} must contain {expected_len} CC numbers (got {len(values)})",
        )

    ccs: list[int] = []
    for item in values:
        if not _is_midi_value(item):
            return (
                (),
                f"{name} contains invalid CC value {item!r} (must be 0-127)",
            )
        ccs.append(item)

    return tuple(ccs), None


def validate_config(
    raw: Mapping[str, Any],
) -> tuple[MixerConfig, list[str]]:
    """Validate raw config values, falling back to ``DEFAULT_CONFIG`` on error.

    Args:
        raw: Mapping of config constant names (such as ``"MIDI_CHANNEL"``) to
            user-supplied values.

    Returns:
        A ``(config, errors)`` tuple. When ``errors`` is non-empty, ``config``
        is ``DEFAULT_CONFIG`` so the script still starts safely in Live.
    """
    errors: list[str] = []

    midi_channel = raw.get("MIDI_CHANNEL", DEFAULT_CONFIG.midi_channel)
    if not (_is_plain_int(midi_channel) and 1 <= midi_channel <= 16):
        errors.append(
            f"MIDI_CHANNEL must be an integer from 1 to 16 (got {midi_channel!r})"
        )

    num_track_columns = raw.get("NUM_TRACK_COLUMNS", DEFAULT_CONFIG.num_track_columns)
    if not (_is_plain_int(num_track_columns) and num_track_columns >= 1):
        errors.append(
            f"NUM_TRACK_COLUMNS must be a positive integer (got {num_track_columns!r})"
        )
        # Use default count while validating the CC lists below so we report
        # all problems in one pass.
        expected_track_cols = DEFAULT_CONFIG.num_track_columns
    else:
        expected_track_cols = num_track_columns

    expected_all_cols = expected_track_cols + 1
    cc_specs = (
        ("FADER_CCS", DEFAULT_CONFIG.fader_ccs, expected_all_cols),
        ("SEND_A_CCS", DEFAULT_CONFIG.send_a_ccs, expected_track_cols),
        ("SEND_B_CCS", DEFAULT_CONFIG.send_b_ccs, expected_track_cols),
        ("MUTE_BUTTON_CCS", DEFAULT_CONFIG.mute_button_ccs, expected_track_cols),
        ("SELECT_BUTTON_CCS", DEFAULT_CONFIG.select_button_ccs, expected_all_cols),
    )
    validated_ccs: dict[str, tuple[int, ...]] = {}
    for name, default_val, expected_len in cc_specs:
        ccs, cc_error = _validate_cc_group(
            name, raw.get(name, default_val), expected_len
        )
        validated_ccs[name] = ccs
        if cc_error is not None:
            errors.append(cc_error)

    recall_push_cc = raw.get("RECALL_PUSH_CC", DEFAULT_CONFIG.recall_push_cc)
    if not _is_midi_value(recall_push_cc):
        errors.append(
            f"RECALL_PUSH_CC must be an integer from 0 to 127 (got {recall_push_cc!r})"
        )

    if not errors:
        all_claimed = (
            *validated_ccs["FADER_CCS"],
            *validated_ccs["SEND_A_CCS"],
            *validated_ccs["SEND_B_CCS"],
            *validated_ccs["MUTE_BUTTON_CCS"],
            *validated_ccs["SELECT_BUTTON_CCS"],
            recall_push_cc,
        )
        if len(set(all_claimed)) != len(all_claimed):
            errors.append("Duplicate CC number found across MX12 control mappings")

    pickup_mode = raw.get("PICKUP_MODE", DEFAULT_CONFIG.pickup_mode)
    if pickup_mode not in _VALID_PICKUP_MODES:
        errors.append(
            f"PICKUP_MODE must be one of {sorted(_VALID_PICKUP_MODES)} "
            f"(got {pickup_mode!r})"
        )

    led_on = raw.get("LED_ON", DEFAULT_CONFIG.led_on)
    if not _is_midi_value(led_on):
        errors.append(f"LED_ON must be an integer from 0 to 127 (got {led_on!r})")

    led_off = raw.get("LED_OFF", DEFAULT_CONFIG.led_off)
    if not _is_midi_value(led_off):
        errors.append(f"LED_OFF must be an integer from 0 to 127 (got {led_off!r})")

    double_press_seconds = raw.get(
        "DOUBLE_PRESS_SECONDS", DEFAULT_CONFIG.double_press_seconds
    )
    is_number = isinstance(double_press_seconds, (int, float)) and not isinstance(
        double_press_seconds, bool
    )
    if not (is_number and double_press_seconds > 0):
        errors.append(
            "DOUBLE_PRESS_SECONDS must be a positive number "
            f"(got {double_press_seconds!r})"
        )

    if errors:
        return DEFAULT_CONFIG, errors

    return (
        MixerConfig(
            midi_channel=midi_channel,
            num_track_columns=num_track_columns,
            fader_ccs=validated_ccs["FADER_CCS"],
            send_a_ccs=validated_ccs["SEND_A_CCS"],
            send_b_ccs=validated_ccs["SEND_B_CCS"],
            mute_button_ccs=validated_ccs["MUTE_BUTTON_CCS"],
            select_button_ccs=validated_ccs["SELECT_BUTTON_CCS"],
            recall_push_cc=recall_push_cc,
            pickup_mode=pickup_mode,
            led_on=led_on,
            led_off=led_off,
            double_press_seconds=float(double_press_seconds),
        ),
        [],
    )


def load_config() -> tuple[MixerConfig, list[str]]:
    """Validate the module-level settings in this file."""
    return validate_config(globals())
