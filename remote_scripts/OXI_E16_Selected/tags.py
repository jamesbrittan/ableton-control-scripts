"""Pure tag parsing and Encoder Section layout for OXI_E16_Selected.

This module intentionally has no Ableton Live or ``ableton`` imports so it
can be unit-tested directly with the Python standard library.
"""

import re
from dataclasses import dataclass
from typing import Any, Hashable, Iterable, Mapping, Sequence

# Matches 1–2 ASCII digits at the start of the text after the prefix,
# followed by whitespace and the rest of the name, or end of string.
# Using [0-9] rather than \d avoids treating Unicode superscripts or
# non-ASCII numerals as encoder numbers.
_NUMBERED_TAG_RE = re.compile(r"^([0-9]{1,2})(?:\s+(.*)|$)", re.DOTALL)


@dataclass(frozen=True)
class Tag:
    """A parsed Tagged Parameter name.

    Attributes:
        number: 1-based encoder number requested by the tag, or ``None`` if
            the tag is unnumbered and should fill the next free encoder.
        name: Remaining display text after stripping the prefix, optional
            encoder number, and surrounding whitespace.
    """

    number: int | None
    name: str


def parse_tag(name: str, prefix: str = "!") -> Tag | None:
    """Parse a Rack macro name into a :class:`Tag`, or ``None`` if untagged.

    Rules:
    - A macro is tagged when ``name`` starts with ``prefix``.
    - A numbered tag has 1–2 digits immediately after ``prefix``, followed by
      whitespace or the end of the string (for example ``"!5 Cutoff"`` or
      ``"!12"``).
    - Anything else after ``prefix`` is an unnumbered tag (for example
      ``"!HPF"``, ``"!3D Width"``, or ``"! Drive"``).
    - Leading and trailing whitespace in the resulting tag name is stripped.
    """
    if not prefix or not name or not name.startswith(prefix):
        return None

    remainder = name[len(prefix) :]
    match = _NUMBERED_TAG_RE.match(remainder)
    if match is not None:
        number = int(match.group(1))
        tag_name = (match.group(2) or "").strip()
        return Tag(number=number, name=tag_name)

    return Tag(number=None, name=remainder.strip())


def _format_tag_for_warning(tag: Tag, prefix: str) -> str:
    """Return the tag as the user typed it (e.g. ``!3 HPF``) for log warnings."""
    if tag.number is not None and tag.name:
        return f"{prefix}{tag.number} {tag.name}"
    if tag.number is not None:
        return f"{prefix}{tag.number}"
    return f"{prefix}{tag.name}"


def _collect_section_encoders(
    sections: Sequence[Mapping[str, Any]], source: str
) -> list[int]:
    """Return sorted unique 1-based encoder numbers for one section source."""
    encoders: set[int] = set()
    for section in sections:
        if section.get("source") == source:
            encoders.update(int(enc) for enc in section.get("encoders", ()))
    return sorted(encoders)


def _assign_track_candidates(
    candidates: Iterable[tuple[Hashable, Tag]],
    allowed_encoders: list[int],
    track_description: str,
    tag_prefix: str,
    assignments: dict[int, Hashable],
    warnings: list[str],
    extra_candidates: Iterable[tuple[Hashable, Tag]] = (),
) -> None:
    """Place one track's candidates into its allowed Encoder Section(s).

    Numbered tags are placed first in walk order so a later numbered tag can
    never be displaced by an earlier unnumbered tag. Unnumbered tags then
    fill the lowest remaining free encoders in walk order.

    ``extra_candidates`` are parameters that don't come from tags (such as an
    Overbridge voice's parameters). They fill whatever encoders are still free
    after every tag, and are never pinned. Running out of encoders is normal
    for them, so their warning doesn't mention a tag prefix.
    """
    allowed_set = set(allowed_encoders)
    unnumbered: list[tuple[Hashable, Tag]] = []

    for key, tag in candidates:
        if tag.number is None:
            unnumbered.append((key, tag))
            continue

        tag_desc = _format_tag_for_warning(tag, tag_prefix)
        if tag.number not in allowed_set:
            warnings.append(
                f"{track_description} tag '{tag_desc}' targets encoder {tag.number}, "
                "which is outside its Encoder Section"
            )
            continue

        if tag.number in assignments:
            warnings.append(
                f"{track_description} tag '{tag_desc}' clashes with an earlier tag "
                f"on encoder {tag.number}"
            )
            continue

        assignments[tag.number] = key

    # Lazily evaluated generator yielding each unassigned encoder in order;
    # next(free_encoders, None) pulls the next free one or returns None on overflow.
    free_encoders = iter(enc for enc in allowed_encoders if enc not in assignments)
    for key, tag in unnumbered:
        encoder = next(free_encoders, None)
        if encoder is None:
            tag_desc = _format_tag_for_warning(tag, tag_prefix)
            warnings.append(
                f"{track_description} tag '{tag_desc}' overflow: "
                "no free encoders left in its Encoder Section"
            )
            continue

        assignments[encoder] = key

    for key, tag in extra_candidates:
        encoder = next(free_encoders, None)
        if encoder is None:
            warnings.append(
                f"{track_description} parameter '{tag.name}' has no free encoder "
                "left in its Encoder Section"
            )
            continue

        assignments[encoder] = key


def assign_sections(
    sections: Sequence[Mapping[str, Any]],
    selected_candidates: Iterable[tuple[Hashable, Tag]],
    main_candidates: Iterable[tuple[Hashable, Tag]],
    selected_is_main: bool,
    tag_prefix: str = "!",
    selected_extra_candidates: Iterable[tuple[Hashable, Tag]] = (),
    main_selected_sections: Sequence[Mapping[str, Any]] | None = None,
    main_global_encoders: Sequence[int] | None = None,
) -> tuple[dict[int, Hashable], list[str]]:
    """Assign Tagged Parameters to E16 encoders according to Encoder Sections.

    Args:
        sections: Sequence of section dicts used when a normal track is
            selected, each with ``"source"`` (``"selected_tagged"``,
            ``"main_tagged"``, or ``"selected_sends"``) and ``"encoders"``
            (an iterable of 1-based encoder numbers 1–16).
        selected_candidates: ``(key, Tag)`` pairs in walk order from the
            Selected Track. Ignored when ``selected_is_main`` is true.
        main_candidates: ``(key, Tag)`` pairs in walk order from the Main Track.
        selected_is_main: True when the Selected Track is the Main Track.
        tag_prefix: The prefix that marks a Tagged Parameter, so warnings
            show each tag as the user typed it.
        selected_extra_candidates: ``(key, Tag)`` pairs for the Selected Track
            that aren't Tagged Parameters. They take only the encoders left
            free after every Tagged Parameter. Ignored when
            ``selected_is_main`` is true.
        main_selected_sections: Optional section list used for ``main_tagged``
            when ``selected_is_main`` is true (defaults to ``sections`` when
            omitted). When provided, Main Track tags are always resolved
            against this layout, and normal tracks mirror ``main_global_encoders``
            from it onto their ``main_tagged`` section.
        main_global_encoders: Optional sequence of Main Track encoder numbers
            (from ``main_selected_sections``) to mirror onto normal tracks'
            ``main_tagged`` section (for example ``(1, 2, 3, 4)`` -> encoders
            9–12). Defaults to the first N encoders of ``main_selected_sections``.

    Returns:
        A ``(assignments, warnings)`` pair where ``assignments`` maps 1-based
        encoder number to candidate ``key`` and ``warnings`` lists human-readable
        warning strings for dropped, clashing, or overflowing tags.
    """
    assignments: dict[int, Hashable] = {}
    warnings: list[str] = []

    selected_encoders = _collect_section_encoders(sections, "selected_tagged")
    main_encoders = _collect_section_encoders(sections, "main_tagged")

    if main_selected_sections is not None:
        main_selected_encoders = _collect_section_encoders(
            main_selected_sections, "main_tagged"
        )
        if selected_is_main:
            _assign_track_candidates(
                main_candidates,
                main_selected_encoders,
                "Main Track",
                tag_prefix,
                assignments,
                warnings,
            )
            return assignments, warnings

        _assign_track_candidates(
            selected_candidates,
            selected_encoders,
            "Selected Track",
            tag_prefix,
            assignments,
            warnings,
            selected_extra_candidates,
        )
        # Only map Main Track macros when the active layout includes a
        # main_tagged section (full-layout tracks such as "FX Bus" omit it).
        if main_encoders:
            main_assignments: dict[int, Hashable] = {}
            _assign_track_candidates(
                main_candidates,
                main_selected_encoders,
                "Main Track",
                tag_prefix,
                main_assignments,
                warnings,
            )
            source_slots = (
                main_global_encoders
                if main_global_encoders is not None
                else main_selected_encoders[: len(main_encoders)]
            )
            for dest_encoder, source_encoder in zip(main_encoders, source_slots):
                if source_encoder in main_assignments:
                    assignments[dest_encoder] = main_assignments[source_encoder]
        return assignments, warnings

    if not selected_is_main:
        _assign_track_candidates(
            selected_candidates,
            selected_encoders,
            "Selected Track",
            tag_prefix,
            assignments,
            warnings,
            selected_extra_candidates,
        )
    if main_encoders:
        _assign_track_candidates(
            main_candidates,
            main_encoders,
            "Main Track",
            tag_prefix,
            assignments,
            warnings,
        )

    return assignments, warnings
