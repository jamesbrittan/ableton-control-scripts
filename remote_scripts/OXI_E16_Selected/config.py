"""User-editable configuration and startup validation for OXI_E16_Selected.

Edit the module-level constants below to customise the E16 layout, tag prefix,
Short-name Table or MIDI routing. When the script starts in Live,
:func:`load_config` checks every setting. An invalid setting falls back to its
factory default and produces a message the script logs to ``Log.txt``; the
other settings you made are still used.

This module imports only the Python standard library so it can be unit-tested
outside Live.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

# MIDI channel as shown on the E16 (1-16). Converted to 0-15 inside Live's API.
MIDI_CHANNEL = 1

# Absolute CC numbers for E16 encoders 1-16 (factory default: CC 1-16).
# Python's range(1, 17) stops before 17, giving CCs 1 through 16 inclusive.
ENCODER_CCS = tuple(range(1, 17))

# Supported Encoder Section sources, named once so every module uses the same
# identifiers.
SOURCE_SELECTED_TAGGED = "selected_tagged"
SOURCE_MAIN_TAGGED = "main_tagged"
SOURCE_SELECTED_SENDS = "selected_sends"
# A frozenset is an unchangeable set: fast "is this one of these?" checks.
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
# Empty by default. It applies to every encoder, and wins over
# OVERBRIDGE_SHORT_NAMES below when both name the same parameter.
SHORT_NAMES: dict[str, str] = {}

# Overbridge (Elektron Syntakt) support. The Overbridge plug-in lives on the track
# named OVERBRIDGE_HOST_TRACK_NAME. A track whose name starts with
# OVERBRIDGE_VOICE_TRACK_PREFIX (keep the trailing space) is a Voice Track: while
# it is selected, the plug-in's configured parameters whose names start with the
# voice name fill any free Selected Track encoders.
OVERBRIDGE_HOST_TRACK_NAME = "Overbridge"
OVERBRIDGE_VOICE_TRACK_PREFIX = "ST "
# Optional: map a voice name to a different parameter-name prefix, for example
# {"Kick": "T1"} if the plug-in names that voice's parameters "T1 ...".
OVERBRIDGE_VOICES: dict[str, str] = {}
# Short-name Table for Overbridge parameters only (names without the voice's
# parameter prefix, matched case-insensitively). Unlike SHORT_NAMES it never
# relabels Rack Tagged Parameters or Sends. Edit or clear it freely.
OVERBRIDGE_SHORT_NAMES: dict[str, str] = {
    "Filter Frequency": "Freq",
    "Filter Resonance": "Res",
    "Filter Env. Depth": "Fdep",
    "Filter Decay Time": "Fdec",
    "Amp Attack Time": "Attk",
    "Amp Decay Time": "Dec",
    "Amp Hold Time": "Hold",
    "Amp Sustain Level": "Sust",
    "Amp Release Time": "Rel",
    "LFO1 Depth": "LFO",
}
# Order in which a voice's parameters take encoders (names without the voice
# prefix, matched ignoring case). Live lists plug-in parameters in an arbitrary
# order, so this is what decides which encoder is which. Parameters not listed
# go after these, in Live's order. An empty list keeps Live's order.
OVERBRIDGE_PARAMETER_ORDER: tuple[str, ...] = (
    "Filter Frequency",
    "Filter Resonance",
    "Filter Env. Depth",
    "Filter Decay Time",
    "Amp Attack Time",
    "Amp Decay Time",
    "Amp Hold Time",
    "Amp Sustain Level",
    "Amp Release Time",
    "LFO1 Depth",
)
# Mode-aware parameters. Overbridge keeps every parameter exposed whatever mode
# a voice is in, so this says which to hide. Each key is a mode parameter (the
# part of its name after the voice prefix, so "Amp Mode" for "T1 Amp Mode"). It
# is never mapped itself. Under it, each mode setting lists the parameters (also
# without the prefix) to hide while the voice is in that mode.
# Overbridge exposes Amp Mode as a continuous 0.00-1.00 parameter rather than
# a named dropdown: 0.00 is AHD and 1.00 is ADSR.
OVERBRIDGE_MODES: dict[str, dict[str, tuple[str, ...]]] = {
    "Amp Mode": {
        "0.00": ("Amp Sustain Level", "Amp Release Time"),
        "1.00": ("Amp Hold Time",),
    },
}

# Leave False with lua/e16_live.e16script (Live's native CC feedback moves the
# E16 LED rings). Set True only if a custom Lua script reads 14-bit SysEx values.
SEND_SYSEX_VALUES = False

# Non-commercial SysEx manufacturer ID shared with the E16 Lua script (0x00-0x7F).
SYSEX_MANUFACTURER_ID = 0x7D

NUM_ENCODERS = 16
_MIDI_DATA_MAX = 0x7F


@dataclass(frozen=True)
class E16Config:
    """Validated runtime settings for OXI_E16_Selected.

    The field defaults are the *factory* settings, written out here rather
    than taken from the constants above. The constants are what the user
    edits; if one is invalid it must fall back to these factory values, not
    to the same invalid value.
    """

    midi_channel: int = 1
    encoder_ccs: tuple[int, ...] = tuple(range(1, 17))
    sections: tuple[dict[str, Any], ...] = (
        {"source": SOURCE_SELECTED_TAGGED, "encoders": tuple(range(1, 9))},
        {"source": SOURCE_MAIN_TAGGED, "encoders": tuple(range(9, 13))},
        {"source": SOURCE_SELECTED_SENDS, "encoders": tuple(range(13, 17))},
    )
    tag_prefix: str = "!"
    short_names: tuple[tuple[str, str], ...] = ()
    overbridge_host_track_name: str = "Overbridge"
    overbridge_voice_track_prefix: str = "ST "
    overbridge_voices: tuple[tuple[str, str], ...] = ()
    overbridge_short_names: tuple[tuple[str, str], ...] = (
        ("Filter Frequency", "Freq"),
        ("Filter Resonance", "Res"),
        ("Filter Env. Depth", "Fdep"),
        ("Filter Decay Time", "Fdec"),
        ("Amp Attack Time", "Attk"),
        ("Amp Decay Time", "Dec"),
        ("Amp Hold Time", "Hold"),
        ("Amp Sustain Level", "Sust"),
        ("Amp Release Time", "Rel"),
        ("LFO1 Depth", "LFO"),
    )
    overbridge_parameter_order: tuple[str, ...] = (
        "Filter Frequency",
        "Filter Resonance",
        "Filter Env. Depth",
        "Filter Decay Time",
        "Amp Attack Time",
        "Amp Decay Time",
        "Amp Hold Time",
        "Amp Sustain Level",
        "Amp Release Time",
        "LFO1 Depth",
    )
    overbridge_modes: tuple[tuple[str, tuple[tuple[str, tuple[str, ...]], ...]], ...] = (
        (
            "Amp Mode",
            (
                ("0.00", ("Amp Sustain Level", "Amp Release Time")),
                ("1.00", ("Amp Hold Time",)),
            ),
        ),
    )
    send_sysex_values: bool = False
    sysex_manufacturer_id: int = 0x7D

    @property
    def midi_channel_index(self) -> int:
        """Return the 0-based MIDI channel (0-15) expected by Live's API."""
        return self.midi_channel - 1

    def short_names_dict(self) -> dict[str, str]:
        """Return the Short-name Table as a plain dictionary."""
        return dict(self.short_names)

    def overbridge_short_names_dict(self) -> dict[str, str]:
        """Return the Overbridge Short-name Table as a plain dictionary."""
        return dict(self.overbridge_short_names)

    def overbridge_voices_dict(self) -> dict[str, str]:
        """Return the Overbridge voice-prefix table as a plain dictionary."""
        return dict(self.overbridge_voices)

    def overbridge_modes_dict(self) -> dict[str, dict[str, tuple[str, ...]]]:
        """Return the Overbridge mode rules as plain nested dictionaries."""
        return {
            mode_parameter: dict(modes) for mode_parameter, modes in self.overbridge_modes
        }


DEFAULT_CONFIG = E16Config()


def _show(value: Any) -> str:
    """Return a short, safe description of a user-supplied value for Log.txt.

    ``repr()`` can itself raise (Python 3.11 refuses to turn an int of more
    than 4,300 digits into text) and can be enormous, so cap it.
    """
    try:
        text = repr(value)
    except Exception:
        return f"<a very large {type(value).__name__}>"
    return text if len(text) <= 40 else f"{text[:37]}..."


def _is_plain_int(value: Any) -> bool:
    """Return True for an int that is not a bool (bool subclasses int in Python)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _is_midi_value(value: Any) -> bool:
    """Return True for a valid 7-bit MIDI data value (0-127)."""
    return _is_plain_int(value) and 0 <= value <= _MIDI_DATA_MAX


def _is_sequence(value: Any) -> bool:
    """Return True for a list, tuple or range. A str is also a Sequence in
    Python, so strings and bytes are ruled out explicitly."""
    return isinstance(value, Sequence) and not isinstance(value, (str, bytes))


def _validate_encoder_ccs(values: Any) -> str | None:
    """Return an error message unless ``values`` is 16 unique CC numbers."""
    if not _is_sequence(values):
        return f"ENCODER_CCS must be a sequence of {NUM_ENCODERS} CC numbers"
    if len(values) != NUM_ENCODERS:
        return f"ENCODER_CCS must contain {NUM_ENCODERS} CC numbers (got {len(values)})"
    for item in values:
        if not _is_midi_value(item):
            # _show() writes the value as Python would (e.g. '5' for text
            # versus 5 for a number), safely and kept short.
            return (
                f"ENCODER_CCS contains invalid CC value {_show(item)} (must be 0-127)"
            )
    # A set keeps one copy of each number, so a shorter set means a duplicate.
    if len(set(values)) != len(values):
        return "ENCODER_CCS contains duplicate CC numbers"
    return None


def _validate_sections(raw_sections: Any) -> str | None:
    """Return the first problem with ``SECTIONS``, or ``None`` if it's valid.

    Each section needs a known ``source`` and 1-16 encoder numbers, and each
    encoder may appear in only one section. Sizes are checked before looping,
    so a mistake such as ``range(13, 10**6)`` is rejected instantly.
    """
    if not _is_sequence(raw_sections) or len(raw_sections) > NUM_ENCODERS:
        return "SECTIONS must be a list of section definitions"

    seen_encoders: set[int] = set()
    for idx, section in enumerate(raw_sections):
        if not isinstance(section, Mapping):
            return f"SECTIONS[{idx}] must be a dictionary with 'source' and 'encoders'"
        source = section.get("source")
        # Check it's a string first: ``in`` on a frozenset hashes the value,
        # and an unhashable value such as a list would raise TypeError.
        if not (isinstance(source, str) and source in VALID_SECTION_SOURCES):
            return (
                f"SECTIONS[{idx}] has unknown source {_show(source)} "
                f"(expected one of {sorted(VALID_SECTION_SOURCES)})"
            )
        encoders = section.get("encoders")
        if not _is_sequence(encoders) or len(encoders) > NUM_ENCODERS:
            return f"SECTIONS[{idx}] 'encoders' must be a list of up to 16 numbers 1-16"
        for encoder in encoders:
            if not (_is_plain_int(encoder) and 1 <= encoder <= NUM_ENCODERS):
                return f"SECTIONS[{idx}] has invalid encoder number {_show(encoder)} (must be 1-16)"
            if encoder in seen_encoders:
                return f"Encoder {encoder} appears in more than one section"
            seen_encoders.add(encoder)
    return None


def _validate_modes(raw_modes: Any, errors: list[str]) -> tuple[Any, ...] | None:
    """Return the cleaned ``OVERBRIDGE_MODES`` rules, or ``None`` to use the default.

    A whole-setting mistake falls back to the factory rules; a bad entry is
    dropped on its own, with a message for each.
    """
    if not isinstance(raw_modes, Mapping):
        errors.append(
            "OVERBRIDGE_MODES must be a dictionary of dictionaries; "
            "using the factory default"
        )
        return None
    cleaned = []
    for mode_parameter, modes in raw_modes.items():
        entry_ok = (
            isinstance(mode_parameter, str)
            and mode_parameter.strip() != ""
            and isinstance(modes, Mapping)
        )
        rules = []
        if entry_ok:
            for mode, names in modes.items():
                if (
                    isinstance(mode, str)
                    and _is_sequence(names)
                    and all(isinstance(name, str) for name in names)
                ):
                    rules.append((mode, tuple(names)))
                else:
                    entry_ok = False
        if entry_ok:
            cleaned.append((mode_parameter, tuple(rules)))
        else:
            errors.append(
                f"OVERBRIDGE_MODES entry {_show(mode_parameter)} must map mode "
                "names to lists of parameter names; ignoring it"
            )
    return tuple(cleaned)


def validate_config(raw: Mapping[str, Any]) -> tuple[E16Config, list[str]]:
    """Validate raw config values, falling back per setting on error.

    Args:
        raw: Mapping of config constant names (such as ``"MIDI_CHANNEL"``) to
            user-supplied values. Missing names use their factory defaults.

    Returns:
        ``(config, errors)``. Each invalid setting is replaced by its factory
        default and described in ``errors``; valid settings are kept.
        Invalid ``SHORT_NAMES`` entries are dropped one by one. Never raises.
    """
    errors: list[str] = []
    defaults = DEFAULT_CONFIG

    def setting(
        name: str, default: Any, is_valid: Callable[[Any], bool], rule: str
    ) -> Any:
        value = raw.get(name, default)
        if is_valid(value):
            return value
        errors.append(f"{name} {rule} (got {_show(value)}); using the factory default")
        return default

    midi_channel = setting(
        "MIDI_CHANNEL",
        defaults.midi_channel,
        lambda value: _is_plain_int(value) and 1 <= value <= 16,
        "must be a whole number from 1 to 16",
    )
    tag_prefix = setting(
        "TAG_PREFIX",
        defaults.tag_prefix,
        lambda value: isinstance(value, str) and value.strip() == value and value != "",
        "must be non-empty text with no surrounding spaces",
    )
    overbridge_host_track_name = setting(
        "OVERBRIDGE_HOST_TRACK_NAME",
        defaults.overbridge_host_track_name,
        lambda value: isinstance(value, str) and value.strip() != "",
        "must be non-empty text",
    )
    # Unlike TAG_PREFIX, spaces matter here: "ST " (with its space) stops "STR"
    # counting as a Voice Track, so only an empty prefix is rejected.
    overbridge_voice_track_prefix = setting(
        "OVERBRIDGE_VOICE_TRACK_PREFIX",
        defaults.overbridge_voice_track_prefix,
        lambda value: isinstance(value, str) and value != "",
        "must be non-empty text",
    )
    send_sysex_values = setting(
        "SEND_SYSEX_VALUES",
        defaults.send_sysex_values,
        lambda value: isinstance(value, bool),
        "must be True or False",
    )
    sysex_manufacturer_id = setting(
        "SYSEX_MANUFACTURER_ID",
        defaults.sysex_manufacturer_id,
        _is_midi_value,
        "must be a number from 0x00 to 0x7F",
    )

    raw_sections = raw.get("SECTIONS", defaults.sections)
    section_error = _validate_sections(raw_sections)
    if section_error is None:
        sections = tuple(
            {"source": section["source"], "encoders": tuple(section["encoders"])}
            for section in raw_sections
        )
    else:
        errors.append(f"{section_error}; using the factory SECTIONS")
        sections = defaults.sections

    encoder_ccs = raw.get("ENCODER_CCS", defaults.encoder_ccs)
    cc_error = _validate_encoder_ccs(encoder_ccs)
    if cc_error is None:
        encoder_ccs = tuple(encoder_ccs)
    else:
        errors.append(f"{cc_error}; using the factory ENCODER_CCS")
        encoder_ccs = defaults.encoder_ccs

    short_names_raw = raw.get("SHORT_NAMES", defaults.short_names_dict())
    if not isinstance(short_names_raw, Mapping):
        errors.append(
            "SHORT_NAMES must be a dictionary of text to text; "
            "using the factory default"
        )
        short_names = list(defaults.short_names)
    else:
        short_names = []
        for key, value in short_names_raw.items():
            if isinstance(key, str) and isinstance(value, str):
                short_names.append((key, value))
            else:
                errors.append(
                    f"SHORT_NAMES entry {_show(key)}: {_show(value)} must be text to text; ignoring it"
                )

    ob_short_names_raw = raw.get(
        "OVERBRIDGE_SHORT_NAMES", defaults.overbridge_short_names_dict()
    )
    if not isinstance(ob_short_names_raw, Mapping):
        errors.append(
            "OVERBRIDGE_SHORT_NAMES must be a dictionary of text to text; "
            "using the factory default"
        )
        overbridge_short_names = list(defaults.overbridge_short_names)
    else:
        overbridge_short_names = []
        for key, value in ob_short_names_raw.items():
            if isinstance(key, str) and isinstance(value, str):
                overbridge_short_names.append((key, value))
            else:
                errors.append(
                    f"OVERBRIDGE_SHORT_NAMES entry {_show(key)}: {_show(value)} "
                    "must be text to text; ignoring it"
                )

    voices_raw = raw.get("OVERBRIDGE_VOICES", {})
    overbridge_voices: list[tuple[str, str]] = []
    if not isinstance(voices_raw, Mapping):
        errors.append(
            "OVERBRIDGE_VOICES must be a dictionary of text to text; ignoring it"
        )
    else:
        for key, value in voices_raw.items():
            if isinstance(key, str) and isinstance(value, str) and value.strip():
                # Store the trimmed text: a stray space (" T1" or "T1 ") would
                # otherwise stop the prefix ever matching a parameter name.
                overbridge_voices.append((key.strip(), value.strip()))
            else:
                errors.append(
                    f"OVERBRIDGE_VOICES entry {_show(key)}: {_show(value)} must be "
                    "non-empty text to text; ignoring it"
                )

    order_raw = raw.get("OVERBRIDGE_PARAMETER_ORDER", defaults.overbridge_parameter_order)
    if _is_sequence(order_raw) and all(isinstance(name, str) for name in order_raw):
        overbridge_parameter_order = tuple(order_raw)
    else:
        errors.append(
            "OVERBRIDGE_PARAMETER_ORDER must be a list of text; "
            "using the factory default"
        )
        overbridge_parameter_order = defaults.overbridge_parameter_order

    overbridge_modes = _validate_modes(
        raw.get("OVERBRIDGE_MODES", defaults.overbridge_modes_dict()), errors
    )
    if overbridge_modes is None:
        overbridge_modes = defaults.overbridge_modes

    return (
        E16Config(
            midi_channel=midi_channel,
            encoder_ccs=encoder_ccs,
            sections=sections,
            tag_prefix=tag_prefix,
            short_names=tuple(short_names),
            overbridge_host_track_name=overbridge_host_track_name,
            overbridge_voice_track_prefix=overbridge_voice_track_prefix,
            overbridge_voices=tuple(overbridge_voices),
            overbridge_short_names=tuple(overbridge_short_names),
            overbridge_parameter_order=overbridge_parameter_order,
            overbridge_modes=overbridge_modes,
            send_sysex_values=send_sysex_values,
            sysex_manufacturer_id=sysex_manufacturer_id,
        ),
        errors,
    )


def load_config() -> tuple[E16Config, list[str]]:
    """Validate the settings at the top of this file. Never raises.

    ``globals()`` is this module's own variables as a dict, so the constants
    above are read by name exactly as the user edited them. Any unexpected
    error falls back to the factory settings rather than stopping the script.
    """
    try:
        return validate_config(globals())
    except Exception as exc:
        return DEFAULT_CONFIG, [
            f"Could not read config.py ({exc}); using factory settings"
        ]
