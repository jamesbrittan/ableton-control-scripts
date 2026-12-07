"""Unit tests for OXI_E16_Selected.sysex."""

import unittest

import tests

# Keep tests imported first so tests/__init__.py adds remote_scripts/ to
# sys.path when `python3 -m unittest discover tests` runs from the repo root.
assert tests

from OXI_E16_Selected.sysex import (  # noqa: E402
    CMD_HELLO,
    CMD_LABEL,
    CMD_RECALL_PRESS,
    CMD_TITLE,
    CMD_VALUE,
    DEFAULT_MANUFACTURER_ID,
    SYSEX_END,
    SYSEX_START,
    Message,
    MessageKind,
    decode,
    encode_label,
    encode_title,
    encode_value,
)


class SysExEncodingTests(unittest.TestCase):
    def _assert_valid_sysex_frame(self, msg: tuple[int, ...]) -> None:
        self.assertGreaterEqual(len(msg), 4)
        self.assertEqual(msg[0], SYSEX_START)
        self.assertEqual(msg[-1], SYSEX_END)
        # Every byte between F0 and F7 must be a 7-bit MIDI data byte (0x00-0x7F).
        for byte in msg[1:-1]:
            self.assertGreaterEqual(byte, 0x00)
            self.assertLessEqual(byte, 0x7F)

    def test_empty_label_encodes_without_text_bytes(self):
        msg = encode_label(3, "")
        self._assert_valid_sysex_frame(msg)
        self.assertEqual(
            msg,
            (SYSEX_START, DEFAULT_MANUFACTURER_ID, CMD_LABEL, 3, SYSEX_END),
        )

    def test_label_cleaned_to_ascii_and_cut_to_four_bytes(self):
        msg = encode_label(0, "Café\x00Drive🎛️")
        self._assert_valid_sysex_frame(msg)
        self.assertEqual(
            msg,
            (
                SYSEX_START,
                DEFAULT_MANUFACTURER_ID,
                CMD_LABEL,
                0,
                ord("C"),
                ord("a"),
                ord("f"),
                ord("e"),
                SYSEX_END,
            ),
        )
        for byte in msg[4:-1]:
            self.assertGreaterEqual(byte, 0x20)
            self.assertLessEqual(byte, 0x7E)

    def test_title_cleaned_to_ascii_and_cut_to_fifteen_bytes(self):
        msg = encode_title("Café Bassline Deluxe Extra")
        self._assert_valid_sysex_frame(msg)
        payload = bytes(msg[3:-1]).decode("ascii")
        self.assertEqual(payload, "Cafe Bassline D")
        self.assertEqual(len(payload), 15)

    def test_value_round_trip_and_clamping(self):
        for raw_value, expected in (
            (-100, 0),
            (0, 0),
            (1, 1),
            (127, 127),
            (128, 128),
            (8192, 8192),
            (16383, 16383),
            (99999, 16383),
        ):
            with self.subTest(raw_value=raw_value):
                msg = encode_value(15, raw_value)
                self._assert_valid_sysex_frame(msg)
                self.assertEqual(msg[2], CMD_VALUE)
                self.assertEqual(msg[3], 15)
                msb, lsb = msg[4], msg[5]
                reconstructed = (msb << 7) | lsb
                self.assertEqual(reconstructed, expected)

    def test_custom_manufacturer_id_supported(self):
        msg = encode_label(1, "HPF", manufacturer_id=0x42)
        self._assert_valid_sysex_frame(msg)
        self.assertEqual(msg[1], 0x42)

        val_msg = encode_value(2, 512, manufacturer_id=0x42)
        self._assert_valid_sysex_frame(val_msg)
        self.assertEqual(val_msg[1], 0x42)

        title_msg = encode_title("Bass", manufacturer_id=0x42)
        self._assert_valid_sysex_frame(title_msg)
        self.assertEqual(title_msg[1], 0x42)

    def test_invalid_encoder_index_raises_value_error(self):
        for bad_idx in (-1, 16, 100, True):
            with self.subTest(bad_idx=bad_idx):
                with self.assertRaises(ValueError):
                    encode_label(bad_idx, "HPF")
                with self.assertRaises(ValueError):
                    encode_value(bad_idx, 0)

    def test_invalid_manufacturer_id_raises_value_error(self):
        for bad_id in (-1, 0x80, 0xFF, True):
            with self.subTest(bad_id=bad_id):
                with self.assertRaises(ValueError):
                    encode_title("Main", manufacturer_id=bad_id)


class SysExDecodingTests(unittest.TestCase):
    def test_decodes_hello_and_recall_press(self):
        self.assertEqual(
            decode((SYSEX_START, DEFAULT_MANUFACTURER_ID, CMD_HELLO, SYSEX_END)),
            Message(kind=MessageKind.HELLO),
        )
        self.assertEqual(
            decode((SYSEX_START, DEFAULT_MANUFACTURER_ID, CMD_RECALL_PRESS, SYSEX_END)),
            Message(kind=MessageKind.RECALL_PRESS),
        )

    def test_decodes_with_custom_manufacturer_id(self):
        self.assertEqual(
            decode((SYSEX_START, 0x42, CMD_HELLO, SYSEX_END), manufacturer_id=0x42),
            Message(kind=MessageKind.HELLO),
        )
        self.assertIsNone(
            decode(
                (SYSEX_START, DEFAULT_MANUFACTURER_ID, CMD_HELLO, SYSEX_END),
                manufacturer_id=0x42,
            )
        )

    def test_ignores_too_short_wrong_id_wrong_framing_or_unknown_commands(self):
        ignored_messages = [
            (),
            (SYSEX_START, DEFAULT_MANUFACTURER_ID, SYSEX_END),
            (SYSEX_START, 0x7E, CMD_HELLO, SYSEX_END),  # wrong manufacturer
            (0xB0, DEFAULT_MANUFACTURER_ID, CMD_HELLO, SYSEX_END),  # not F0
            (SYSEX_START, DEFAULT_MANUFACTURER_ID, CMD_HELLO, 0x00),  # not F7
            (
                SYSEX_START,
                DEFAULT_MANUFACTURER_ID,
                CMD_LABEL,
                SYSEX_END,
            ),  # outgoing cmd
            (SYSEX_START, DEFAULT_MANUFACTURER_ID, 0x06, SYSEX_END),  # unknown cmd
            (
                SYSEX_START,
                DEFAULT_MANUFACTURER_ID,
                CMD_HELLO,
                0x00,
                SYSEX_END,
            ),  # extra byte
        ]
        for raw in ignored_messages:
            with self.subTest(raw=raw):
                self.assertIsNone(decode(raw))


if __name__ == "__main__":
    unittest.main()
