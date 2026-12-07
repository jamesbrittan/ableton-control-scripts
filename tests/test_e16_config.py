"""Unit tests for OXI_E16_Selected.config."""

import unittest

import tests

# Keep tests imported first so tests/__init__.py adds remote_scripts/ to
# sys.path when `python3 -m unittest discover tests` runs from the repo root.
assert tests

from OXI_E16_Selected.config import (  # noqa: E402
    DEFAULT_CONFIG,
    SOURCE_MAIN_TAGGED,
    SOURCE_SELECTED_SENDS,
    SOURCE_SELECTED_TAGGED,
    load_config,
    validate_config,
)


class E16ConfigValidationTests(unittest.TestCase):
    def test_module_defaults_are_valid(self):
        cfg, errors = load_config()
        self.assertEqual(errors, [])
        self.assertEqual(cfg, DEFAULT_CONFIG)
        self.assertEqual(cfg.midi_channel, 1)
        self.assertEqual(cfg.midi_channel_index, 0)
        self.assertEqual(cfg.encoder_ccs, tuple(range(1, 17)))
        self.assertEqual(cfg.tag_prefix, "!")
        self.assertEqual(cfg.recall_trigger_cc, 100)
        self.assertFalse(cfg.send_sysex_values)
        self.assertEqual(cfg.sysex_manufacturer_id, 0x7D)
        self.assertEqual(cfg.mx12_script_package, "Faderfox_MX12_Mixer")

    def test_valid_custom_config_accepted(self):
        cfg, errors = validate_config(
            {
                "MIDI_CHANNEL": 3,
                "ENCODER_CCS": tuple(range(20, 36)),
                "SECTIONS": [
                    {"source": SOURCE_SELECTED_TAGGED, "encoders": range(1, 13)},
                    {"source": SOURCE_SELECTED_SENDS, "encoders": range(13, 17)},
                ],
                "TAG_PREFIX": "E16",
                "SHORT_NAMES": {"Filter Cutoff": "Cut"},
                "RECALL_TRIGGER_CC": 101,
                "DOUBLE_PRESS_SECONDS": 0.5,
                "SEND_SYSEX_VALUES": True,
                "SYSEX_MANUFACTURER_ID": 0x42,
                "MX12_SCRIPT_PACKAGE": "Custom_MX12",
            }
        )
        self.assertEqual(errors, [])
        self.assertEqual(cfg.midi_channel, 3)
        self.assertEqual(cfg.midi_channel_index, 2)
        self.assertEqual(cfg.tag_prefix, "E16")
        self.assertEqual(cfg.short_names_dict(), {"Filter Cutoff": "Cut"})
        self.assertTrue(cfg.send_sysex_values)

    def test_duplicate_encoder_across_sections_falls_back(self):
        cfg, errors = validate_config(
            {
                "SECTIONS": [
                    {"source": SOURCE_SELECTED_TAGGED, "encoders": range(1, 10)},
                    {"source": SOURCE_MAIN_TAGGED, "encoders": range(9, 13)},
                ]
            }
        )
        self.assertEqual(cfg, DEFAULT_CONFIG)
        self.assertTrue(any("Encoder 9" in err for err in errors))

    def test_unknown_section_source_falls_back(self):
        cfg, errors = validate_config(
            {
                "SECTIONS": [
                    {"source": "bogus_source", "encoders": range(1, 5)},
                ]
            }
        )
        self.assertEqual(cfg, DEFAULT_CONFIG)
        self.assertTrue(any("unknown source" in err for err in errors))

    def test_out_of_range_section_encoder_falls_back(self):
        for bad_encoder in (0, 17, -1, True):
            with self.subTest(bad_encoder=bad_encoder):
                cfg, errors = validate_config(
                    {
                        "SECTIONS": [
                            {
                                "source": SOURCE_SELECTED_TAGGED,
                                "encoders": [bad_encoder],
                            },
                        ]
                    }
                )
                self.assertEqual(cfg, DEFAULT_CONFIG)
                self.assertTrue(errors)

    def test_recall_cc_clash_with_encoder_ccs_falls_back(self):
        cfg, errors = validate_config({"RECALL_TRIGGER_CC": 16})
        self.assertEqual(cfg, DEFAULT_CONFIG)
        self.assertTrue(any("RECALL_TRIGGER_CC" in err for err in errors))

    def test_invalid_scalar_settings_fall_back_to_defaults(self):
        bad_cases = [
            {"MIDI_CHANNEL": 0},
            {"MIDI_CHANNEL": 17},
            {"MIDI_CHANNEL": True},
            {"ENCODER_CCS": tuple(range(1, 16))},  # only 15 CCs
            {"ENCODER_CCS": (1,) * 16},  # duplicates
            {"TAG_PREFIX": ""},
            {"SHORT_NAMES": ["not", "a", "dict"]},
            {"SHORT_NAMES": {1: "Cut"}},
            {"DOUBLE_PRESS_SECONDS": 0},
            {"DOUBLE_PRESS_SECONDS": True},
            {"SEND_SYSEX_VALUES": "yes"},
            {"SYSEX_MANUFACTURER_ID": 0x80},
            {"MX12_SCRIPT_PACKAGE": ""},
        ]
        for raw in bad_cases:
            with self.subTest(raw=raw):
                cfg, errors = validate_config(raw)
                self.assertEqual(cfg, DEFAULT_CONFIG)
                self.assertTrue(errors)


if __name__ == "__main__":
    unittest.main()
