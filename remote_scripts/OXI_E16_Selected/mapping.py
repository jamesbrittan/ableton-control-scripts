"""Pure track walking and Encoder Section mapping for OXI_E16_Selected.

Walks the Selected Track and Main Track to collect Tagged Parameters in Live's
device/Rack/chain order, maps them onto Encoder Sections via ``tags.py``, adds
Selected Track Sends A-D, and binds or blanks the 16 encoder elements.

This module intentionally imports only the Python standard library and local
pure modules (never ``Live`` or ``ableton``) so it can be unit-tested with
lightweight stub tracks, devices, parameters and encoders outside Live.
"""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .config import NUM_ENCODERS, SOURCE_SELECTED_SENDS
from .tags import Tag, assign_sections, parse_tag


def _is_valid_obj(obj: Any) -> bool:
    """Return True when a Live (or stub) object exists and is still alive.

    In Live's Boost.Python API, a deleted object is not ``None`` by identity
    (``is not None``) yet compares equal to ``None`` (``obj == None``).
    Checking ``obj != None`` matches ``ableton.v2.base.liveobj_valid``.
    """
    return obj != None  # noqa: E711


def _is_plain_int(value: Any) -> bool:
    """Return True for an int that is not a bool (bool subclasses int in Python)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _visible_rack_macros(rack: Any) -> Sequence[Any]:
    """Return the visible macro parameters of a Live Rack device.

    On a Live Rack, ``device.parameters[0]`` is always Device On and macros
    start at index 1. ``RackDevice.visible_macro_count`` (confirmed in Live 12)
    tells us how many macros are currently visible so hidden macros and trailing
    parameters such as Chain Selector are ignored.
    """
    parameters = tuple(getattr(rack, "parameters", ()) or ())
    if len(parameters) <= 1:
        return ()

    visible_count = getattr(rack, "visible_macro_count", None)
    if _is_plain_int(visible_count) and visible_count >= 0:
        return parameters[1 : 1 + visible_count]
    return parameters[1:]


def _walk_devices(devices: Sequence[Any], prefix: str) -> Iterator[tuple[Any, Tag]]:
    """Yield ``(parameter, Tag)`` pairs in Rack walk order.

    Walk order for each device list:
    1. devices in order;
    2. for each Rack (``can_have_chains``), its own visible macros in order;
    3. then each chain in order, recursing into that chain's devices.
    """
    for device in devices:
        if not _is_valid_obj(device) or not getattr(device, "can_have_chains", False):
            continue

        for param in _visible_rack_macros(device):
            if not _is_valid_obj(param):
                continue
            tag = parse_tag(getattr(param, "name", "") or "", prefix)
            if tag is not None:
                yield (param, tag)

        chains = getattr(device, "chains", ()) or ()
        for chain in chains:
            if not _is_valid_obj(chain):
                continue
            chain_devices = getattr(chain, "devices", ()) or ()
            # Forward every yielded candidate from the nested chain devices.
            yield from _walk_devices(chain_devices, prefix)


def collect_tagged_candidates(track: Any, prefix: str) -> list[tuple[Any, Tag]]:
    """Collect ``(parameter, Tag)`` candidates from all Racks on ``track``."""
    if not _is_valid_obj(track):
        return []
    devices = getattr(track, "devices", ()) or ()
    return list(_walk_devices(devices, prefix))


def _collect_send_encoders(sections: Sequence[Mapping[str, Any]]) -> list[int]:
    """Return sorted unique 1-based encoder numbers for ``selected_sends``."""
    encoders: set[int] = set()
    for section in sections:
        if section.get("source") == SOURCE_SELECTED_SENDS:
            encoders.update(int(enc) for enc in section.get("encoders", ()))
    return sorted(encoders)


@dataclass(frozen=True)
class MappingPlan:
    """Resolved parameter assignments for E16 encoders 1-16 on one refresh."""

    parameters: Mapping[int, Any]
    warnings: tuple[str, ...]


def build_encoder_plan(
    sections: Sequence[Mapping[str, Any]],
    selected_track: Any,
    main_track: Any,
    tag_prefix: str,
) -> MappingPlan:
    """Resolve which Live parameter each E16 encoder (1-16) should control.

    Args:
        sections: Validated Encoder Section definitions from ``config.py``.
        selected_track: Live's current ``song.view.selected_track`` (or None).
        main_track: Live's ``song.master_track`` (or None).
        tag_prefix: Prefix identifying Tagged Parameters (default ``"!"``).

    Returns:
        A :class:`MappingPlan` mapping assigned 1-based encoder numbers to
        their target parameter, plus any warnings from ``assign_sections``.
    """
    # Use ``==`` rather than ``is`` because Live's Boost.Python API can return
    # distinct Python wrapper objects referring to the same underlying Track.
    selected_is_main = (
        _is_valid_obj(selected_track)
        and _is_valid_obj(main_track)
        and selected_track == main_track
    )

    selected_candidates = (
        []
        if selected_is_main
        else collect_tagged_candidates(selected_track, tag_prefix)
    )
    main_candidates = collect_tagged_candidates(main_track, tag_prefix)

    assignments, warnings = assign_sections(
        sections=sections,
        selected_candidates=selected_candidates,
        main_candidates=main_candidates,
        selected_is_main=selected_is_main,
    )

    parameters: dict[int, Any] = dict(assignments)

    # Map Sends A-D on the Selected Track (the Main Track has no sends).
    if _is_valid_obj(selected_track) and not selected_is_main:
        mixer_device = getattr(selected_track, "mixer_device", None)
        sends = (
            tuple(getattr(mixer_device, "sends", ()) or ())
            if _is_valid_obj(mixer_device)
            else ()
        )
        for send_idx, encoder_num in enumerate(_collect_send_encoders(sections)):
            if send_idx < len(sends) and _is_valid_obj(sends[send_idx]):
                parameters[encoder_num] = sends[send_idx]

    return MappingPlan(parameters=parameters, warnings=tuple(warnings))


def apply_encoder_plan(
    encoders: Mapping[int, Any],
    plan: MappingPlan,
) -> None:
    """Connect mapped encoders to their parameters and blank every other encoder.

    Unmapped encoders have their parameter released and are sent CC value 0 so
    their E16 LED ring reads zero.
    """
    for encoder_num in range(1, NUM_ENCODERS + 1):
        encoder = encoders.get(encoder_num)
        if encoder is None:
            continue

        parameter = plan.parameters.get(encoder_num)
        if _is_valid_obj(parameter):
            encoder.connect_to(parameter)
        else:
            encoder.release_parameter()
            # force=True ensures CC 0 is sent even when the encoder is not
            # forwarded and regardless of its send cache (see ADR 0002).
            encoder.send_value(0, force=True)
