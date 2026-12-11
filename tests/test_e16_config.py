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
        self.assertEqual(cfg.encoder_push_ccs, tuple(range(17, 33)))
        self.assertEqual(
            cfg.encoder_push_targets_dict(),
            {**{i: i for i in range(1, 15)}, 15: "FX Bus", 16: "main"},
        )
        self.assertEqual(
            cfg.main_selected_sections,
            ({"source": SOURCE_MAIN_TAGGED, "encoders": tuple(range(1, 17))},),
        )
        self.assertEqual(cfg.main_global_encoders, (1, 2, 3, 4))
        self.assertEqual(cfg.full_layout_tracks, ("FX Bus",))
        self.assertEqual(cfg.return_track_mirror_track, "FX Bus")
        self.assertEqual(cfg.tag_prefix, "!")
        self.assertFalse(cfg.send_sysex_values)
        self.assertEqual(cfg.sysex_manufacturer_id, 0x7D)

    def test_valid_custom_config_accepted(self):
        cfg, errors = validate_config(
            {
                "MIDI_CHANNEL": 3,
                "ENCODER_CCS": tuple(range(20, 36)),
                "ENCODER_PUSH_CCS": tuple(range(40, 56)),
                "ENCODER_PUSH_TARGETS": {1: 1, 15: " FX Bus ", 16: "main"},
                "SECTIONS": [
                    {"source": SOURCE_SELECTED_TAGGED, "encoders": range(1, 13)},
                    {"source": SOURCE_SELECTED_SENDS, "encoders": range(13, 17)},
                ],
                "MAIN_SELECTED_SECTIONS": [
                    {"source": SOURCE_MAIN_TAGGED, "encoders": range(1, 13)},
                ],
                "MAIN_GLOBAL_ENCODERS": (1, 2, 5, 6),
                "FULL_LAYOUT_TRACKS": ["FX Bus", " Drum Bus "],
                "RETURN_TRACK_MIRROR_TRACK": " Aux Master ",
                "TAG_PREFIX": "E16",
                "SHORT_NAMES": {"Filter Cutoff": "Cut"},
                "SEND_SYSEX_VALUES": True,
                "SYSEX_MANUFACTURER_ID": 0x42,
            }
        )
        self.assertEqual(errors, [])
        self.assertEqual(cfg.midi_channel, 3)
        self.assertEqual(cfg.midi_channel_index, 2)
        self.assertEqual(cfg.encoder_ccs, tuple(range(20, 36)))
        self.assertEqual(cfg.encoder_push_ccs, tuple(range(40, 56)))
        self.assertEqual(
            cfg.encoder_push_targets_dict(), {1: 1, 15: "FX Bus", 16: "main"}
        )
        self.assertEqual(
            cfg.main_selected_sections,
            ({"source": SOURCE_MAIN_TAGGED, "encoders": tuple(range(1, 13))},),
        )
        self.assertEqual(cfg.main_global_encoders, (1, 2, 5, 6))
        self.assertEqual(cfg.full_layout_tracks, ("FX Bus", "Drum Bus"))
        self.assertEqual(cfg.return_track_mirror_track, "Aux Master")
        self.assertEqual(cfg.tag_prefix, "E16")
        self.assertEqual(cfg.short_names_dict(), {"Filter Cutoff": "Cut"})
        self.assertTrue(cfg.send_sysex_values)

    def test_encoder_push_ccs_can_be_empty_and_collisions_reset_both_groups(self):
        cfg, errors = validate_config(
            {
                "ENCODER_CCS": tuple(range(17, 33)),
                "ENCODER_PUSH_CCS": (),
            }
        )
        self.assertEqual(errors, [])
        self.assertEqual(cfg.encoder_ccs, tuple(range(17, 33)))
        self.assertEqual(cfg.encoder_push_ccs, ())

        # Overlap between ENCODER_CCS and ENCODER_PUSH_CCS resets both CC groups.
        cfg, errors = validate_config(
            {
                "ENCODER_CCS": tuple(range(1, 17)),
                "ENCODER_PUSH_CCS": tuple(range(16, 32)),
            }
        )
        self.assertEqual(cfg.encoder_ccs, DEFAULT_CONFIG.encoder_ccs)
        self.assertEqual(cfg.encoder_push_ccs, DEFAULT_CONFIG.encoder_push_ccs)
        self.assertEqual(len(errors), 1)
        self.assertIn("share a CC number", errors[0])

    def test_invalid_encoder_push_ccs_falls_back(self):
        for bad in (
            tuple(range(17, 32)),  # only 15 CCs
            (17,) * 16,  # duplicates
            tuple(range(120, 136)),  # out of 0-127 range
            "17-32",
            None,
        ):
            with self.subTest(bad=bad):
                cfg, errors = validate_config({"ENCODER_PUSH_CCS": bad})
                self.assertEqual(cfg, DEFAULT_CONFIG)
                self.assertEqual(len(errors), 1)
                self.assertIn("ENCODER_PUSH_CCS", errors[0])

    def test_encoder_push_targets_validation_and_entry_dropping(self):
        cfg, errors = validate_config({"ENCODER_PUSH_TARGETS": {}})
        self.assertEqual((cfg.encoder_push_targets_dict(), errors), ({}, []))

        cfg, errors = validate_config({"ENCODER_PUSH_TARGETS": ["not", "a", "dict"]})
        self.assertEqual(cfg, DEFAULT_CONFIG)
        self.assertEqual(len(errors), 1)
        self.assertIn("ENCODER_PUSH_TARGETS", errors[0])

        # bool key (True == 1 in Python dicts, so test without key 1 present).
        cfg, errors = validate_config({"ENCODER_PUSH_TARGETS": {True: 3}})
        self.assertEqual(cfg.encoder_push_targets_dict(), {})
        self.assertEqual(len(errors), 1)

        cfg, errors = validate_config(
            {
                "ENCODER_PUSH_TARGETS": {
                    1: 1,
                    15: " FX Bus ",
                    16: "main",
                    0: 1,  # bad key (< 1)
                    17: 2,  # bad key (> 16)
                    2: 0,  # bad target (< 1)
                    3: -1,  # bad target (< 1)
                    4: True,  # bad target (bool)
                    5: "   ",  # bad target (blank)
                    6: None,  # bad target (None)
                }
            }
        )
        self.assertEqual(
            cfg.encoder_push_targets_dict(), {1: 1, 15: "FX Bus", 16: "main"}
        )
        self.assertEqual(len(errors), 7)

    def test_return_track_mirror_track_can_be_empty_and_non_string_falls_back(self):
        cfg, errors = validate_config({"RETURN_TRACK_MIRROR_TRACK": ""})
        self.assertEqual((cfg.return_track_mirror_track, errors), ("", []))

        for bad in (None, 5, ["FX Bus"]):
            with self.subTest(bad=bad):
                cfg, errors = validate_config({"RETURN_TRACK_MIRROR_TRACK": bad})
                self.assertEqual(cfg, DEFAULT_CONFIG)
                self.assertEqual(len(errors), 1)
                self.assertIn("RETURN_TRACK_MIRROR_TRACK", errors[0])

    def test_main_global_encoders_can_be_empty_and_invalid_values_fall_back(self):
        cfg, errors = validate_config({"MAIN_GLOBAL_ENCODERS": ()})
        self.assertEqual((cfg.main_global_encoders, errors), ((), []))

        for bad in ("1234", [0, 1], [1, 17], [True], [1, 1], range(1, 20), 5):
            with self.subTest(bad=bad):
                cfg, errors = validate_config({"MAIN_GLOBAL_ENCODERS": bad})
                self.assertEqual(cfg, DEFAULT_CONFIG)
                self.assertEqual(len(errors), 1)
                self.assertIn("MAIN_GLOBAL_ENCODERS", errors[0])

    def test_full_layout_tracks_can_be_empty_and_invalid_values_fall_back(self):
        cfg, errors = validate_config({"FULL_LAYOUT_TRACKS": ()})
        self.assertEqual((cfg.full_layout_tracks, errors), ((), []))

        for bad in ("FX Bus", ["FX Bus", 42], [""], ["   "], None):
            with self.subTest(bad=bad):
                cfg, errors = validate_config({"FULL_LAYOUT_TRACKS": bad})
                self.assertEqual(cfg, DEFAULT_CONFIG)
                self.assertEqual(len(errors), 1)
                self.assertIn("FULL_LAYOUT_TRACKS", errors[0])

    def test_invalid_main_selected_sections_falls_back(self):
        cfg, errors = validate_config(
            {
                "MAIN_SELECTED_SECTIONS": [
                    {"source": "bogus_source", "encoders": range(1, 5)},
                ]
            }
        )
        self.assertEqual(cfg, DEFAULT_CONFIG)
        self.assertEqual(len(errors), 1)
        self.assertIn("MAIN_SELECTED_SECTIONS", errors[0])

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

    def test_overbridge_settings_accepted_and_keep_prefix_space(self):
        cfg, errors = validate_config(
            {
                "OVERBRIDGE_HOST_TRACK_NAME": "OB Host",
                "OVERBRIDGE_VOICE_TRACK_PREFIX": "SYN ",
                "OVERBRIDGE_VOICES": {"Kick": "T1", "Snare": "T2"},
            }
        )
        self.assertEqual(errors, [])
        self.assertEqual(cfg.overbridge_host_track_name, "OB Host")
        self.assertEqual(cfg.overbridge_voice_track_prefix, "SYN ")
        self.assertEqual(cfg.overbridge_voices_dict(), {"Kick": "T1", "Snare": "T2"})

    def test_overbridge_parameter_order_default_and_validation(self):
        self.assertEqual(
            DEFAULT_CONFIG.overbridge_parameter_order[:3],
            ("Filter Frequency", "Filter Resonance", "Filter Env. Depth"),
        )
        self.assertEqual(DEFAULT_CONFIG.overbridge_parameter_order[-1], "LFO1 Depth")
        cfg, errors = validate_config({"OVERBRIDGE_PARAMETER_ORDER": ["B", "A"]})
        self.assertEqual((cfg.overbridge_parameter_order, errors), (("B", "A"), []))
        cfg, errors = validate_config({"OVERBRIDGE_PARAMETER_ORDER": []})
        self.assertEqual((cfg.overbridge_parameter_order, errors), ((), []))
        for bad in ("Cutoff", ["A", 1], 5):
            cfg, errors = validate_config({"OVERBRIDGE_PARAMETER_ORDER": bad})
            self.assertEqual(cfg, DEFAULT_CONFIG)
            self.assertTrue(errors)

    def test_overbridge_modes_default_and_custom(self):
        self.assertEqual(
            DEFAULT_CONFIG.overbridge_modes_dict(),
            {
                "Amp Mode": {
                    "0.00": ("Amp Sustain Level", "Amp Release Time"),
                    "1.00": ("Amp Hold Time",),
                }
            },
        )
        cfg, errors = validate_config(
            {"OVERBRIDGE_MODES": {"Amp Mode": {"ADSR": ["Amp Hold Time"]}}}
        )
        self.assertEqual(errors, [])
        self.assertEqual(
            cfg.overbridge_modes_dict(), {"Amp Mode": {"ADSR": ("Amp Hold Time",)}}
        )
        cfg, errors = validate_config({"OVERBRIDGE_MODES": {}})
        self.assertEqual((cfg.overbridge_modes_dict(), errors), ({}, []))

    def test_bad_overbridge_modes_fall_back_or_drop_the_entry(self):
        cfg, errors = validate_config({"OVERBRIDGE_MODES": ["nope"]})
        self.assertEqual(cfg, DEFAULT_CONFIG)
        self.assertTrue(errors)
        cfg, errors = validate_config(
            {"OVERBRIDGE_MODES": {"Good": {"A": ["x"]}, "Bad": {"A": "x"}, "": {}}}
        )
        self.assertEqual(cfg.overbridge_modes_dict(), {"Good": {"A": ("x",)}})
        self.assertEqual(len(errors), 2)

    def test_overbridge_defaults(self):
        self.assertEqual(DEFAULT_CONFIG.overbridge_host_track_name, "Overbridge")
        self.assertEqual(DEFAULT_CONFIG.overbridge_voice_track_prefix, "ST ")
        self.assertEqual(DEFAULT_CONFIG.overbridge_voices_dict(), {})

    def test_bad_overbridge_voice_entry_is_dropped_alone(self):
        cfg, errors = validate_config({"OVERBRIDGE_VOICES": {"Kick": "T1", "Snare": 2}})
        self.assertEqual(cfg.overbridge_voices_dict(), {"Kick": "T1"})
        self.assertEqual(len(errors), 1)

    def test_overbridge_voice_entries_are_trimmed(self):
        # A stray space would stop the prefix matching any parameter name.
        cfg, errors = validate_config({"OVERBRIDGE_VOICES": {" Kick ": " T1 "}})
        self.assertEqual(errors, [])
        self.assertEqual(cfg.overbridge_voices_dict(), {"Kick": "T1"})

    def test_invalid_scalar_settings_fall_back_to_defaults(self):
        bad_cases = [
            {"MIDI_CHANNEL": 0},
            {"MIDI_CHANNEL": 17},
            {"MIDI_CHANNEL": True},
            {"ENCODER_CCS": tuple(range(1, 16))},  # only 15 CCs
            {"ENCODER_CCS": (1,) * 16},  # duplicates
            {"ENCODER_PUSH_CCS": tuple(range(17, 32))},  # only 15 CCs
            {"ENCODER_PUSH_CCS": (17,) * 16},  # duplicates
            {"ENCODER_PUSH_TARGETS": ["not", "a", "dict"]},
            {"TAG_PREFIX": ""},
            {"SHORT_NAMES": ["not", "a", "dict"]},
            {"OVERBRIDGE_SHORT_NAMES": ["not", "a", "dict"]},
            {"SEND_SYSEX_VALUES": "yes"},
            {"RETURN_TRACK_MIRROR_TRACK": 42},
            {"OVERBRIDGE_HOST_TRACK_NAME": ""},
            {"OVERBRIDGE_HOST_TRACK_NAME": 5},
            {"OVERBRIDGE_VOICE_TRACK_PREFIX": ""},
            {"OVERBRIDGE_VOICE_TRACK_PREFIX": None},
            {"OVERBRIDGE_VOICES": ["not", "a", "dict"]},
            {"OVERBRIDGE_VOICES": {"Kick": 1}},
            {"OVERBRIDGE_VOICES": {"Kick": " "}},
            {"SYSEX_MANUFACTURER_ID": 0x80},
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
            "SHORT_NAMES": (
                "['not', 'a', 'dict']",
                "short_names",
                DEFAULT_CONFIG.short_names,
            ),
            "ENCODER_CCS": ("[1, 2, 3]", "encoder_ccs", tuple(range(1, 17))),
            "ENCODER_PUSH_CCS": (
                "[17, 18, 19]",
                "encoder_push_ccs",
                tuple(range(17, 33)),
            ),
            "ENCODER_PUSH_TARGETS": (
                "['not', 'a', 'dict']",
                "encoder_push_targets",
                DEFAULT_CONFIG.encoder_push_targets,
            ),
            "SYSEX_MANUFACTURER_ID": ("0x80", "sysex_manufacturer_id", 0x7D),
            "SECTIONS": (
                '[{"source": "selected_tagged", "encoders": range(13, 10**6)}]',
                "sections",
                DEFAULT_CONFIG.sections,
            ),
            "MAIN_SELECTED_SECTIONS": (
                '[{"source": "main_tagged", "encoders": range(1, 20)}]',
                "main_selected_sections",
                DEFAULT_CONFIG.main_selected_sections,
            ),
            "MAIN_GLOBAL_ENCODERS": (
                "[0, 1, 2, 3]",
                "main_global_encoders",
                DEFAULT_CONFIG.main_global_encoders,
            ),
            "FULL_LAYOUT_TRACKS": (
                '"FX Bus"',
                "full_layout_tracks",
                DEFAULT_CONFIG.full_layout_tracks,
            ),
            "RETURN_TRACK_MIRROR_TRACK": (
                "123",
                "return_track_mirror_track",
                DEFAULT_CONFIG.return_track_mirror_track,
            ),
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

        cfg, errors = validate_config({"SHORT_NAMES": {1: "Cut"}})
        self.assertEqual(cfg.short_names_dict(), {})
        self.assertEqual(len(errors), 1)

    def test_short_names_are_empty_by_default(self):
        # The general table is empty so it never relabels unrelated plug-ins
        # and Racks; the Syntakt names live in OVERBRIDGE_SHORT_NAMES.
        self.assertEqual(DEFAULT_CONFIG.short_names_dict(), {})

    def test_default_overbridge_short_names(self):
        table = DEFAULT_CONFIG.overbridge_short_names_dict()
        self.assertEqual(table["Filter Frequency"], "Freq")
        self.assertEqual(table["Filter Resonance"], "Res")
        self.assertEqual(table["Filter Env. Depth"], "Fdep")
        self.assertEqual(table["Filter Decay Time"], "Fdec")
        self.assertEqual(table["Amp Attack Time"], "Attk")
        self.assertEqual(table["Amp Decay Time"], "Dec")
        self.assertEqual(table["Amp Hold Time"], "Hold")
        self.assertEqual(table["Amp Sustain Level"], "Sust")
        self.assertEqual(table["Amp Release Time"], "Rel")
        self.assertEqual(table["LFO1 Depth"], "LFO")

    def test_bad_overbridge_short_name_entries_are_dropped_one_by_one(self):
        cfg, errors = validate_config(
            {"OVERBRIDGE_SHORT_NAMES": {"Cutoff": "Cut", 5: "x"}}
        )
        self.assertEqual(cfg.overbridge_short_names_dict(), {"Cutoff": "Cut"})
        self.assertEqual(len(errors), 1)

    def test_overbridge_short_names_can_be_cleared(self):
        cfg, errors = validate_config({"OVERBRIDGE_SHORT_NAMES": {}})
        self.assertEqual(cfg.overbridge_short_names_dict(), {})
        self.assertEqual(errors, [])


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
        cfg, errors = validate_config({"MIDI_CHANNEL": 10**5000, "TAG_PREFIX": "@"})
        self.assertEqual(cfg.midi_channel, 1)
        self.assertEqual(cfg.tag_prefix, "@")
        self.assertEqual(len(errors), 1)
        self.assertLess(len(errors[0]), 200)


if __name__ == "__main__":
    unittest.main()
