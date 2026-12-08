"""Pure SysEx encoding and decoding for OXI_E16_Selected.

Wire format (all text bytes are printable 7-bit ASCII 0x20-0x7E):
- ``01`` Label (Live -> E16): ``F0 <mfr> 01 <idx 0-15> <ASCII 0-4 bytes> F7``
- ``02`` Value (Live -> E16): ``F0 <mfr> 02 <idx 0-15> <msb> <lsb> F7``
- ``03`` Title (Live -> E16): ``F0 <mfr> 03 <ASCII 0-15 bytes> F7``
- ``04`` Hello (E16 -> Live): ``F0 <mfr> 04 F7``
- ``05`` Press (E16 -> Live): ``F0 <mfr> 05 <idx 0-15> F7``

This module intentionally imports only the Python standard library and the
pure ``labels`` module (never ``Live`` or ``ableton``) so it can be
unit-tested outside Live.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

from .labels import LABEL_MAX_LEN, TITLE_MAX_LEN, to_ascii

SYSEX_START = 0xF0
SYSEX_END = 0xF7
DEFAULT_MANUFACTURER_ID = 0x7D

CMD_LABEL = 0x01
CMD_VALUE = 0x02
CMD_TITLE = 0x03
CMD_HELLO = 0x04
CMD_PRESS = 0x05

MIN_ENCODER_INDEX = 0
MAX_ENCODER_INDEX = 15
VALUE14_MIN = 0
VALUE14_MAX = 16383
_MIDI_DATA_MAX = 0x7F
# Incoming E16 -> Live message lengths:
# - Hello: F0 <mfr> 04 F7 (4 bytes)
# - Press: F0 <mfr> 05 <idx 0-15> F7 (5 bytes)
_HELLO_MESSAGE_LEN = 4
_PRESS_MESSAGE_LEN = 5


class MessageKind(Enum):
    """Recognised incoming SysEx commands sent from the E16 to Live."""

    HELLO = CMD_HELLO
    PRESS = CMD_PRESS


@dataclass(frozen=True)
class Message:
    """A decoded incoming SysEx message from the E16."""

    kind: MessageKind
    encoder_index: int | None = None


def _is_plain_int(value: object) -> bool:
    """Return True for an int that is not a bool (bool subclasses int in Python)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_encoder_index(idx0: int) -> None:
    """Ensure ``idx0`` is a valid 0-based encoder index; raise ``ValueError`` otherwise."""
    if not (_is_plain_int(idx0) and MIN_ENCODER_INDEX <= idx0 <= MAX_ENCODER_INDEX):
        # ``!r`` formats the value with repr(), so the message shows e.g. '3'
        # (a string) differently from 3 (an int).
        raise ValueError(
            f"Encoder index must be an integer {MIN_ENCODER_INDEX}-{MAX_ENCODER_INDEX}"
            f" (got {idx0!r})"
        )


def _validate_manufacturer_id(manufacturer_id: int) -> None:
    """Ensure ``manufacturer_id`` is a 7-bit MIDI data byte (0x00-0x7F)."""
    if not (_is_plain_int(manufacturer_id) and 0 <= manufacturer_id <= _MIDI_DATA_MAX):
        raise ValueError(
            f"Manufacturer ID must be an integer 0x00-0x7F (got {manufacturer_id!r})"
        )


def _encode_text_bytes(text: str, max_len: int) -> tuple[int, ...]:
    """Normalise ``text`` to printable ASCII, cut to ``max_len``, return byte values.

    Surrounding spaces are stripped before and after cutting, so blank text
    becomes zero bytes (the protocol's "blank Label") and a cut never leaves
    a trailing space on the OLED.
    """
    cleaned = to_ascii(text).strip()[:max_len].rstrip()
    # ord() turns each character into its byte value, e.g. ord("A") == 0x41.
    return tuple(ord(ch) for ch in cleaned)


def encode_label(
    idx0: int,
    text: str,
    manufacturer_id: int = DEFAULT_MANUFACTURER_ID,
) -> tuple[int, ...]:
    """Encode a ``01`` Label SysEx message for 0-based encoder ``idx0``."""
    _validate_encoder_index(idx0)
    _validate_manufacturer_id(manufacturer_id)
    text_bytes = _encode_text_bytes(text, LABEL_MAX_LEN)
    # ``*text_bytes`` unpacks the tuple's items in place, giving one flat tuple.
    return (SYSEX_START, manufacturer_id, CMD_LABEL, idx0, *text_bytes, SYSEX_END)


def encode_value(
    idx0: int,
    value14: int | float,
    manufacturer_id: int = DEFAULT_MANUFACTURER_ID,
) -> tuple[int, ...]:
    """Encode a ``02`` 14-bit Value SysEx message for 0-based encoder ``idx0``.

    ``value14`` may be an int or a float (callers scale a parameter's position
    to 0-16383). It is clamped to 0-16383, then rounded half up, so a scaled
    value never reads low. Bools, NaN and non-numbers raise ``ValueError``.
    """
    _validate_encoder_index(idx0)
    _validate_manufacturer_id(manufacturer_id)
    is_number = isinstance(value14, (int, float)) and not isinstance(value14, bool)
    if not is_number or math.isnan(value14):
        raise ValueError(f"Value must be an int or float number (got {value14!r})")
    # max(lo, min(hi, x)) clamps x into the range lo..hi.
    bounded = max(VALUE14_MIN, min(VALUE14_MAX, value14))
    # floor(x + 0.5) rounds half up (Python's round() would round 0.5 to even).
    clamped = math.floor(bounded + 0.5)
    # MIDI SysEx data bytes must be 7-bit (0-127): shift right by 7 for the
    # high byte (MSB) and mask with 0x7F for the low 7 bits (LSB).
    msb = clamped >> 7
    lsb = clamped & _MIDI_DATA_MAX
    return (SYSEX_START, manufacturer_id, CMD_VALUE, idx0, msb, lsb, SYSEX_END)


def encode_title(
    text: str,
    manufacturer_id: int = DEFAULT_MANUFACTURER_ID,
) -> tuple[int, ...]:
    """Encode a ``03`` Title SysEx message (at most 15 ASCII bytes)."""
    _validate_manufacturer_id(manufacturer_id)
    text_bytes = _encode_text_bytes(text, TITLE_MAX_LEN)
    # ``*text_bytes`` unpacks the tuple's items in place, giving one flat tuple.
    return (SYSEX_START, manufacturer_id, CMD_TITLE, *text_bytes, SYSEX_END)


def is_valid_frame(midi_bytes: object) -> bool:
    """Return True if ``midi_bytes`` is a well-formed SysEx message.

    Checks the framing (starts ``F0``, ends ``F7``, at least one byte between)
    and that every byte between is a 7-bit MIDI data byte (0x00-0x7F). Use it
    to check any outgoing message before sending (todo.md T12).
    """
    if not isinstance(midi_bytes, Sequence) or len(midi_bytes) < 3:
        return False
    if midi_bytes[0] != SYSEX_START or midi_bytes[-1] != SYSEX_END:
        return False
    # all() is True only if every byte between the framing bytes passes.
    return all(
        _is_plain_int(byte) and 0 <= byte <= _MIDI_DATA_MAX for byte in midi_bytes[1:-1]
    )


def decode(
    midi_bytes: object,
    manufacturer_id: int = DEFAULT_MANUFACTURER_ID,
) -> Message | None:
    """Decode an incoming E16 SysEx message, returning ``None`` if unrecognised.

    Anything that is not a sequence of bytes (including ``None``) is also
    unrecognised. An invalid ``manufacturer_id`` is a programming error and
    raises ``ValueError``, matching the encoders.
    """
    _validate_manufacturer_id(manufacturer_id)
    if not isinstance(midi_bytes, Sequence) or len(midi_bytes) < _HELLO_MESSAGE_LEN:
        return None
    if midi_bytes[0] != SYSEX_START or midi_bytes[-1] != SYSEX_END:
        return None
    if midi_bytes[1] != manufacturer_id:
        return None

    cmd = midi_bytes[2]
    if cmd == CMD_HELLO and len(midi_bytes) == _HELLO_MESSAGE_LEN:
        return Message(kind=MessageKind.HELLO)
    if cmd == CMD_PRESS and len(midi_bytes) == _PRESS_MESSAGE_LEN:
        idx0 = midi_bytes[3]
        if _is_plain_int(idx0) and MIN_ENCODER_INDEX <= idx0 <= MAX_ENCODER_INDEX:
            return Message(kind=MessageKind.PRESS, encoder_index=idx0)
    return None
