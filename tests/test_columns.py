"""Unit tests for Faderfox_MX12_Mixer.config, .columns and .log_once.

``columns_watcher.py`` imports ``ableton.v2`` and only runs inside Live, so it
is checked in Live (todo.md T6 acceptance criteria), not here.
"""

import re
import types
import unittest
from pathlib import Path

import tests

# Keep tests imported first so tests/__init__.py adds remote_scripts/ to
# sys.path when `python3 -m unittest discover tests` runs from the repo root.
assert tests

from Faderfox_MX12_Mixer import config  # noqa: E402
from Faderfox_MX12_Mixer.columns import Columns, select_column_tracks  # noqa: E402
from Faderfox_MX12_Mixer.log_once import OnceLogger  # noqa: E402

_CONFIG_PATH = (
    Path(__file__).resolve().parent.parent
    / "remote_scripts"
    / "Faderfox_MX12_Mixer"
    / "config.py"
)


def load_edited_config(name: str, value_source: str) -> types.ModuleType:
    """Load a copy of config.py with ``NAME = ...`` rewritten, as a user would edit it.

    Patching the module after import isn't enough: dataclass defaults are
    fixed when the module is first run, which is exactly when Live reads the
    user's edits. So run a fresh copy of the edited source instead.
    """
    source = _CONFIG_PATH.read_text()
    # (?m) makes ^ match at the start of each line, so only the top-level
    # constant (with or without a type annotation) is replaced.
    edited, count = re.subn(
        rf"(?m)^{name}(?::[^=]+)? = .*$", f"{name} = {value_source}", source
    )
    assert count == 1, name
    module = types.ModuleType("Faderfox_MX12_Mixer.edited_config")
    # __package__ lets the copy's "from .pickup import ..." resolve.
    module.__package__ = "Faderfox_MX12_Mixer"
    exec(compile(edited, str(_CONFIG_PATH), "exec"), module.__dict__)
    return module


class FakeTrack:
    """Minimal stand-in for a Live Track object."""

    def __init__(self, name: str, is_grouped: bool = False) -> None:
        self.name = name
        self.is_grouped = is_grouped

    def __repr__(self) -> str:
        return f"FakeTrack({self.name!r}, grouped={self.is_grouped})"


class DeletedTrack:
    """Stand-in for a track Live has just deleted: reading it raises."""

    @property
    def is_grouped(self) -> bool:
        raise RuntimeError("track was deleted")


class LiveDeletedObject:
    """Stand-in for a deleted Live object, which Live reports as equal to None."""

    def __eq__(self, other: object) -> bool:
        return other is None

    def __ne__(self, other: object) -> bool:
        return other is not None

    __hash__ = object.__hash__


class MixerConfigTests(unittest.TestCase):
    def test_default_config_is_valid_and_leaves_unclaimed_ccs_free(self):
        cfg, errors = config.load_config()
        self.assertEqual(errors, [])
        self.assertEqual(cfg, config.DEFAULT_CONFIG)
        self.assertEqual(cfg.midi_channel, 2)
        self.assertEqual(cfg.midi_channel_index, 1)
        self.assertEqual(cfg.num_track_columns, 11)
        self.assertEqual(cfg.fader_ccs, tuple(range(25, 37)))
        self.assertEqual(cfg.send_a_ccs, tuple(range(1, 12)))
        self.assertEqual(cfg.send_b_ccs, tuple(range(13, 24)))
        self.assertEqual(cfg.mute_button_ccs, tuple(range(37, 48)))
        self.assertEqual(cfg.shift_button_cc, 48)
        self.assertEqual(cfg.select_button_ccs, tuple(range(49, 61)))
        self.assertEqual(cfg.recall_push_cc, 62)
        self.assertEqual(cfg.pickup_mode, "pickup")
        self.assertEqual(cfg.led_on, 127)
        self.assertEqual(cfg.led_off, 0)
        self.assertEqual(cfg.double_press_seconds, 0.4)

        claimed = {
            *cfg.fader_ccs,
            *cfg.send_a_ccs,
            *cfg.send_b_ccs,
            *cfg.mute_button_ccs,
            cfg.shift_button_cc,
            *cfg.select_button_ccs,
            cfg.recall_push_cc,
        }
        for unclaimed_cc in (12, 24, 61):
            self.assertNotIn(unclaimed_cc, claimed)

    def test_valid_overrides_are_kept(self):
        cfg, errors = config.validate_config(
            {
                "MIDI_CHANNEL": 5,
                "PICKUP_MODE": "jump",
                "DOUBLE_PRESS_SECONDS": 1,
                "SHIFT_BUTTON_CC": None,
            }
        )
        self.assertEqual(errors, [])
        self.assertEqual(cfg.midi_channel, 5)
        self.assertEqual(cfg.pickup_mode, "jump")
        self.assertEqual(cfg.double_press_seconds, 1.0)
        self.assertIsNone(cfg.shift_button_cc)

    def test_invalid_setting_falls_back_alone_and_keeps_valid_ones(self):
        cfg, errors = config.validate_config({"MIDI_CHANNEL": 5, "PICKUP_MODE": "snap"})
        self.assertEqual(cfg.midi_channel, 5)
        self.assertEqual(cfg.pickup_mode, "pickup")
        self.assertEqual(len(errors), 1)
        self.assertIn("PICKUP_MODE", errors[0])

    def test_bad_values_never_raise_and_fall_back_to_their_defaults(self):
        bad_cases = {
            "MIDI_CHANNEL": [0, 17, True, 2.0, "2", None],
            "NUM_TRACK_COLUMNS": [0, -1, "11", True],
            "PICKUP_MODE": ["snap", "Jump", ["pickup"], {"a": 1}, None],
            "LED_ON": [200, -1, True],
            "LED_OFF": [128, "0"],
            "DOUBLE_PRESS_SECONDS": [0, -0.1, True, float("nan"), float("inf"), "0.4"],
        }
        for name, values in bad_cases.items():
            for value in values:
                with self.subTest(name=name, value=value):
                    cfg, errors = config.validate_config({name: value})
                    self.assertEqual(cfg, config.DEFAULT_CONFIG)
                    self.assertTrue(errors)

    def test_any_cc_problem_resets_all_cc_numbers_together(self):
        for override in (
            {"FADER_CCS": (25, 26)},
            {"SEND_A_CCS": "1234"},
            {"MUTE_BUTTON_CCS": tuple(range(37, 47)) + (200,)},
            {"SHIFT_BUTTON_CC": 25},  # clashes with FADER_CCS
            {"SHIFT_BUTTON_CC": "48"},
            {"SHIFT_BUTTON_CC": True},
            {"SHIFT_BUTTON_CC": 128},
            {"RECALL_PUSH_CC": 25},  # clashes with FADER_CCS
            {"RECALL_PUSH_CC": ["62"]},
        ):
            with self.subTest(override=override):
                cfg, errors = config.validate_config({"MIDI_CHANNEL": 5, **override})
                self.assertEqual(cfg.fader_ccs, config.DEFAULT_CONFIG.fader_ccs)
                self.assertEqual(
                    cfg.shift_button_cc, config.DEFAULT_CONFIG.shift_button_cc
                )
                self.assertEqual(
                    cfg.recall_push_cc, config.DEFAULT_CONFIG.recall_push_cc
                )
                self.assertEqual(cfg.midi_channel, 5)
                self.assertTrue(errors)

    def test_load_config_falls_back_to_factory_values_not_the_edited_ones(self):
        # This is the path Live takes: the user edits the constants at the
        # top of config.py and load_config() validates them. A bad edit must
        # fall back to the factory value, not to itself.
        edits = {
            "MIDI_CHANNEL": ("99", "midi_channel", 2),
            "PICKUP_MODE": ('"Pickup"', "pickup_mode", "pickup"),
            "DOUBLE_PRESS_SECONDS": ("10**400", "double_press_seconds", 0.4),
            "FADER_CCS": ("(1, 2)", "fader_ccs", tuple(range(25, 37))),
            "SHIFT_BUTTON_CC": ("200", "shift_button_cc", 48),
            "NUM_TRACK_COLUMNS": ("8", "num_track_columns", 11),
        }
        for name, (value_source, field_name, factory_value) in edits.items():
            with self.subTest(name=name):
                edited_config = load_edited_config(name, value_source)
                cfg, errors = edited_config.load_config()
                self.assertEqual(getattr(cfg, field_name), factory_value)
                self.assertTrue(errors)
                self.assertEqual(cfg.fader_ccs, tuple(range(25, 37)))

    def test_double_press_window_must_be_at_most_five_seconds(self):
        self.assertEqual(
            config.validate_config({"DOUBLE_PRESS_SECONDS": 5})[0].double_press_seconds,
            5.0,
        )
        for too_long in (5.01, 60, 10**400):
            with self.subTest(value=too_long):
                cfg, errors = config.validate_config({"DOUBLE_PRESS_SECONDS": too_long})
                self.assertEqual(cfg.double_press_seconds, 0.4)
                self.assertTrue(errors)

    def test_huge_numbers_fall_back_and_the_messages_stay_short(self):
        # Python 3.11 refuses to turn an int of 4,300+ digits into text, so
        # even writing the error message must not raise.
        huge = 10**5000
        cfg, errors = config.validate_config({"MIDI_CHANNEL": huge, "LED_ON": 100})
        self.assertEqual(cfg.midi_channel, 2)
        self.assertEqual(cfg.led_on, 100)
        self.assertEqual(len(errors), 1)
        self.assertLess(len(errors[0]), 200)

        for name, value in (
            ("FADER_CCS", (huge,) + tuple(range(26, 37))),
            ("SHIFT_BUTTON_CC", huge),
            ("RECALL_PUSH_CC", huge),
        ):
            with self.subTest(name=name):
                cfg, errors = config.validate_config({name: value})
                self.assertEqual(cfg.fader_ccs, config.DEFAULT_CONFIG.fader_ccs)
                self.assertTrue(errors)
                self.assertTrue(all(len(error) < 200 for error in errors))

    def test_load_config_survives_a_huge_number_edit(self):
        cfg, errors = load_edited_config("MIDI_CHANNEL", "10**5000").load_config()
        self.assertEqual(cfg.midi_channel, 2)
        self.assertEqual(len(errors), 1)

    def test_column_count_without_matching_ccs_resets_both(self):
        cfg, errors = config.validate_config({"NUM_TRACK_COLUMNS": 8})
        self.assertEqual(cfg.num_track_columns, 11)
        self.assertEqual(cfg.fader_ccs, config.DEFAULT_CONFIG.fader_ccs)
        self.assertTrue(errors)


class SelectColumnTracksTests(unittest.TestCase):
    def test_five_top_level_tracks_leave_columns_six_to_eleven_empty(self):
        tracks = [FakeTrack(f"T{i}") for i in range(1, 6)]
        main = FakeTrack("Main")

        columns = select_column_tracks(tracks, main, num_track_columns=11)

        self.assertEqual(len(columns), 12)
        self.assertEqual(columns[:5], tuple(tracks))
        self.assertEqual(columns[5:11], (None,) * 6)
        self.assertIs(columns[11], main)

    def test_more_than_eleven_tracks_truncates_and_excludes_group_children(self):
        group = FakeTrack("Drums")
        kick = FakeTrack("Kick", is_grouped=True)
        snare = FakeTrack("Snare", is_grouped=True)
        others = [FakeTrack(f"T{i}") for i in range(2, 14)]
        main = FakeTrack("Main")

        columns = select_column_tracks(
            [group, kick, snare, *others], main, num_track_columns=11
        )

        self.assertIs(columns[0], group)
        self.assertIs(columns[1], others[0])
        self.assertIs(columns[10], others[9])
        self.assertIs(columns[11], main)
        self.assertNotIn(kick, columns)
        self.assertNotIn(snare, columns)

    def test_empty_set_and_missing_main_track(self):
        self.assertEqual(select_column_tracks([], None, 11), (None,) * 12)

    def test_unreadable_or_deleted_tracks_are_skipped_without_raising(self):
        t1 = FakeTrack("T1")
        main = FakeTrack("Main")
        columns = select_column_tracks(
            [DeletedTrack(), LiveDeletedObject(), t1], main, num_track_columns=11
        )
        self.assertIs(columns[0], t1)
        self.assertEqual(columns[1:11], (None,) * 10)

    def test_deleted_main_track_becomes_none(self):
        columns = select_column_tracks([], LiveDeletedObject(), 11)
        self.assertIsNone(columns[11])


class ColumnsTests(unittest.TestCase):
    def test_update_runs_callbacks_only_when_columns_change(self):
        group = FakeTrack("Drums")
        kick = FakeTrack("Kick", is_grouped=True)
        bass = FakeTrack("Bass")
        main = FakeTrack("Main")
        columns = Columns(num_track_columns=11)
        calls: list[int] = []
        columns.add_rebuild_callback(lambda: calls.append(1))

        self.assertTrue(columns.update([group, kick, bass], main))
        self.assertEqual(len(calls), 1)
        self.assertIs(columns.track_for_column(1), bass)

        # A folded or unfolded group leaves the same track list, so the
        # watcher's update changes nothing and runs no callbacks.
        self.assertFalse(columns.update([group, kick, bass], main))
        self.assertEqual(len(calls), 1)

    def test_reordering_deleting_and_grouping_update_the_columns(self):
        t1, t2, t3 = FakeTrack("T1"), FakeTrack("T2"), FakeTrack("T3")
        main = FakeTrack("Main")
        columns = Columns(num_track_columns=11)
        names: list[tuple[str | None, ...]] = []
        columns.add_rebuild_callback(
            lambda: names.append(
                tuple(t.name if t is not None else None for t in columns.tracks[:3])
            )
        )

        columns.update([t1, t2, t3], main)
        columns.update([t2, t1, t3], main)  # reorder
        columns.update([t2, t3], main)  # delete T1
        group = FakeTrack("Group")
        t3.is_grouped = True
        columns.update([t2, group, t3], main)  # T3 moved into a group

        self.assertEqual(
            names,
            [
                ("T1", "T2", "T3"),
                ("T2", "T1", "T3"),
                ("T2", "T3", None),
                ("T2", "Group", None),
            ],
        )

    def test_track_and_column_lookups(self):
        t1 = FakeTrack("T1")
        child = FakeTrack("Child", is_grouped=True)
        return_track = FakeTrack("Return A")
        main = FakeTrack("Main")
        columns = Columns(num_track_columns=11)
        columns.update([t1, child], main)

        self.assertIs(columns.track_for_column(0), t1)
        self.assertIsNone(columns.track_for_column(5))
        self.assertIsNone(columns.track_for_column(99))
        self.assertIs(columns.main_track, main)
        self.assertEqual(len(columns.track_columns), 11)
        self.assertEqual(columns.column_for_track(t1), 0)
        self.assertEqual(columns.column_for_track(main), 11)
        self.assertIsNone(columns.column_for_track(child))
        self.assertIsNone(columns.column_for_track(return_track))
        self.assertIsNone(columns.column_for_track(None))

    def test_failing_callback_is_logged_once_and_others_still_run(self):
        logged: list[str] = []
        columns = Columns(num_track_columns=11, log=OnceLogger(logged.append))
        ran: list[int] = []

        def broken_callback() -> None:
            raise RuntimeError("boom")

        columns.add_rebuild_callback(broken_callback)
        columns.add_rebuild_callback(lambda: ran.append(1))

        main = FakeTrack("Main")
        columns.update([FakeTrack("T1")], main)
        columns.update([FakeTrack("T2")], main)

        self.assertEqual(len(ran), 2)
        self.assertEqual(len(logged), 1)
        self.assertTrue(logged[0].startswith("[Faderfox_MX12_Mixer] "))
        self.assertIn("boom", logged[0])

    def test_removed_callback_no_longer_runs(self):
        columns = Columns(num_track_columns=11)
        calls: list[int] = []

        def callback() -> None:
            calls.append(1)

        columns.add_rebuild_callback(callback)
        columns.add_rebuild_callback(callback)  # adding twice registers once
        columns.update([FakeTrack("T1")], FakeTrack("Main"))
        columns.remove_rebuild_callback(callback)
        columns.update([FakeTrack("T2")], FakeTrack("Main"))
        self.assertEqual(len(calls), 1)


class OnceLoggerTests(unittest.TestCase):
    def test_prefixes_and_logs_each_message_once(self):
        written: list[str] = []
        log = OnceLogger(written.append)
        log("a")
        log("a")
        log("b")
        self.assertEqual(
            written, ["[Faderfox_MX12_Mixer] a", "[Faderfox_MX12_Mixer] b"]
        )

    def test_a_failing_writer_never_raises(self):
        def broken_writer(_message: str) -> None:
            raise RuntimeError("log closed")

        OnceLogger(broken_writer)("anything")


if __name__ == "__main__":
    unittest.main()
