"""Pure Overbridge Voice Track lookup for OXI_E16_Selected.

Elektron's Overbridge plug-in runs on one Live track (the Overbridge Host
Track) while each Syntakt voice has its own audio track (a Voice Track, named
with a prefix such as ``ST ``). When a Voice Track is selected, the E16 should
control that voice's parameters on the host's plug-in.

Live only lists the plug-in parameters the user has added with the plug-in's
"Configure" button, so this module just reads whichever parameters the host
plug-in shows. It matches them to a voice by name: a parameter belongs to the
voice when its name starts with the voice's parameter prefix (the voice name,
unless ``OVERBRIDGE_VOICES`` maps it to something else).

This module imports only the Python standard library and local pure modules
(never ``Live`` or ``ableton``) so it can be unit-tested with stub objects.
"""

import math
import re
from collections.abc import Mapping, Sequence
from typing import Any, NamedTuple

from .mapping import is_valid_obj, read_attr, read_items
from .tags import Tag

# ``Device.class_name`` values Live uses for VST and Audio Unit plug-ins.
PLUGIN_CLASS_NAMES = frozenset(("PluginDevice", "AuPluginDevice"))

# Characters allowed between a voice's prefix and the rest of a parameter name
# ("T1 Filter", "T1: Filter", "T1-Filter"). A letter or digit does not count,
# so the prefix "T1" never matches a parameter called "T10 Filter".
_SEPARATORS = " :-_."

# Rules that hide parameters which don't apply in the voice's current mode:
# mode parameter label -> mode name -> labels to hide. Matching ignores case.
ModeRules = Mapping[str, Mapping[str, Sequence[str]]]

# Optional leading Ableton Live track-number prefix: typing ``#`` at the start
# of a track name makes Live show the track number in the UI (for example
# ``# ST T1 Kick`` or ``4 ST T1 Kick``). Using ``[0-9]`` rather than ``\d``
# keeps matching to ASCII digits.
_TRACK_NUMBER_PREFIX_RE = re.compile(r"^(?:#|[0-9]+)[ \t._-]*")

# Parameter labels (case-folded) whose encoder press toggles the voice's Amp Mode.
AMP_MODE_TOGGLE_SOURCES = frozenset(("amp hold time", "amp sustain level"))
_AMP_MODE_LABEL = "amp mode"

# How many parameter names to list in a "nothing matched" log message.
_MAX_LISTED_NAMES = 12


def _strip_track_number_prefix(name: str) -> str:
    """Remove a leading ``#`` or Live track number (and any separator) from ``name``."""
    return _TRACK_NUMBER_PREFIX_RE.sub("", name.lstrip(), count=1)


def find_host_track(tracks: Sequence[Any], host_name: str) -> Any | None:
    """Return the first track named ``host_name`` (ignoring case and ``#``/number prefix), or ``None``."""
    wanted = host_name.strip().casefold()
    for track in tracks:
        if not is_valid_obj(track):
            continue
        name = read_attr(track, "name", "")
        if not isinstance(name, str):
            continue
        stripped = name.strip()
        if (
            stripped.casefold() == wanted
            or _strip_track_number_prefix(stripped).casefold() == wanted
        ):
            return track
    return None


def voice_name(track: Any, voice_prefix: str) -> str | None:
    """Return the voice name of a Voice Track, or ``None`` for any other track.

    A Voice Track's name starts with ``voice_prefix`` (for example ``"ST "``,
    including the space), optionally preceded by Live's ``#`` track-number
    prefix, and has something after it: ``"ST T1 Kick"``, ``"# ST T1 Kick"``
    and ``"4 ST T1 Kick"`` all yield ``"T1 Kick"``.
    """
    if not is_valid_obj(track) or not voice_prefix:
        return None
    name = read_attr(track, "name", "")
    if not isinstance(name, str):
        return None
    if not name.startswith(voice_prefix):
        name = _strip_track_number_prefix(name)
        if not name.startswith(voice_prefix):
            return None
    voice = name[len(voice_prefix) :].strip()
    return voice or None


def parameter_prefix(voice: str, voices: Mapping[str, str]) -> str:
    """Return the parameter-name prefix for ``voice`` (case-insensitive lookup).

    ``voices`` is the ``OVERBRIDGE_VOICES`` table. A voice that isn't in it
    uses its own name as the prefix.
    """
    wanted = voice.casefold()
    for key, prefix in voices.items():
        if key.casefold() == wanted:
            return prefix
    return voice


def host_plugin_parameters(host_track: Any) -> list[Any]:
    """Return the configured parameters of every plug-in on the host track.

    On a Live plug-in device ``parameters[0]`` is always Device On, so it is
    skipped. Only devices whose ``class_name`` marks a VST or Audio Unit are
    read.
    """
    parameters: list[Any] = []
    for device in read_items(host_track, "devices"):
        if not is_valid_obj(device):
            continue
        if read_attr(device, "class_name", "") not in PLUGIN_CLASS_NAMES:
            continue
        parameters.extend(read_items(device, "parameters")[1:])
    return parameters


def _strip_prefix(name: str, prefix: str) -> str | None:
    """Return ``name`` without ``prefix`` and its separator, or ``None`` if no match."""
    if not prefix or not name.casefold().startswith(prefix.casefold()):
        return None
    remainder = name[len(prefix) :]
    if remainder and remainder[0] not in _SEPARATORS:
        return None
    remainder = remainder.lstrip(_SEPARATORS).strip()
    return remainder or None


class VoiceMapping(NamedTuple):
    """What ``collect_voice_candidates`` found for the Selected Track.

    Attributes:
        candidates: ``(parameter, Tag)`` pairs to map, in configured order.
        problems: messages for the log.
        mode_parameters: the voice's mode parameters (such as ``T1 Amp Mode``).
            They are never mapped, but the watcher listens to their value so
            the encoders re-map when the mode changes.
    """

    candidates: list[tuple[Any, Tag]]
    problems: list[str]
    mode_parameters: list[Any]


def read_mode_name(parameter: Any) -> str | None:
    """Return the current setting of a mode parameter as text, or ``None``.

    For a quantised parameter Live lists setting names in ``value_items``
    indexed by ``value``. For a continuous plug-in parameter (such as
    Overbridge's ``Amp Mode``, where reading ``value_items`` raises
    ``RuntimeError``), fall back to ``str_for_value(value)`` (e.g. ``"0.00"``
    or ``"1.00"``).
    """
    value = read_attr(parameter, "value")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if read_attr(parameter, "is_quantized", True):
        items = read_items(parameter, "value_items")
        index = int(round(value))
        if 0 <= index < len(items) and isinstance(items[index], str):
            return items[index]
    str_for_value = read_attr(parameter, "str_for_value")
    if callable(str_for_value):
        try:
            text = str_for_value(value)
        except Exception:
            return None
        return text if isinstance(text, str) else None
    return None


def _apply_mode_rules(
    labelled: list[tuple[Any, str]], mode_rules: ModeRules, track_name: str
) -> tuple[list[tuple[Any, str]], list[Any], list[str]]:
    """Remove mode parameters and the parameters hidden by their current mode.

    Returns ``(kept, mode_parameters, problems)``.
    """
    problems: list[str] = []
    mode_parameters: list[Any] = []
    hidden: set[str] = set()
    mode_labels = {label.casefold(): rules for label, rules in mode_rules.items()}

    kept: list[tuple[Any, str]] = []
    for parameter, label in labelled:
        rules = mode_labels.get(label.casefold())
        if rules is None:
            kept.append((parameter, label))
            continue
        mode_parameters.append(parameter)
        mode = read_mode_name(parameter)
        if mode is None:
            problems.append(
                f"Could not read the setting of '{label}' for Voice Track "
                f"'{track_name}'; showing every parameter"
            )
            continue
        matched = False
        for rule_mode, names in rules.items():
            if rule_mode.casefold() == mode.casefold():
                matched = True
                hidden.update(name.casefold() for name in names)
        if not matched:
            problems.append(
                f"'{label}' is set to '{mode}', which OVERBRIDGE_MODES has no rule "
                f"for (it has {', '.join(repr(m) for m in rules)}); "
                "showing every parameter"
            )

    kept = [(p, label) for p, label in kept if label.casefold() not in hidden]
    return kept, mode_parameters, problems


def _sort_by_order(
    labelled: list[tuple[Any, str]], parameter_order: Sequence[str]
) -> list[tuple[Any, str]]:
    """Put parameters in the order of ``parameter_order`` (ignoring case).

    Live lists plug-in parameters in no useful order, so the order is ours to
    choose. Parameters not in the list keep Live's order, after the listed ones.
    ``sorted`` is stable: equal keys keep their original order.
    """
    position = {name.casefold(): i for i, name in enumerate(parameter_order)}
    return sorted(
        labelled, key=lambda item: position.get(item[1].casefold(), len(position))
    )


def collect_voice_candidates(
    selected_track: Any,
    host_track: Any | None,
    voice_prefix: str,
    voices: Mapping[str, str],
    mode_rules: ModeRules | None = None,
    parameter_order: Sequence[str] = (),
) -> VoiceMapping:
    """Collect the Selected Track's Overbridge parameters as unnumbered Tags.

    Args:
        selected_track: Live's current Selected Track.
        host_track: The Overbridge Host Track, or ``None`` when there isn't one.
        voice_prefix: Track-name prefix that marks a Voice Track.
        voices: The ``OVERBRIDGE_VOICES`` table (voice name -> parameter prefix).
        mode_rules: The ``OVERBRIDGE_MODES`` table, used to hide parameters
            that don't apply in a voice's current mode (for example Amp Hold
            Time in ADSR mode).
        parameter_order: The ``OVERBRIDGE_PARAMETER_ORDER`` list: parameter
            names (without the voice prefix) in the order they should take
            encoders.

    Returns:
        A :class:`VoiceMapping`. Its candidates are in the plug-in's configured
        order, each Tag named by the parameter name minus the voice prefix.
        Everything is empty when the Selected Track isn't a Voice Track.
    """
    voice = voice_name(selected_track, voice_prefix)
    if voice is None:
        return VoiceMapping([], [], [])

    track_name = read_attr(selected_track, "name", "")
    if not is_valid_obj(host_track):
        return VoiceMapping(
            [],
            [
                f"Voice Track '{track_name}' selected but no Overbridge Host Track "
                "was found"
            ],
            [],
        )

    prefix = parameter_prefix(voice, voices)
    # The first word of the voice name is a second chance, so "ST T1 Kick"
    # finds "T1 Filter Frequency" without needing an OVERBRIDGE_VOICES entry.
    prefixes = [prefix]
    first_word = voice.split()[0]
    if first_word != voice and prefix == voice:
        prefixes.append(first_word)

    parameters: list[tuple[Any, str]] = []
    for parameter in host_plugin_parameters(host_track):
        if not is_valid_obj(parameter):
            continue
        name = read_attr(parameter, "name", "")
        if isinstance(name, str):
            parameters.append((parameter, name))
    available = [name for _, name in parameters]

    for candidate_prefix in prefixes:
        labelled: list[tuple[Any, str]] = []
        for parameter, name in parameters:
            label = _strip_prefix(name, candidate_prefix)
            if label is not None:
                labelled.append((parameter, label))
        if labelled:
            kept, mode_parameters, problems = _apply_mode_rules(
                labelled, mode_rules or {}, track_name
            )
            kept = _sort_by_order(kept, parameter_order)
            return VoiceMapping(
                [(p, Tag(number=None, name=label)) for p, label in kept],
                problems,
                mode_parameters,
            )

    listed = ", ".join(repr(name) for name in available[:_MAX_LISTED_NAMES])
    if len(available) > _MAX_LISTED_NAMES:
        listed += ", ..."
    detail = (
        f"the host plug-in lists: {listed}"
        if available
        else "the host has no configured plug-in parameters (use the plug-in's "
        "Configure button)"
    )
    return VoiceMapping(
        [],
        [
            f"No Overbridge parameters start with '{prefix}' for Voice Track "
            f"'{track_name}'; {detail}"
        ],
        [],
    )


def _is_finite_number(value: Any) -> bool:
    """Return True for a finite int or float (excluding bools, NaN and inf)."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _find_amp_mode_parameter(mode_parameters: Sequence[Any]) -> Any | None:
    """Return the first valid ``Amp Mode`` parameter in ``mode_parameters``."""
    for param in mode_parameters:
        if not is_valid_obj(param):
            continue
        name = read_attr(param, "name", "")
        if not isinstance(name, str):
            continue
        lowered = name.strip().casefold()
        if lowered == _AMP_MODE_LABEL:
            return param
        if lowered.endswith(_AMP_MODE_LABEL):
            before = lowered[: -len(_AMP_MODE_LABEL)]
            if before and before[-1] in _SEPARATORS:
                return param
    return None


def toggle_amp_mode_for_encoder(
    encoder_num: int,
    source_names: Mapping[int, str],
    mode_parameters: Sequence[Any],
) -> tuple[bool, str | None]:
    """Toggle the Voice Track's Amp Mode when ``Hold`` or ``Sust`` is pressed.

    Args:
        encoder_num: 1-based E16 encoder number (1-16) that was pressed.
        source_names: Current ``MappingPlan.source_names`` (1-based encoder ->
            raw parameter name without voice prefix).
        mode_parameters: The Selected Voice Track's Overbridge mode parameters.

    Returns:
        ``(toggled, problem)``. Returns ``(False, None)`` silently when the
        pressed encoder is not mapped to ``Amp Hold Time`` or
        ``Amp Sustain Level``. Never raises.
    """
    source_name = source_names.get(encoder_num, "")
    if not isinstance(source_name, str):
        return False, None
    if source_name.strip().casefold() not in AMP_MODE_TOGGLE_SOURCES:
        return False, None

    param = _find_amp_mode_parameter(mode_parameters)
    if param is None:
        return (
            False,
            "Cannot toggle Amp Mode: no 'Amp Mode' parameter is exposed for "
            "the selected Voice Track",
        )

    param_name = read_attr(param, "name", "Amp Mode")
    if not read_attr(param, "is_enabled", True):
        return False, f"Cannot toggle '{param_name}': parameter is disabled"

    value = read_attr(param, "value")
    param_min = read_attr(param, "min", 0.0)
    param_max = read_attr(param, "max", 1.0)
    if not (
        _is_finite_number(value)
        and _is_finite_number(param_min)
        and _is_finite_number(param_max)
        and param_max > param_min
    ):
        return False, f"Cannot toggle '{param_name}': unreadable parameter range"

    # Toggle across the midpoint so both continuous (0.0..1.0) and 2-state
    # quantised parameters flip cleanly between their two ends.
    midpoint = (param_min + param_max) / 2.0
    target = param_max if value < midpoint else param_min
    try:
        param.value = target
    except Exception as exc:  # Never raise into Live.
        return False, f"Could not toggle '{param_name}': {exc}"
    return True, None
