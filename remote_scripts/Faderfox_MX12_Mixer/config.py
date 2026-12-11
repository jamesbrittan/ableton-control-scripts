"""User-editable configuration and validation for Faderfox_MX12_Mixer.

Edit the constants below to match your MX12 setup. When Live loads the script,
``load_config()`` checks every value. An invalid value falls back to its
factory default and produces a message the script logs to ``Log.txt``; the
other values you set are still used.

CC 12, 24 and 61 are deliberately unclaimed so they stay available for Live's
own MIDI Map mode. Set ``SHIFT_BUTTON_CC = None`` to leave CC 48 unclaimed too.
"""

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .pickup import MODE_PICKUP, VALID_MODES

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

# Grey button CCs for Columns 1-11 (Mute Row).
MUTE_BUTTON_CCS = tuple(range(37, 48))

# Grey button 12 CC used as a momentary Shift modifier for Select Row:
# hold this button while pressing a green Select button to select that track
# in Live and on Push without moving the OXI E16 (pressing a green button
# without Shift brings the E16 back in line). Set to None to disable and
# leave CC 48 unclaimed for Live's MIDI Map mode.
SHIFT_BUTTON_CC: int | None = 48

# Green button CCs for Columns 1-12 (Select Row; Column 12 selects Main Track).
SELECT_BUTTON_CCS = tuple(range(49, 61))

# Encoder push CC used for double-press Hardware Recall.
# Encoder turn (CC 61) is deliberately unclaimed for Live's MIDI Map mode.
RECALL_PUSH_CC = 62

# Pick-up behaviour for faders and pots: "pickup" (wait to cross Live's value)
# or "jump" (apply straight away). See docs/adr/0001-mx12-hardware-is-truth.md.
PICKUP_MODE = MODE_PICKUP  # the string "pickup"; set to "jump" to change it

# MIDI values sent back to button LEDs (MX12 buttons must be in LED mode EHt).
LED_ON = 127
LED_OFF = 0

# Maximum gap in seconds between two presses of the recall encoder push to
# count as a double press (above 0, at most 5).
DOUBLE_PRESS_SECONDS = 0.4


@dataclass(frozen=True)
class MixerConfig:
    """Validated runtime settings for Faderfox_MX12_Mixer.

    The field defaults are the *factory* settings, written out here rather
    than taken from the constants above. The constants are what the user
    edits; if one is invalid it must fall back to these factory values, not
    to the same invalid value.
    """

    midi_channel: int = 2
    num_track_columns: int = 11
    fader_ccs: tuple[int, ...] = tuple(range(25, 37))
    send_a_ccs: tuple[int, ...] = tuple(range(1, 12))
    send_b_ccs: tuple[int, ...] = tuple(range(13, 24))
    mute_button_ccs: tuple[int, ...] = tuple(range(37, 48))
    shift_button_cc: int | None = 48
    select_button_ccs: tuple[int, ...] = tuple(range(49, 61))
    recall_push_cc: int = 62
    pickup_mode: str = MODE_PICKUP
    led_on: int = 127
    led_off: int = 0
    double_press_seconds: float = 0.4

    @property
    def midi_channel_index(self) -> int:
        """Return the 0-based MIDI channel (0-15) expected by Live's API."""
        return self.midi_channel - 1


DEFAULT_CONFIG = MixerConfig()

# Longest accepted double-press window, in seconds. Anything longer would make
# unrelated presses count as a double press.
MAX_DOUBLE_PRESS_SECONDS = 5.0


def _is_plain_int(value: Any) -> bool:
    """Return True for an int that is not a bool (bool subclasses int in Python)."""
    return isinstance(value, int) and not isinstance(value, bool)


def show_value(value: Any) -> str:
    """Return a short, safe description of a user-supplied value for Log.txt.

    ``repr()`` can itself raise (Python 3.11 refuses to turn an int of more
    than 4,300 digits into text) and can be enormous, so cap it.
    """
    try:
        text = repr(value)
    except Exception:
        return f"<a very large {type(value).__name__}>"
    return text if len(text) <= 40 else f"{text[:37]}..."


def _is_midi_value(value: Any) -> bool:
    """Return True for a valid 7-bit MIDI data value (0-127)."""
    return _is_plain_int(value) and 0 <= value <= 127


def _is_valid_midi_channel(value: Any) -> bool:
    return _is_plain_int(value) and 1 <= value <= 16


def _is_valid_pickup_mode(value: Any) -> bool:
    # Check it's a string first: ``in`` on a frozenset hashes the value, and
    # an unhashable value such as a list would raise TypeError.
    return isinstance(value, str) and value in VALID_MODES


def is_valid_double_press_seconds(value: Any) -> bool:
    """Return True when ``value`` is a finite number in ``(0, MAX_DOUBLE_PRESS_SECONDS]``."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        seconds = float(value)
    except OverflowError:
        # An int too big to be a float, e.g. 10**400.
        return False
    # math.isfinite rejects NaN and infinity.
    return math.isfinite(seconds) and 0 < seconds <= MAX_DOUBLE_PRESS_SECONDS


def _validate_cc_group(name: str, values: Any, expected_len: int) -> str | None:
    """Return an error message if ``values`` isn't ``expected_len`` CC numbers."""
    # A str is also a Sequence in Python, so rule strings out explicitly.
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        return f"{name} must be a sequence of {expected_len} CC numbers"
    if len(values) != expected_len:
        return f"{name} must contain {expected_len} CC numbers (got {len(values)})"
    for item in values:
        if not _is_midi_value(item):
            # show_value() writes the value as Python would (e.g. '5' for text
            # versus 5 for a number), safely and kept short.
            return (
                f"{name} contains invalid CC value {show_value(item)} (must be 0-127)"
            )
    return None


def validate_config(raw: Mapping[str, Any]) -> tuple[MixerConfig, list[str]]:
    """Validate raw config values, falling back per setting on error.

    Args:
        raw: Mapping of config constant names (such as ``"MIDI_CHANNEL"``) to
            user-supplied values. Missing names use their defaults.

    Returns:
        ``(config, errors)``. Each invalid setting is replaced by its default
        and described in ``errors``; valid settings are kept. The CC mappings
        are the exception: they are checked together and, if any is invalid
        or two controls share a CC, all of them fall back to the defaults so
        a partial fallback can't create new clashes. Never raises.
    """
    errors: list[str] = []
    defaults = DEFAULT_CONFIG

    def setting(
        name: str, default: Any, is_valid: Callable[[Any], bool], rule: str
    ) -> Any:
        value = raw.get(name, default)
        if is_valid(value):
            return value
        errors.append(
            f"{name} {rule} (got {show_value(value)}); using default {default!r}"
        )
        return default

    midi_channel = setting(
        "MIDI_CHANNEL",
        defaults.midi_channel,
        _is_valid_midi_channel,
        "must be an integer from 1 to 16",
    )
    num_track_columns = setting(
        "NUM_TRACK_COLUMNS",
        defaults.num_track_columns,
        lambda value: _is_plain_int(value) and value >= 1,
        "must be a positive integer",
    )
    pickup_mode = setting(
        "PICKUP_MODE",
        defaults.pickup_mode,
        _is_valid_pickup_mode,
        f"must be one of {sorted(VALID_MODES)}",
    )
    led_on = setting(
        "LED_ON", defaults.led_on, _is_midi_value, "must be an integer from 0 to 127"
    )
    led_off = setting(
        "LED_OFF", defaults.led_off, _is_midi_value, "must be an integer from 0 to 127"
    )
    double_press_seconds = setting(
        "DOUBLE_PRESS_SECONDS",
        defaults.double_press_seconds,
        is_valid_double_press_seconds,
        "must be a number of seconds above 0 and at most 5",
    )

    # CC mappings: (field name, config name, expected count).
    all_columns = num_track_columns + 1
    cc_specs = (
        ("fader_ccs", "FADER_CCS", all_columns),
        ("send_a_ccs", "SEND_A_CCS", num_track_columns),
        ("send_b_ccs", "SEND_B_CCS", num_track_columns),
        ("mute_button_ccs", "MUTE_BUTTON_CCS", num_track_columns),
        ("select_button_ccs", "SELECT_BUTTON_CCS", all_columns),
    )
    cc_values: dict[str, Any] = {}
    cc_errors: list[str] = []
    for field_name, config_name, expected_len in cc_specs:
        value = raw.get(config_name, getattr(defaults, field_name))
        error = _validate_cc_group(config_name, value, expected_len)
        if error is None:
            cc_values[field_name] = tuple(value)
        else:
            cc_errors.append(error)

    shift_button_cc = raw.get("SHIFT_BUTTON_CC", defaults.shift_button_cc)
    if shift_button_cc is not None and not _is_midi_value(shift_button_cc):
        cc_errors.append(
            f"SHIFT_BUTTON_CC must be None or an integer from 0 to 127 "
            f"(got {show_value(shift_button_cc)})"
        )

    recall_push_cc = raw.get("RECALL_PUSH_CC", defaults.recall_push_cc)
    if not _is_midi_value(recall_push_cc):
        cc_errors.append(
            f"RECALL_PUSH_CC must be an integer from 0 to 127 (got {show_value(recall_push_cc)})"
        )

    if not cc_errors:
        claimed = [cc for ccs in cc_values.values() for cc in ccs] + [recall_push_cc]
        if shift_button_cc is not None:
            claimed.append(shift_button_cc)
        # A set keeps one copy of each number, so a shorter set means two
        # controls share a CC.
        if len(set(claimed)) != len(claimed):
            cc_errors.append("two MX12 controls share the same CC number")

    if cc_errors:
        if num_track_columns != defaults.num_track_columns:
            # The default CC maps only fit the default Column count.
            num_track_columns = defaults.num_track_columns
            cc_errors.append(
                "NUM_TRACK_COLUMNS reset to its default to match the default CC numbers"
            )
        errors.extend(cc_errors)
        errors.append("all CC numbers reset to their defaults")
        cc_values = {
            field_name: getattr(defaults, field_name) for field_name, _, _ in cc_specs
        }
        shift_button_cc = defaults.shift_button_cc
        recall_push_cc = defaults.recall_push_cc

    return (
        MixerConfig(
            midi_channel=midi_channel,
            num_track_columns=num_track_columns,
            shift_button_cc=shift_button_cc,
            recall_push_cc=recall_push_cc,
            pickup_mode=pickup_mode,
            led_on=led_on,
            led_off=led_off,
            double_press_seconds=float(double_press_seconds),
            # ``**cc_values`` passes each dict entry as a keyword argument,
            # e.g. fader_ccs=(25, ..., 36).
            **cc_values,
        ),
        errors,
    )


def load_config() -> tuple[MixerConfig, list[str]]:
    """Validate the settings at the top of this file. Never raises.

    ``globals()`` is this module's own variables as a dict, so the constants
    above are read by name exactly as the user edited them. Any unexpected
    error falls back to the factory settings rather than stopping the script.
    The caller logs any returned errors through a ``log_once.OnceLogger``.
    """
    try:
        return validate_config(globals())
    except Exception as exc:
        return DEFAULT_CONFIG, [
            f"Could not read config.py ({exc}); using factory settings"
        ]
