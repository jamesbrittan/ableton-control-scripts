"""Unit tests for OXI_E16_Selected.config."""

import types
import unittest
from pathlib import Path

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



_REMOTE_SCRIPTS = Path(__file__).resolve().parent.parent / "remote_scripts"
_CONFIG_PATH = _REMOTE_SCRIPTS / "OXI_E16_Selected" / "config.py"


def load_edited_config(name: str, value_source: str) -> types.ModuleType:
    """Load a copy of config.py with ``NAME = ...`` rewritten, as a user would edit it.

    Patching after import isn't enough: dataclass defaults are fixed when the
    module first runs, which is exactly when Live reads the user's edits.
    """
    source = _CONFIG_PATH.read_text()
    # Re-assign the setting at the end of the user-editable block (just before
    # NUM_ENCODERS), which works for multi-line settings such as SECTIONS and
    # has the same effect as the user editing the original line.
    anchor = "\nNUM_ENCODERS = 16\n"
    assert source.count(anchor) == 1 and f"\n{name}" in source, name
    edited = source.replace(anchor, f"\n{name} = {value_source}{anchor}")
    module = types.ModuleType("OXI_E16_Selected.edited_config")
    module.__package__ = "OXI_E16_Selected"
    exec(compile(edited, str(_CONFIG_PATH), "exec"), module.__dict__)
    return module


class EditedConfigTests(unittest.TestCase):
    """The path Live takes: the user edits config.py, then load_config() runs."""

    def test_bad_edits_fall_back_to_factory_values_not_to_themselves(self):
        edits = {
            "MIDI_CHANNEL": ("99", "midi_channel", 1),
            "TAG_PREFIX": ("['!']", "tag_prefix", "!"),
            "ENCODER_CCS": ("[1, 2, 3]", "encoder_ccs", tuple(range(1, 17))),
            "RECALL_TRIGGER_CC": ("5", "recall_trigger_cc", 100),
            "DOUBLE_PRESS_SECONDS": ("10**400", "double_press_seconds", 0.4),
            "MX12_SCRIPT_PACKAGE": ("5", "mx12_script_package", "Faderfox_MX12_Mixer"),
            "SECTIONS": ('[{"source": "selected_tagged", "encoders": range(13, 10**6)}]',
                         "sections", DEFAULT_CONFIG.sections),
        }
        for name, (value_source, field_name, factory_value) in edits.items():
            with self.subTest(name=name):
                cfg, errors = load_edited_config(name, value_source).load_config()
                self.assertEqual(getattr(cfg, field_name), factory_value)
                self.assertEqual(len(errors), 1)

    def test_one_bad_setting_keeps_the_valid_ones(self):
        cfg, errors = validate_config({"MIDI_CHANNEL": 3, "TAG_PREFIX": ""})
        self.assertEqual(cfg.midi_channel, 3)
        self.assertEqual(cfg.tag_prefix, "!")
        self.assertEqual(len(errors), 1)

    def test_bad_short_name_entries_are_dropped_one_by_one(self):
        cfg, errors = validate_config({"SHORT_NAMES": {"Cutoff": "Cut", 5: "x"}})
        self.assertEqual(cfg.short_names_dict(), {"Cutoff": "Cut"})
        self.assertEqual(len(errors), 1)

    def test_double_press_window_bounds(self):
        for good in (0.1, 5):
            self.assertFalse(validate_config({"DOUBLE_PRESS_SECONDS": good})[1])
        for bad in (0, -1, 5.01, float("inf"), float("nan"), True, "0.4"):
            with self.subTest(bad=bad):
                cfg, errors = validate_config({"DOUBLE_PRESS_SECONDS": bad})
                self.assertEqual(cfg.double_press_seconds, 0.4)
                self.assertTrue(errors)


class LogOnceCopyTests(unittest.TestCase):
    def test_e16_log_once_matches_the_mx12_copy_apart_from_the_script_name(self):
        # The two Remote Scripts can't share code, so log_once.py is copied.
        # Keep the copies in step: only the script name may differ.
        mx12 = (_REMOTE_SCRIPTS / "Faderfox_MX12_Mixer" / "log_once.py").read_text()
        e16 = (_REMOTE_SCRIPTS / "OXI_E16_Selected" / "log_once.py").read_text()
        self.assertEqual(mx12.replace("Faderfox_MX12_Mixer", "OXI_E16_Selected"), e16)


class HugeValueTests(unittest.TestCase):
    def test_a_huge_number_falls_back_alone_and_the_message_stays_short(self):
        # Python 3.11 refuses to turn an int of 4,300+ digits into text, so
        # even writing the error message must not raise.
        cfg, errors = validate_config({"DOUBLE_PRESS_SECONDS": 10**5000, "MIDI_CHANNEL": 5})
        self.assertEqual(cfg.midi_channel, 5)
        self.assertEqual(cfg.double_press_seconds, 0.4)
        self.assertEqual(len(errors), 1)
        self.assertLess(len(errors[0]), 200)

if __name__ == "__main__":
    unittest.main()
