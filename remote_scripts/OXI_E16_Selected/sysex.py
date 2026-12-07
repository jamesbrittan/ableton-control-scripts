"""Pure SysEx encoding and decoding for OXI_E16_Selected.

Wire format (all text bytes are printable 7-bit ASCII 0x20-0x7E):
- ``01`` Label (Live -> E16): ``F0 <mfr> 01 <idx 0-15> <ASCII 0-4 bytes> F7``
- ``02`` Value (Live -> E16): ``F0 <mfr> 02 <idx 0-15> <msb> <lsb> F7``
- ``03`` Title (Live -> E16): ``F0 <mfr> 03 <ASCII 0-15 bytes> F7``
- ``04`` Hello (E16 -> Live): ``F0 <mfr> 04 F7``
- ``05`` Recall press (E16 -> Live): ``F0 <mfr> 05 F7``

This module intentionally imports only the Python standard library and the
pure ``labels`` module (never ``Live`` or ``ableton``) so it can be
unit-tested outside Live.
"""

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
CMD_RECALL_PRESS = 0x05

MIN_ENCODER_INDEX = 0
MAX_ENCODER_INDEX = 15
VALUE14_MIN = 0
VALUE14_MAX = 16383
_MIDI_DATA_MAX = 0x7F


class MessageKind(Enum):
    """Recognised incoming SysEx commands sent from the E16 to Live."""

    HELLO = CMD_HELLO
    RECALL_PRESS = CMD_RECALL_PRESS


@dataclass(frozen=True)
class Message:
    """A decoded incoming SysEx message from the E16."""

    kind: MessageKind


_INCOMING_COMMANDS = {
    CMD_HELLO: MessageKind.HELLO,
    CMD_RECALL_PRESS: MessageKind.RECALL_PRESS,
}


def _is_plain_int(value: object) -> bool:
    """Return True for an int that is not a bool (bool subclasses int in Python)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_encoder_index(idx0: int) -> None:
    """Ensure ``idx0`` is an integer 0-15; raise ``ValueError`` otherwise."""
    if not (_is_plain_int(idx0) and MIN_ENCODER_INDEX <= idx0 <= MAX_ENCODER_INDEX):
        raise ValueError(f"Encoder index must be an integer 0-15 (got {idx0!r})")


def _validate_manufacturer_id(manufacturer_id: int) -> None:
    """Ensure ``manufacturer_id`` is a 7-bit MIDI data byte (0x00-0x7F)."""
    if not (_is_plain_int(manufacturer_id) and 0 <= manufacturer_id <= _MIDI_DATA_MAX):
        raise ValueError(
            f"Manufacturer ID must be an integer 0x00-0x7F (got {manufacturer_id!r})"
        )


def _encode_text_bytes(text: str, max_len: int) -> tuple[int, ...]:
    """Normalise ``text`` to printable ASCII, cut to ``max_len``, return byte values."""
    cleaned = to_ascii(text)[:max_len]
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
    return (SYSEX_START, manufacturer_id, CMD_LABEL, idx0, *text_bytes, SYSEX_END)


def encode_value(
    idx0: int,
    value14: int,
    manufacturer_id: int = DEFAULT_MANUFACTURER_ID,
) -> tuple[int, ...]:
    """Encode a ``02`` 14-bit Value SysEx message for 0-based encoder ``idx0``."""
    _validate_encoder_index(idx0)
    _validate_manufacturer_id(manufacturer_id)
    clamped = max(VALUE14_MIN, min(VALUE14_MAX, int(value14)))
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
    return (SYSEX_START, manufacturer_id, CMD_TITLE, *text_bytes, SYSEX_END)


def decode(
    midi_bytes: Sequence[int],
    manufacturer_id: int = DEFAULT_MANUFACTURER_ID,
) -> Message | None:
    """Decode an incoming E16 SysEx message, returning ``None`` if unrecognised."""
    if len(midi_bytes) != 4:
        return None
    if midi_bytes[0] != SYSEX_START or midi_bytes[-1] != SYSEX_END:
        return None
    if midi_bytes[1] != manufacturer_id:
        return None

    kind = _INCOMING_COMMANDS.get(midi_bytes[2])
    if kind is None:
        return None
    return Message(kind=kind)
