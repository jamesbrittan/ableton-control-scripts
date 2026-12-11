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

# Optional Push Action CC numbers for E16 encoders 1-16 (configured in the OXI
# App on Page 1 as CC Push Actions, Press Only or Press & Release). Default is
# CC 17-32 (encoder 1 push -> CC 17, ..., encoder 16 push -> CC 32). Set to ()
# to disable encoder push track jumps.
ENCODER_PUSH_CCS: tuple[int, ...] = tuple(range(17, 33))

# Track jump targets for E16 encoder pushes (1-based encoder number -> target):
# - int (>= 1): jump to that 1-based Top-level Track (excluding group children)
# - "main": jump to the Main Track (case-insensitive)
# - any other track name (e.g. "FX Bus"): jump to the first track matching that
#   name (case-insensitive, ignoring any leading '#' track-number prefix)
ENCODER_PUSH_TARGETS: dict[int, int | str] = {
    1: 1,
    2: 2,
    3: 3,
    4: 4,
    5: 5,
    6: 6,
    7: 7,
    8: 8,
    9: 9,
    10: 10,
    11: 11,
    12: 12,
    13: 13,
    14: 14,
    15: "FX Bus",
    16: "main",
}

# Supported Encoder Section sources, named once so every module uses the same
# identifiers.
SOURCE_SELECTED_TAGGED = "selected_tagged"
SOURCE_MAIN_TAGGED = "main_tagged"
SOURCE_SELECTED_SENDS = "selected_sends"
# A frozenset is an unchangeable set: fast "is this one of these?" checks.
VALID_SECTION_SOURCES = frozenset(
    (SOURCE_SELECTED_TAGGED, SOURCE_MAIN_TAGGED, SOURCE_SELECTED_SENDS)
)

# Encoder Section layout when any normal track is selected (1-based 1-16):
# - 1-8:   Selected Track's Tagged Parameters (and Overbridge voice parameters)
# - 9-12:  Main Track encoders listed in MAIN_GLOBAL_ENCODERS (default 1-4)
# - 13-16: Selected Track's Sends A-D (blank where a return track doesn't exist)
SECTIONS = [
    {"source": SOURCE_SELECTED_TAGGED, "encoders": range(1, 9)},
    {"source": SOURCE_MAIN_TAGGED, "encoders": range(9, 13)},
    {"source": SOURCE_SELECTED_SENDS, "encoders": range(13, 17)},
]

# Encoder Section layout used when the Main Track itself is selected:
# - 1-16: all 16 encoders render Main Track's Tagged Parameters in walk order
#         (numbered tags !1-!16 pin to their encoder; unnumbered fill free slots).
MAIN_SELECTED_SECTIONS = [
    {"source": SOURCE_MAIN_TAGGED, "encoders": range(1, 17)},
]

# Which Main Track encoder slots (1-16, from MAIN_SELECTED_SECTIONS) are mirrored
# onto normal tracks' main_tagged section (encoders 9-12 by default). With the
# default (1, 2, 3, 4), Main Track's Row 1 appears on encoders 9-12 of every
# normal track; set e.g. (1, 2, 5, 6) to mirror four other Main Track slots.
MAIN_GLOBAL_ENCODERS: tuple[int, ...] = (1, 2, 3, 4)

# Track names (matched case-insensitively, ignoring any leading '#' track-number
# prefix) that use all 16 encoders for their own Tagged Parameters (no Main Track
# macros or Sends A-D), matching the Main Track's 16-encoder layout.
FULL_LAYOUT_TRACKS: tuple[str, ...] = ("FX Bus",)

# Optional track name (matched case-insensitively, ignoring any leading '#'
# track-number prefix) whose E16 controls are mirrored whenever any Return Track
# (aux send track) is selected, keeping the Return Track's own name as the OLED
# Title. Set to "" to disable mirroring.
RETURN_TRACK_MIRROR_TRACK = "FX Bus"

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
# name without the voice prefix) mapping each mode value to the parameters to
# hide when that mode is active. Keys match Live's display text for the mode
# value (case-insensitive): for Syntakt, T<n> Amp Mode is continuous rather than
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
    encoder_push_ccs: tuple[int, ...] = tuple(range(17, 33))
    encoder_push_targets: tuple[tuple[int, int | str], ...] = (
        (1, 1),
        (2, 2),
        (3, 3),
        (4, 4),
        (5, 5),
        (6, 6),
        (7, 7),
        (8, 8),
        (9, 9),
        (10, 10),
        (11, 11),
        (12, 12),
        (13, 13),
        (14, 14),
        (15, "FX Bus"),
        (16, "main"),
    )
    sections: tuple[dict[str, Any], ...] = (
        {"source": SOURCE_SELECTED_TAGGED, "encoders": tuple(range(1, 9))},
        {"source": SOURCE_MAIN_TAGGED, "encoders": tuple(range(9, 13))},
        {"source": SOURCE_SELECTED_SENDS, "encoders": tuple(range(13, 17))},
    )
    main_selected_sections: tuple[dict[str, Any], ...] = (
        {"source": SOURCE_MAIN_TAGGED, "encoders": tuple(range(1, 17))},
    )
    main_global_encoders: tuple[int, ...] = (1, 2, 3, 4)
    full_layout_tracks: tuple[str, ...] = ("FX Bus",)
    return_track_mirror_track: str = "FX Bus"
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
    overbridge_modes: tuple[
        tuple[str, tuple[tuple[str, tuple[str, ...]], ...]], ...
    ] = (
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

    def encoder_push_targets_dict(self) -> dict[int, int | str]:
        """Return the encoder push jump targets as a plain dictionary."""
        return dict(self.encoder_push_targets)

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
            mode_parameter: dict(modes)
            for mode_parameter, modes in self.overbridge_modes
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


def _validate_encoder_ccs(
    values: Any,
    *,
    setting_name: str = "ENCODER_CCS",
    allow_empty: bool = False,
) -> str | None:
    """Return an error message unless ``values`` is 16 unique CC numbers (or empty)."""
    if not _is_sequence(values):
        return f"{setting_name} must be a sequence of {NUM_ENCODERS} CC numbers"
    if allow_empty and len(values) == 0:
        return None
    if len(values) != NUM_ENCODERS:
        return (
            f"{setting_name} must contain {NUM_ENCODERS} CC numbers (got {len(values)})"
        )
    for item in values:
        if not _is_midi_value(item):
            # _show() writes the value as Python would (e.g. '5' for text
            # versus 5 for a number), safely and kept short.
            return f"{setting_name} contains invalid CC value {_show(item)} (must be 0-127)"
    # A set keeps one copy of each number, so a shorter set means a duplicate.
    if len(set(values)) != len(values):
        return f"{setting_name} contains duplicate CC numbers"
    return None


def _validate_encoder_push_targets(
    raw_targets: Any, errors: list[str]
) -> tuple[tuple[int, int | str], ...] | None:
    """Return cleaned ``ENCODER_PUSH_TARGETS`` entries, or ``None`` to use defaults."""
    if not isinstance(raw_targets, Mapping):
        errors.append(
            "ENCODER_PUSH_TARGETS must be a dictionary mapping encoder 1-16 to "
            "a track number or track name; using the factory default"
        )
        return None
    cleaned: list[tuple[int, int | str]] = []
    for encoder_num, target in raw_targets.items():
        if not (_is_plain_int(encoder_num) and 1 <= encoder_num <= NUM_ENCODERS):
            errors.append(
                f"ENCODER_PUSH_TARGETS key {_show(encoder_num)} must be an encoder "
                f"number 1-{NUM_ENCODERS}; ignoring it"
            )
            continue
        if _is_plain_int(target) and target >= 1:
            cleaned.append((encoder_num, target))
        elif isinstance(target, str) and target.strip() != "":
            cleaned.append((encoder_num, target.strip()))
        else:
            errors.append(
                f"ENCODER_PUSH_TARGETS entry {encoder_num}: {_show(target)} must be "
                "a positive track number or non-empty track name; ignoring it"
            )
    return tuple(cleaned)


def _validate_main_global_encoders(values: Any) -> str | None:
    """Return an error message unless ``values`` is up to 16 unique encoder numbers 1-16."""
    if not _is_sequence(values) or len(values) > NUM_ENCODERS:
        return f"MAIN_GLOBAL_ENCODERS must be a list of up to {NUM_ENCODERS} encoder numbers 1-{NUM_ENCODERS}"
    for item in values:
        if not (_is_plain_int(item) and 1 <= item <= NUM_ENCODERS):
            return (
                f"MAIN_GLOBAL_ENCODERS contains invalid encoder number {_show(item)} "
                f"(must be 1-{NUM_ENCODERS})"
            )
    if len(set(values)) != len(values):
        return "MAIN_GLOBAL_ENCODERS contains duplicate encoder numbers"
    return None


def _validate_sections(raw_sections: Any, setting_name: str = "SECTIONS") -> str | None:
    """Return the first problem with a section list, or ``None`` if it's valid.

    Each section needs a known ``source`` and 1-16 encoder numbers, and each
    encoder may appear in only one section. Sizes are checked before looping,
    so a mistake such as ``range(13, 10**6)`` is rejected instantly.
    """
    if not _is_sequence(raw_sections) or len(raw_sections) > NUM_ENCODERS:
        return f"{setting_name} must be a list of section definitions"

    seen_encoders: set[int] = set()
    for idx, section in enumerate(raw_sections):
        if not isinstance(section, Mapping):
            return f"{setting_name}[{idx}] must be a dictionary with 'source' and 'encoders'"
        source = section.get("source")
        # Check it's a string first: ``in`` on a frozenset hashes the value,
        # and an unhashable value such as a list would raise TypeError.
        if not (isinstance(source, str) and source in VALID_SECTION_SOURCES):
            return (
                f"{setting_name}[{idx}] has unknown source {_show(source)} "
                f"(expected one of {sorted(VALID_SECTION_SOURCES)})"
            )
        encoders = section.get("encoders")
        if not _is_sequence(encoders) or len(encoders) > NUM_ENCODERS:
            return f"{setting_name}[{idx}] 'encoders' must be a list of up to 16 numbers 1-16"
        for encoder in encoders:
            if not (_is_plain_int(encoder) and 1 <= encoder <= NUM_ENCODERS):
                return f"{setting_name}[{idx}] has invalid encoder number {_show(encoder)} (must be 1-16)"
            if encoder in seen_encoders:
                return f"Encoder {encoder} appears in more than one section"
            seen_encoders.add(encoder)
    return None


def _load_sections(
    raw: Mapping[str, Any],
    setting_name: str,
    default: tuple[dict[str, Any], ...],
    errors: list[str],
) -> tuple[dict[str, Any], ...]:
    """Validate one section-list setting, falling back to ``default`` on error."""
    raw_sections = raw.get(setting_name, default)
    section_error = _validate_sections(raw_sections, setting_name=setting_name)
    if section_error is None:
        return tuple(
            {"source": section["source"], "encoders": tuple(section["encoders"])}
            for section in raw_sections
        )
    errors.append(f"{section_error}; using the factory {setting_name}")
    return default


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

    sections = _load_sections(raw, "SECTIONS", defaults.sections, errors)
    main_selected_sections = _load_sections(
        raw, "MAIN_SELECTED_SECTIONS", defaults.main_selected_sections, errors
    )

    main_global_raw = raw.get("MAIN_GLOBAL_ENCODERS", defaults.main_global_encoders)
    main_global_error = _validate_main_global_encoders(main_global_raw)
    if main_global_error is None:
        main_global_encoders = tuple(main_global_raw)
    else:
        errors.append(f"{main_global_error}; using the factory MAIN_GLOBAL_ENCODERS")
        main_global_encoders = defaults.main_global_encoders

    full_tracks_raw = raw.get("FULL_LAYOUT_TRACKS", defaults.full_layout_tracks)
    if _is_sequence(full_tracks_raw) and all(
        isinstance(name, str) and name.strip() != "" for name in full_tracks_raw
    ):
        full_layout_tracks = tuple(name.strip() for name in full_tracks_raw)
    else:
        errors.append(
            "FULL_LAYOUT_TRACKS must be a list of non-empty track names; "
            "using the factory default"
        )
        full_layout_tracks = defaults.full_layout_tracks

    mirror_raw = raw.get(
        "RETURN_TRACK_MIRROR_TRACK", defaults.return_track_mirror_track
    )
    if isinstance(mirror_raw, str):
        return_track_mirror_track = mirror_raw.strip()
    else:
        errors.append(
            f"RETURN_TRACK_MIRROR_TRACK must be text (got {_show(mirror_raw)}); "
            "using the factory default"
        )
        return_track_mirror_track = defaults.return_track_mirror_track

    encoder_ccs_raw = raw.get("ENCODER_CCS", defaults.encoder_ccs)
    cc_error = _validate_encoder_ccs(encoder_ccs_raw)
    if cc_error is None:
        encoder_ccs = tuple(encoder_ccs_raw)
    else:
        errors.append(f"{cc_error}; using the factory ENCODER_CCS")
        encoder_ccs = defaults.encoder_ccs

    push_ccs_raw = raw.get("ENCODER_PUSH_CCS", defaults.encoder_push_ccs)
    push_cc_error = _validate_encoder_ccs(
        push_ccs_raw, setting_name="ENCODER_PUSH_CCS", allow_empty=True
    )
    if push_cc_error is None:
        encoder_push_ccs = tuple(push_ccs_raw)
    else:
        errors.append(f"{push_cc_error}; using the factory ENCODER_PUSH_CCS")
        encoder_push_ccs = defaults.encoder_push_ccs

    if set(encoder_ccs) & set(encoder_push_ccs):
        errors.append(
            "ENCODER_CCS and ENCODER_PUSH_CCS share a CC number; "
            "using the factory CC defaults"
        )
        encoder_ccs = defaults.encoder_ccs
        encoder_push_ccs = defaults.encoder_push_ccs

    encoder_push_targets = _validate_encoder_push_targets(
        raw.get("ENCODER_PUSH_TARGETS", defaults.encoder_push_targets_dict()),
        errors,
    )
    if encoder_push_targets is None:
        encoder_push_targets = defaults.encoder_push_targets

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

    order_raw = raw.get(
        "OVERBRIDGE_PARAMETER_ORDER", defaults.overbridge_parameter_order
    )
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
            encoder_push_ccs=encoder_push_ccs,
            encoder_push_targets=encoder_push_targets,
            sections=sections,
            main_selected_sections=main_selected_sections,
            main_global_encoders=main_global_encoders,
            full_layout_tracks=full_layout_tracks,
            return_track_mirror_track=return_track_mirror_track,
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
