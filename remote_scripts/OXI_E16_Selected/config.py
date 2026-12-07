"""User-editable configuration and startup validation for OXI_E16_Selected.

Edit the module-level constants below to customise the E16 layout, tag prefix,
Short-name Table or MIDI routing. When the script starts in Live,
:func:`load_config` checks every setting; if anything is invalid, the script
logs the problems to ``Log.txt`` and falls back to the defaults so Live never
breaks.

This module intentionally imports only the Python standard library (never
``Live`` or ``ableton``) so it can be unit-tested outside Live.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

# MIDI channel as shown on the E16 (1-16). Converted to 0-15 inside Live's API.
MIDI_CHANNEL = 1

# Absolute CC numbers for E16 encoders 1-16 (factory default: CC 1-16).
# Python's range(1, 17) stops before 17, giving CCs 1 through 16 inclusive.
ENCODER_CCS = tuple(range(1, 17))

# Supported Encoder Section sources. Defined as constants so every module
# shares the exact same source identifiers.
SOURCE_SELECTED_TAGGED = "selected_tagged"
SOURCE_MAIN_TAGGED = "main_tagged"
SOURCE_SELECTED_SENDS = "selected_sends"
VALID_SECTION_SOURCES = frozenset(
    (SOURCE_SELECTED_TAGGED, SOURCE_MAIN_TAGGED, SOURCE_SELECTED_SENDS)
)

# Encoder Section layout (1-based encoder numbers 1-16):
# - 1-8:   Selected Track's Tagged Parameters (blank when Main Track selected)
# - 9-12:  Main Track's Tagged Parameters (always shown, whatever is selected)
# - 13-16: Selected Track's Sends A-D (blank where a return track doesn't exist)
SECTIONS = [
    {"source": SOURCE_SELECTED_TAGGED, "encoders": range(1, 9)},
    {"source": SOURCE_MAIN_TAGGED, "encoders": range(9, 13)},
    {"source": SOURCE_SELECTED_SENDS, "encoders": range(13, 17)},
]

# Prefix that marks a Rack macro as a Tagged Parameter (for example "!HPF" or
# "!5 Drive"). Untagged macros are left alone for Push.
TAG_PREFIX = "!"

# Optional Short-name Table: maps full parameter names (matched case-insensitively)
# to hand-picked 4-character Labels, taking priority over automatic abbreviation.
SHORT_NAMES: dict[str, str] = {
    # "Filter Cutoff": "Cut",
    # "Dry/Wet": "Mix",
}

# CC sent by pushing encoder 16 (momentary, value 127 on press) to trigger
# double-press Hardware Recall on the MX12 script. Must not clash with ENCODER_CCS.
RECALL_TRIGGER_CC = 100

# Maximum gap in seconds between two recall presses to count as a double press.
DOUBLE_PRESS_SECONDS = 0.4

# Leave False when using the main Lua script (Live's native CC feedback moves
# the E16 LED rings). Set True only when using the fallback script-encoder Lua.
SEND_SYSEX_VALUES = False

# Non-commercial SysEx manufacturer ID shared with the E16 Lua script (0x00-0x7F).
SYSEX_MANUFACTURER_ID = 0x7D

# Package name of the companion MX12 Remote Script, imported lazily on double
# press to call its hardware_recall() entry point.
MX12_SCRIPT_PACKAGE = "Faderfox_MX12_Mixer"

NUM_ENCODERS = 16
_MIN_ENCODER = 1
_MAX_ENCODER = NUM_ENCODERS
_MIDI_DATA_MAX = 0x7F


@dataclass(frozen=True)
class E16Config:
    """Validated runtime settings for OXI_E16_Selected."""

    midi_channel: int = MIDI_CHANNEL
    encoder_ccs: tuple[int, ...] = ENCODER_CCS
    sections: tuple[dict[str, Any], ...] = (
        {"source": SOURCE_SELECTED_TAGGED, "encoders": tuple(range(1, 9))},
        {"source": SOURCE_MAIN_TAGGED, "encoders": tuple(range(9, 13))},
        {"source": SOURCE_SELECTED_SENDS, "encoders": tuple(range(13, 17))},
    )
    tag_prefix: str = TAG_PREFIX
    short_names: tuple[tuple[str, str], ...] = ()
    recall_trigger_cc: int = RECALL_TRIGGER_CC
    double_press_seconds: float = DOUBLE_PRESS_SECONDS
    send_sysex_values: bool = SEND_SYSEX_VALUES
    sysex_manufacturer_id: int = SYSEX_MANUFACTURER_ID
    mx12_script_package: str = MX12_SCRIPT_PACKAGE

    @property
    def midi_channel_index(self) -> int:
        """Return the 0-based MIDI channel (0-15) expected by Live's API."""
        return self.midi_channel - 1

    def short_names_dict(self) -> dict[str, str]:
        """Return the Short-name Table as a plain dictionary."""
        return dict(self.short_names)


DEFAULT_CONFIG = E16Config()


def _is_plain_int(value: Any) -> bool:
    """Return True for an int that is not a bool (bool subclasses int in Python)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _is_midi_value(value: Any) -> bool:
    """Return True for a valid 7-bit MIDI data value (0-127)."""
    return _is_plain_int(value) and 0 <= value <= _MIDI_DATA_MAX


def _validate_encoder_ccs(values: Any) -> tuple[tuple[int, ...], str | None]:
    """Validate ``ENCODER_CCS`` as 16 unique MIDI CC numbers (0-127)."""
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        return (), f"ENCODER_CCS must be a sequence of {NUM_ENCODERS} CC numbers"

    if len(values) != NUM_ENCODERS:
        return (
            (),
            f"ENCODER_CCS must contain {NUM_ENCODERS} CC numbers (got {len(values)})",
        )

    ccs: list[int] = []
    for item in values:
        if not _is_midi_value(item):
            return (), f"ENCODER_CCS contains invalid CC value {item!r} (must be 0-127)"
        ccs.append(item)

    if len(set(ccs)) != len(ccs):
        return (), "ENCODER_CCS contains duplicate CC numbers"

    return tuple(ccs), None


def _validate_sections(
    raw_sections: Any,
) -> tuple[tuple[dict[str, Any], ...], list[str]]:
    """Validate ``SECTIONS``: known sources, valid encoders 1-16, no duplicates."""
    if isinstance(raw_sections, (str, bytes)) or not isinstance(raw_sections, Sequence):
        return (), ["SECTIONS must be a sequence of section definitions"]

    normalised: list[dict[str, Any]] = []
    errors: list[str] = []
    seen_encoders: set[int] = set()

    for idx, section in enumerate(raw_sections):
        if not isinstance(section, Mapping):
            errors.append(
                f"SECTIONS[{idx}] must be a mapping with 'source' and 'encoders'"
            )
            continue

        source = section.get("source")
        if not isinstance(source, str) or source not in VALID_SECTION_SOURCES:
            errors.append(
                f"SECTIONS[{idx}] has unknown source {source!r} "
                f"(expected one of {sorted(VALID_SECTION_SOURCES)})"
            )

        raw_encoders = section.get("encoders")
        if isinstance(raw_encoders, (str, bytes)) or not isinstance(
            raw_encoders, Iterable
        ):
            errors.append(
                f"SECTIONS[{idx}] 'encoders' must be an iterable of ints 1-16"
            )
            continue

        section_encoders: list[int] = []
        for enc in raw_encoders:
            if not (_is_plain_int(enc) and _MIN_ENCODER <= enc <= _MAX_ENCODER):
                errors.append(
                    f"SECTIONS[{idx}] contains invalid encoder number {enc!r} (must be 1-16)"
                )
                continue
            if enc in seen_encoders:
                errors.append(
                    f"Encoder {enc} appears in more than one place in SECTIONS"
                )
                continue
            seen_encoders.add(enc)
            section_encoders.append(enc)

        normalised.append({"source": source, "encoders": tuple(section_encoders)})

    return tuple(normalised), errors


def validate_config(raw: Mapping[str, Any]) -> tuple[E16Config, list[str]]:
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

    encoder_ccs, cc_error = _validate_encoder_ccs(
        raw.get("ENCODER_CCS", DEFAULT_CONFIG.encoder_ccs)
    )
    if cc_error is not None:
        errors.append(cc_error)

    sections, section_errors = _validate_sections(
        raw.get("SECTIONS", DEFAULT_CONFIG.sections)
    )
    errors.extend(section_errors)

    tag_prefix = raw.get("TAG_PREFIX", DEFAULT_CONFIG.tag_prefix)
    if not isinstance(tag_prefix, str) or not tag_prefix:
        errors.append(f"TAG_PREFIX must be a non-empty string (got {tag_prefix!r})")

    short_names_raw = raw.get("SHORT_NAMES", {})
    short_names_pairs: list[tuple[str, str]] = []
    if not isinstance(short_names_raw, Mapping):
        errors.append("SHORT_NAMES must be a dictionary mapping strings to strings")
    else:
        for key, value in short_names_raw.items():
            if not (isinstance(key, str) and isinstance(value, str)):
                errors.append(
                    f"SHORT_NAMES entry {key!r}: {value!r} must map str to str"
                )
            else:
                short_names_pairs.append((key, value))

    recall_trigger_cc = raw.get("RECALL_TRIGGER_CC", DEFAULT_CONFIG.recall_trigger_cc)
    if not _is_midi_value(recall_trigger_cc):
        errors.append(
            f"RECALL_TRIGGER_CC must be an integer from 0 to 127 (got {recall_trigger_cc!r})"
        )
    elif cc_error is None and recall_trigger_cc in encoder_ccs:
        errors.append(
            f"RECALL_TRIGGER_CC ({recall_trigger_cc}) must not clash with ENCODER_CCS"
        )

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

    send_sysex_values = raw.get("SEND_SYSEX_VALUES", DEFAULT_CONFIG.send_sysex_values)
    if not isinstance(send_sysex_values, bool):
        errors.append(
            f"SEND_SYSEX_VALUES must be True or False (got {send_sysex_values!r})"
        )

    sysex_manufacturer_id = raw.get(
        "SYSEX_MANUFACTURER_ID", DEFAULT_CONFIG.sysex_manufacturer_id
    )
    if not _is_midi_value(sysex_manufacturer_id):
        errors.append(
            "SYSEX_MANUFACTURER_ID must be an integer from 0x00 to 0x7F "
            f"(got {sysex_manufacturer_id!r})"
        )

    mx12_script_package = raw.get(
        "MX12_SCRIPT_PACKAGE", DEFAULT_CONFIG.mx12_script_package
    )
    if not isinstance(mx12_script_package, str) or not mx12_script_package:
        errors.append(
            "MX12_SCRIPT_PACKAGE must be a non-empty string "
            f"(got {mx12_script_package!r})"
        )

    if errors:
        return DEFAULT_CONFIG, errors

    return (
        E16Config(
            midi_channel=midi_channel,
            encoder_ccs=encoder_ccs,
            sections=sections,
            tag_prefix=tag_prefix,
            short_names=tuple(short_names_pairs),
            recall_trigger_cc=recall_trigger_cc,
            double_press_seconds=float(double_press_seconds),
            send_sysex_values=send_sysex_values,
            sysex_manufacturer_id=sysex_manufacturer_id,
            mx12_script_package=mx12_script_package,
        ),
        [],
    )


def load_config() -> tuple[E16Config, list[str]]:
    """Validate the module-level settings in this file."""
    return validate_config(globals())
