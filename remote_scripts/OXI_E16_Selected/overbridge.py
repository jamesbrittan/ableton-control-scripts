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

from collections.abc import Mapping, Sequence
from typing import Any

from .mapping import is_valid_obj, read_attr, read_items
from .tags import Tag

# ``Device.class_name`` values Live uses for VST and Audio Unit plug-ins.
PLUGIN_CLASS_NAMES = frozenset(("PluginDevice", "AuPluginDevice"))

# Characters allowed between a voice's prefix and the rest of a parameter name
# ("T1 Filter", "T1: Filter", "T1-Filter"). A letter or digit does not count,
# so the prefix "T1" never matches a parameter called "T10 Filter".
_SEPARATORS = " :-_."

# How many parameter names to list in a "nothing matched" log message.
_MAX_LISTED_NAMES = 12


def find_host_track(tracks: Sequence[Any], host_name: str) -> Any | None:
    """Return the first track named ``host_name`` (ignoring case), or ``None``."""
    wanted = host_name.strip().casefold()
    for track in tracks:
        if not is_valid_obj(track):
            continue
        name = read_attr(track, "name", "")
        if isinstance(name, str) and name.strip().casefold() == wanted:
            return track
    return None


def voice_name(track: Any, voice_prefix: str) -> str | None:
    """Return the voice name of a Voice Track, or ``None`` for any other track.

    A Voice Track's name starts with ``voice_prefix`` (for example ``"ST "``,
    including the space) and has something after it: ``"ST Kick"`` is voice
    ``"Kick"``.
    """
    if not is_valid_obj(track) or not voice_prefix:
        return None
    name = read_attr(track, "name", "")
    if not isinstance(name, str) or not name.startswith(voice_prefix):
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


def collect_voice_candidates(
    selected_track: Any,
    host_track: Any | None,
    voice_prefix: str,
    voices: Mapping[str, str],
) -> tuple[list[tuple[Any, Tag]], list[str]]:
    """Collect the Selected Track's Overbridge parameters as unnumbered Tags.

    Args:
        selected_track: Live's current Selected Track.
        host_track: The Overbridge Host Track, or ``None`` when there isn't one.
        voice_prefix: Track-name prefix that marks a Voice Track.
        voices: The ``OVERBRIDGE_VOICES`` table (voice name -> parameter prefix).

    Returns:
        ``(candidates, problems)``. ``candidates`` holds ``(parameter, Tag)``
        pairs in the plug-in's configured order, each Tag named by the
        parameter name minus the voice prefix. ``problems`` holds messages for
        the log; both are empty when the Selected Track isn't a Voice Track.
    """
    voice = voice_name(selected_track, voice_prefix)
    if voice is None:
        return [], []

    track_name = read_attr(selected_track, "name", "")
    if not is_valid_obj(host_track):
        return [], [
            f"Voice Track '{track_name}' selected but no Overbridge Host Track was found"
        ]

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
        candidates: list[tuple[Any, Tag]] = []
        for parameter, name in parameters:
            label = _strip_prefix(name, candidate_prefix)
            if label is not None:
                candidates.append((parameter, Tag(number=None, name=label)))
        if candidates:
            return candidates, []

    listed = ", ".join(repr(name) for name in available[:_MAX_LISTED_NAMES])
    if len(available) > _MAX_LISTED_NAMES:
        listed += ", ..."
    detail = (
        f"the host plug-in lists: {listed}"
        if available
        else "the host has no configured plug-in parameters (use the plug-in's "
        "Configure button)"
    )
    return [], [
        f"No Overbridge parameters start with '{prefix}' for Voice Track "
        f"'{track_name}'; {detail}"
    ]
