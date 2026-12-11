"""Pure Label and Title formatting for OXI_E16_Selected.

This module intentionally imports only the Python standard library (never
``Live`` or ``ableton``) so it can be unit-tested outside Live.
"""

import re
import unicodedata
from collections.abc import Mapping

LABEL_MAX_LEN = 4
TITLE_MAX_LEN = 15
MAIN_TRACK_TITLE = "Main"
PINNED_TITLE_PREFIX = "*"

_VOWELS = frozenset("aeiouAEIOU")
_WHITESPACE_RE = re.compile(r"\s+")
# Split words on spaces, underscores, or hyphens when abbreviating Labels.
_WORD_SPLIT_RE = re.compile(r"[ _-]+")
# Base character shares when fitting 1, 2, or 3 words into 4 characters.
_WORD_SHARES = {1: (4,), 2: (2, 2), 3: (2, 1, 1)}


def to_ascii(text: str) -> str:
    """Normalise ``text`` to printable 7-bit ASCII (bytes 0x20–0x7E).

    Steps:
    1. NFKD-normalise so accented characters split into base + combining mark.
    2. Drop combining marks and non-ASCII characters.
    3. Replace control characters (< 0x20 or 0x7F) with spaces.
    4. Collapse repeated whitespace into single spaces.
    """
    if not text:
        return ""

    # NFKD splits accented letters such as "é" into "e" plus a combining accent
    # mark, so dropping combining marks below keeps the plain ASCII letter.
    normalised = unicodedata.normalize("NFKD", text)
    chars: list[str] = []
    for ch in normalised:
        # unicodedata.combining(ch) is non-zero for combining accent marks.
        if unicodedata.combining(ch):
            continue
        code = ord(ch)
        if code > 0x7F:
            continue
        if code < 0x20 or code == 0x7F:
            chars.append(" ")
        else:
            chars.append(ch)

    return _WHITESPACE_RE.sub(" ", "".join(chars))


def _is_consonant(ch: str) -> bool:
    """Return True for consonants and digits (alphanumeric, not a/e/i/o/u)."""
    return ch.isalnum() and ch not in _VOWELS


def _is_any_char(_ch: str) -> bool:
    """Fallback predicate that accepts any remaining character in a word."""
    return True


def _abbreviate_word(word: str, budget: int) -> str:
    """Shorten a single word to at most ``budget`` characters.

    Takes the first character, then following consonants (including digits),
    then remaining letters, and finally any other characters if needed.
    Original case and character order are preserved so the 4-character OLED
    Label stays readable.
    """
    if budget <= 0 or not word:
        return ""
    if len(word) <= budget:
        return word

    chosen_indices: list[int] = [0]
    # Fill the remaining character budget in priority order. Each entry is a
    # function taking one character and returning True/False; ``str.isalpha``
    # is the string method used as a plain function (str.isalpha("a") is True).
    for predicate in (_is_consonant, str.isalpha, _is_any_char):
        for idx in range(1, len(word)):
            if len(chosen_indices) >= budget:
                break
            if idx not in chosen_indices and predicate(word[idx]):
                chosen_indices.append(idx)

    chosen_indices.sort()
    return "".join(word[idx] for idx in chosen_indices)


def _word_budgets(words: list[str]) -> list[int]:
    """Share 4 characters across 1–3 words, redistributing unused slots.

    If a word is shorter than its base share (for example ``"A-Reverb"``,
    where ``"A"`` only needs 1 character), its spare slot goes to the other
    words that still have room, giving ``"ARvr"``.
    """
    base = _WORD_SHARES[len(words)]
    budgets = [min(share, len(word)) for share, word in zip(base, words)]
    leftover = LABEL_MAX_LEN - sum(budgets)

    while leftover > 0:
        progressed = False
        for idx, word in enumerate(words):
            if leftover == 0:
                break
            if budgets[idx] < len(word):
                budgets[idx] += 1
                leftover -= 1
                progressed = True
        if not progressed:
            break

    return budgets


def make_label(name: str, short_names: Mapping[str, str] | None = None) -> str:
    """Create an E16 OLED Label (at most 4 ASCII characters) for ``name``."""
    cleaned = to_ascii(name).strip()
    if not cleaned:
        return ""

    if short_names:
        # casefold() performs case-insensitive comparison.
        lookup = cleaned.casefold()
        for key, short_label in short_names.items():
            if to_ascii(key).strip().casefold() == lookup:
                return to_ascii(short_label).strip()[:LABEL_MAX_LEN]

    if len(cleaned) <= LABEL_MAX_LEN:
        return cleaned

    words = [word for word in _WORD_SPLIT_RE.split(cleaned) if word]
    if not words:
        return cleaned[:LABEL_MAX_LEN]

    if len(words) >= LABEL_MAX_LEN:
        return "".join(word[0] for word in words[:LABEL_MAX_LEN])

    budgets = _word_budgets(words)
    return "".join(
        _abbreviate_word(word, budget) for word, budget in zip(words, budgets)
    )[:LABEL_MAX_LEN]


def dedupe_labels(labels: Mapping[int, str]) -> dict[int, str]:
    """Disambiguate clashing non-empty Labels across encoder numbers.

    The lowest-numbered encoder keeps its Label. Each later clashing Label
    gets a number suffix (``2``, ``3`` … ``10`` …): appended if the Label is
    shorter than 4 characters (``"EQ"`` -> ``"EQ2"``), otherwise replacing
    its last character(s) (``"Filt"`` -> ``"Fil2"``). Clashes are
    case-sensitive.

    Labels that did not clash are never changed: a generated Label must not
    take a name another encoder already shows.
    """
    # Reserve every original Label up front, so a generated Label (for
    # example "Fil2") can never take over a Label that another encoder
    # already has on its own.
    taken: set[str] = {label for label in labels.values() if label}
    kept: set[str] = set()
    result: dict[int, str] = {}

    # sorted() on a dict returns its keys (encoder numbers) in ascending
    # order, so the lowest-numbered encoder sees each Label first.
    for encoder in sorted(labels):
        label = labels[encoder]
        if not label:
            result[encoder] = ""
            continue

        if label not in kept:
            result[encoder] = label
            kept.add(label)
            continue

        suffix_num = 2
        while True:
            suffix = str(suffix_num)
            candidate = label[: LABEL_MAX_LEN - len(suffix)] + suffix
            if candidate not in taken:
                result[encoder] = candidate
                taken.add(candidate)
                break
            suffix_num += 1

    return result


def make_title(track_name: str, is_main: bool, *, pinned: bool = False) -> str:
    """Create the E16 OLED Title (at most 15 ASCII characters).

    When ``pinned`` is True (E16 is decoupled from Live's Selected Track via
    MX12 Grey 12 + Green), prefixes ``"*"`` so the OLED shows at a glance that
    the E16 is pinned.
    """
    base = MAIN_TRACK_TITLE if is_main else to_ascii(track_name).strip()
    if pinned and base:
        return f"{PINNED_TITLE_PREFIX}{base}"[:TITLE_MAX_LEN]
    return base[:TITLE_MAX_LEN]
