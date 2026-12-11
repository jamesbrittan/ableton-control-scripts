"""Pure track walking and Encoder Section mapping for OXI_E16_Selected.

Walks the Selected Track and Main Track to collect Tagged Parameters in Live's
device/Rack/chain order, maps them onto Encoder Sections via ``tags.py``, adds
Selected Track Sends A-D, resolves encoder push track-jump targets, and binds
or blanks the 16 encoder elements.

This module intentionally imports only the Python standard library and local
pure modules (never ``Live`` or ``ableton``) so it can be unit-tested with
lightweight stub tracks, devices, parameters and encoders outside Live.
"""

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .config import NUM_ENCODERS, SOURCE_SELECTED_SENDS, SOURCE_SELECTED_TAGGED
from .tags import Tag, assign_sections, parse_tag

# Optional leading Ableton Live track-number prefix: typing ``#`` at the start
# of a track name makes Live show the track number in the UI (for example
# ``# FX Bus``, ``# Overbridge``, or ``4 ST T1 Kick``). Using ``[0-9]`` rather
# than ``\d`` keeps matching to ASCII digits.
_TRACK_NUMBER_PREFIX_RE = re.compile(r"^(?:#|[0-9]+)[ \t._-]*")

# Special target name in ENCODER_PUSH_TARGETS selecting Live's Main Track.
TARGET_MAIN = "main"

# Full 16-encoder Selected Track layout used for tracks listed in
# ``FULL_LAYOUT_TRACKS`` (for example ``"FX Bus"``).
_FULL_SELECTED_SECTIONS: tuple[dict[str, Any], ...] = (
    {"source": SOURCE_SELECTED_TAGGED, "encoders": tuple(range(1, NUM_ENCODERS + 1))},
)


def strip_track_number_prefix(name: str) -> str:
    """Remove a leading ``#`` or Live track number (and any separator) from ``name``."""
    return _TRACK_NUMBER_PREFIX_RE.sub("", name.lstrip(), count=1)


def matches_track_name(track_name: str, wanted: str) -> bool:
    """Return True when ``track_name`` matches ``wanted``, ignoring case and ``#``/number prefix."""
    target = wanted.strip().casefold()
    if not target:
        return False
    stripped = track_name.strip()
    return (
        stripped.casefold() == target
        or strip_track_number_prefix(stripped).casefold() == target
    )


def is_valid_obj(obj: Any) -> bool:
    """Return True when a Live (or stub) object exists and is still alive.

    Mirrors ``ableton.v2.base.liveobj_valid`` (``return obj != None`` in
    ``ableton/v2/base/live_api_utils.py``, decompiled Live 12 scripts): a
    deleted Live object is still a Python object but compares equal to None.
    """
    try:
        return obj != None  # noqa: E711 (deliberate: see docstring)
    except Exception:
        return False


def read_attr(obj: Any, attribute: str, default: Any = None) -> Any:
    """Read ``obj.attribute``, returning ``default`` if it's missing or unreadable.

    Live raises (not just AttributeError) when reading from an object that was
    deleted mid-refresh, so one bad object is skipped instead of stopping the
    whole refresh.
    """
    try:
        value = getattr(obj, attribute, default)
    except Exception:
        return default
    # Live returns None for some empty lists; treat that as the default too.
    return default if value is None else value


def read_items(obj: Any, attribute: str) -> tuple[Any, ...]:
    """Read a list-like attribute (devices, chains, parameters, sends) as a tuple.

    Returns ``()`` if reading *or looping over* it fails, so one bad object
    is skipped instead of stopping the whole refresh.
    """
    try:
        return tuple(getattr(obj, attribute, None) or ())
    except Exception:
        return ()


def find_track_by_name(tracks: Sequence[Any], wanted: str) -> Any | None:
    """Return the first track matching ``wanted`` (ignoring case and ``#``/number prefix), or ``None``."""
    if not wanted or not wanted.strip():
        return None
    for track in tracks:
        if not is_valid_obj(track):
            continue
        name = read_attr(track, "name", "")
        if isinstance(name, str) and matches_track_name(name, wanted):
            return track
    return None


def _is_return_track(track: Any, return_tracks: Sequence[Any]) -> bool:
    """Return True when ``track`` is one of Live's ``return_tracks``."""
    if not is_valid_obj(track):
        return False
    # Use ``==`` rather than ``is`` because Live's Boost.Python API can return
    # distinct Python wrapper objects referring to the same underlying Track.
    return any(is_valid_obj(ret) and track == ret for ret in return_tracks)


def resolve_return_mirror_track(
    selected_track: Any,
    return_tracks: Sequence[Any],
    tracks: Sequence[Any],
    mirror_track_name: str,
) -> Any | None:
    """Return the track to mirror when a Return Track is selected, or ``None``.

    When ``selected_track`` is one of Live's ``return_tracks`` and
    ``mirror_track_name`` names a track in ``tracks`` (for example ``"FX Bus"``),
    returns that track so the E16 shows its exact controls while keeping the
    Return Track's own name as the OLED Title.
    """
    if not mirror_track_name or not _is_return_track(selected_track, return_tracks):
        return None
    return find_track_by_name(tracks, mirror_track_name)


def _is_plain_int(value: Any) -> bool:
    """Return True for an int that is not a bool (bool subclasses int in Python)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _is_top_level_track(track: Any) -> bool:
    """Return True when ``track`` is valid and not a child track inside a Group."""
    if not is_valid_obj(track):
        return False
    try:
        return not bool(getattr(track, "is_grouped", False))
    except Exception:
        return False


def resolve_push_target_track(
    target: int | str | None,
    tracks: Sequence[Any],
    main_track: Any,
) -> Any | None:
    """Resolve an ``ENCODER_PUSH_TARGETS`` entry to a Live Track, or ``None``.

    - Positive int ``n``: the ``n``-th (1-based) Top-level Track in ``tracks``
      (excluding group children, matching MX12 Column order).
    - ``"main"`` (case-insensitive): ``main_track``.
    - Any other non-empty text (for example ``"FX Bus"``): first track in
      ``tracks`` matching that name (case-insensitive, ignoring ``#``/number
      prefix).
    """
    if target is None:
        return None
    if isinstance(target, str):
        cleaned = target.strip()
        if not cleaned:
            return None
        if cleaned.casefold() == TARGET_MAIN:
            return main_track if is_valid_obj(main_track) else None
        return find_track_by_name(tracks, cleaned)
    if _is_plain_int(target) and target >= 1:
        top_level = [track for track in tracks if _is_top_level_track(track)]
        index = target - 1
        return top_level[index] if index < len(top_level) else None
    return None


def visible_rack_macros(rack: Any) -> Sequence[Any]:
    """Return the visible macro parameters of a Live Rack device.

    On a Live Rack, ``device.parameters[0]`` is always Device On and macros
    start at index 1. ``RackDevice.visible_macro_count`` (confirmed in Live 12)
    tells us how many macros are currently visible so hidden macros and trailing
    parameters such as Chain Selector are ignored.
    """
    parameters = read_items(rack, "parameters")
    if len(parameters) <= 1:
        return ()

    visible_count = read_attr(rack, "visible_macro_count")
    if _is_plain_int(visible_count) and visible_count >= 0:
        # Slice from index 1 (skipping Device On) up to, not including,
        # 1 + visible_count: exactly the visible macros.
        return parameters[1 : 1 + visible_count]
    return parameters[1:]


def iter_racks(devices: Sequence[Any]) -> Iterator[Any]:
    """Yield every Rack in ``devices`` (including nested Racks) in walk order.

    Walk order for each device list:
    1. devices in order;
    2. for each Rack (``can_have_chains``), yield the Rack itself first;
    3. then each chain in order, recursing into that chain's devices.
    """
    for device in devices:
        if not is_valid_obj(device) or not read_attr(device, "can_have_chains", False):
            continue

        yield device

        for chain in read_items(device, "chains"):
            if not is_valid_obj(chain):
                continue
            # ``yield from`` passes on every nested Rack the recursive walk yields.
            yield from iter_racks(read_items(chain, "devices"))


def _walk_devices(devices: Sequence[Any], prefix: str) -> Iterator[tuple[Any, Tag]]:
    """Yield ``(parameter, Tag)`` pairs in Rack walk order."""
    for rack in iter_racks(devices):
        for param in visible_rack_macros(rack):
            if not is_valid_obj(param):
                continue
            name = read_attr(param, "name", "")
            tag = parse_tag(name, prefix) if isinstance(name, str) else None
            if tag is not None:
                yield (param, tag)


def collect_tagged_candidates(track: Any, prefix: str) -> list[tuple[Any, Tag]]:
    """Collect ``(parameter, Tag)`` candidates from all Racks on ``track``."""
    if not is_valid_obj(track):
        return []
    return list(_walk_devices(read_items(track, "devices"), prefix))


def _collect_send_encoders(sections: Sequence[Mapping[str, Any]]) -> list[int]:
    """Return sorted unique 1-based encoder numbers for ``selected_sends``."""
    encoders: set[int] = set()
    for section in sections:
        if section.get("source") == SOURCE_SELECTED_SENDS:
            encoders.update(section.get("encoders", ()))
    return sorted(encoders)


def _is_full_layout_track(track: Any, full_layout_tracks: Sequence[str]) -> bool:
    """Return True if ``track``'s name matches any entry in ``full_layout_tracks``."""
    if not is_valid_obj(track) or not full_layout_tracks:
        return False
    name = read_attr(track, "name", "")
    if not isinstance(name, str):
        return False
    return any(matches_track_name(name, wanted) for wanted in full_layout_tracks)


@dataclass(frozen=True)
class MappingPlan:
    """Resolved parameter assignments for E16 encoders 1-16 on one refresh.

    Attributes:
        parameters: 1-based encoder number -> Live parameter object.
        warnings: Human-readable warnings from ``assign_sections``.
        source_names: 1-based encoder number -> raw text before Label
            abbreviation (``tag_name`` for Tagged Parameters, return track name
            for send encoders).
        selected_is_main: True when the Selected Track is the Main Track.
        overbridge_encoders: 1-based numbers of the encoders mapped from
            ``extra_selected_candidates`` (Overbridge parameters), so their
            Labels can use the Overbridge Short-name Table.
    """

    parameters: Mapping[int, Any]
    warnings: tuple[str, ...]
    # field(default_factory=dict) creates a fresh empty dict per instance
    # (Python dataclasses forbid mutable defaults like ``= {}``).
    source_names: Mapping[int, str] = field(default_factory=dict)
    selected_is_main: bool = False
    overbridge_encoders: frozenset[int] = frozenset()


def build_encoder_plan(
    sections: Sequence[Mapping[str, Any]],
    selected_track: Any,
    main_track: Any,
    tag_prefix: str,
    return_tracks: Sequence[Any] = (),
    extra_selected_candidates: Sequence[tuple[Any, Tag]] = (),
    main_selected_sections: Sequence[Mapping[str, Any]] | None = None,
    full_layout_tracks: Sequence[str] = (),
    main_global_encoders: Sequence[int] | None = None,
) -> MappingPlan:
    """Resolve which Live parameter each E16 encoder (1-16) should control.

    Args:
        sections: Validated Encoder Section definitions from ``config.py`` used
            when a normal track is selected.
        selected_track: Live's current ``song.view.selected_track`` (or the
            mirrored track when a Return Track mirrors ``FX Bus``).
        main_track: Live's ``song.master_track`` (or None).
        tag_prefix: Prefix identifying Tagged Parameters (default ``"!"``).
        return_tracks: Live's ``song.return_tracks`` sequence, used to supply
            raw return track names for send encoder Labels.
        extra_selected_candidates: ``(parameter, Tag)`` pairs from outside the
            Selected Track's Racks (the Overbridge parameters of a Voice
            Track). They go after the Rack Tagged Parameters, so they only
            fill encoders those leave free.
        main_selected_sections: Optional Encoder Section definitions used when
            the Main Track itself is selected (for example all 16 encoders for
            ``main_tagged``). Falls back to ``sections`` when omitted.
        full_layout_tracks: Track names (matched case-insensitively, ignoring
            any leading ``#`` track-number prefix) that use all 16 encoders for
            their own Tagged Parameters instead of ``sections``.
        main_global_encoders: Optional sequence of Main Track encoder numbers
            (from ``main_selected_sections``) to mirror onto normal tracks'
            ``main_tagged`` section (for example ``(1, 2, 3, 4)`` -> 9-12).

    Returns:
        A :class:`MappingPlan` mapping assigned 1-based encoder numbers to
        their target parameter and raw source name, plus any warnings from
        ``assign_sections``.
    """
    # Use ``==`` rather than ``is`` because Live's Boost.Python API can return
    # distinct Python wrapper objects referring to the same underlying Track.
    selected_is_main = (
        is_valid_obj(selected_track)
        and is_valid_obj(main_track)
        and selected_track == main_track
    )
    active_sections = (
        _FULL_SELECTED_SECTIONS
        if not selected_is_main
        and _is_full_layout_track(selected_track, full_layout_tracks)
        else sections
    )

    selected_candidates = (
        []
        if selected_is_main
        else collect_tagged_candidates(selected_track, tag_prefix)
    )
    main_candidates = collect_tagged_candidates(main_track, tag_prefix)

    # Carry (param, tag.name) as each candidate's key so assign_sections
    # preserves both the target parameter and its parsed tag_name together.
    assignments, warnings = assign_sections(
        sections=active_sections,
        selected_candidates=[
            ((param, tag.name), tag) for param, tag in selected_candidates
        ],
        main_candidates=[((param, tag.name), tag) for param, tag in main_candidates],
        selected_is_main=selected_is_main,
        tag_prefix=tag_prefix,
        selected_extra_candidates=[
            ((param, tag.name), tag) for param, tag in extra_selected_candidates
        ],
        main_selected_sections=main_selected_sections,
        main_global_encoders=main_global_encoders,
    )

    parameters: dict[int, Any] = {}
    source_names: dict[int, str] = {}
    overbridge_encoders: set[int] = set()
    # Compare with ``==`` (not ``is``): see the Boost.Python note above.
    extra_parameters = [param for param, _ in extra_selected_candidates]
    for encoder_num, assigned in assignments.items():
        param, tag_name = assigned
        parameters[encoder_num] = param
        source_names[encoder_num] = tag_name
        if not selected_is_main and any(param == extra for extra in extra_parameters):
            overbridge_encoders.add(encoder_num)

    # Map Sends A-D on the Selected Track (the Main Track has no sends, and
    # full-layout tracks have no selected_sends section).
    if is_valid_obj(selected_track) and not selected_is_main:
        mixer_device = read_attr(selected_track, "mixer_device")
        sends = read_items(mixer_device, "sends") if is_valid_obj(mixer_device) else ()
        for send_idx, encoder_num in enumerate(_collect_send_encoders(active_sections)):
            if send_idx < len(sends) and is_valid_obj(sends[send_idx]):
                parameters[encoder_num] = sends[send_idx]
                if send_idx < len(return_tracks) and is_valid_obj(
                    return_tracks[send_idx]
                ):
                    return_name = read_attr(return_tracks[send_idx], "name", "")
                    source_names[encoder_num] = (
                        return_name if isinstance(return_name, str) else ""
                    )

    return MappingPlan(
        parameters=parameters,
        warnings=tuple(warnings),
        source_names=source_names,
        selected_is_main=selected_is_main,
        overbridge_encoders=frozenset(overbridge_encoders),
    )


def apply_encoder_plan(
    encoders: Mapping[int, Any],
    plan: MappingPlan,
) -> list[str]:
    """Connect mapped encoders to their parameters and blank every other encoder.

    Unmapped encoders have their parameter released and are sent CC value 0 so
    their E16 LED ring reads zero. An encoder that fails is blanked and
    reported, and the other encoders are still updated.

    Returns:
        A message for each encoder that failed (empty when all succeeded).
    """
    problems: list[str] = []
    for encoder_num in range(1, NUM_ENCODERS + 1):
        encoder = encoders.get(encoder_num)
        if encoder is None:
            continue

        parameter = plan.parameters.get(encoder_num)
        try:
            if is_valid_obj(parameter):
                encoder.connect_to(parameter)
                continue
        except Exception as exc:
            problems.append(f"Encoder {encoder_num} could not be mapped: {exc}")
        try:
            encoder.release_parameter()
            # force=True sends CC 0 even when the encoder isn't forwarded and
            # whatever value it last sent (see docs/adr/0002).
            encoder.send_value(0, force=True)
        except Exception as exc:
            problems.append(f"Encoder {encoder_num} could not be blanked: {exc}")
    return problems
