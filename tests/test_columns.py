"""Unit tests for Faderfox_MX12_Mixer.config and Faderfox_MX12_Mixer.columns."""

import unittest
from collections.abc import Callable

import tests

# Keep tests imported first so tests/__init__.py adds remote_scripts/ to
# sys.path when `python3 -m unittest discover tests` runs from the repo root.
assert tests

from Faderfox_MX12_Mixer import config  # noqa: E402
from Faderfox_MX12_Mixer.columns import (  # noqa: E402
    Columns,
    select_column_tracks,
)


class FakeTrack:
    """Minimal stand-in for a Live Track object."""

    def __init__(self, name: str, is_grouped: bool = False) -> None:
        self.name = name
        self.is_grouped = is_grouped
        self.folded = False

    def __repr__(self) -> str:
        return f"FakeTrack({self.name!r}, grouped={self.is_grouped})"


class FakeSong:
    """Minimal stand-in for Live's Song object with observable track lists."""

    def __init__(self, tracks: list[FakeTrack], master_track: FakeTrack) -> None:
        self.tracks = list(tracks)
        self.master_track = master_track
        self._tracks_listeners: list[Callable[[], None]] = []
        self._visible_tracks_listeners: list[Callable[[], None]] = []

    def add_tracks_listener(self, cb: Callable[[], None]) -> None:
        self._tracks_listeners.append(cb)

    def remove_tracks_listener(self, cb: Callable[[], None]) -> None:
        self._tracks_listeners.remove(cb)

    def tracks_has_listener(self, cb: Callable[[], None]) -> bool:
        return cb in self._tracks_listeners

    def add_visible_tracks_listener(self, cb: Callable[[], None]) -> None:
        self._visible_tracks_listeners.append(cb)

    def remove_visible_tracks_listener(self, cb: Callable[[], None]) -> None:
        self._visible_tracks_listeners.remove(cb)

    def visible_tracks_has_listener(self, cb: Callable[[], None]) -> bool:
        return cb in self._visible_tracks_listeners

    def notify_tracks(self) -> None:
        for cb in list(self._tracks_listeners):
            cb()

    def notify_visible_tracks(self) -> None:
        for cb in list(self._visible_tracks_listeners):
            cb()


class MixerConfigTests(unittest.TestCase):
    def test_default_config_is_valid_and_leaves_unclaimed_ccs_free(self):
        cfg, errors = config.load_config()
        self.assertEqual(errors, [])
        self.assertEqual(cfg.midi_channel, 2)
        self.assertEqual(cfg.midi_channel_index, 1)
        self.assertEqual(cfg.num_track_columns, 11)
        self.assertEqual(cfg.fader_ccs, tuple(range(25, 37)))
        self.assertEqual(cfg.send_a_ccs, tuple(range(1, 12)))
        self.assertEqual(cfg.send_b_ccs, tuple(range(13, 24)))
        self.assertEqual(cfg.mute_button_ccs, tuple(range(37, 48)))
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
            *cfg.select_button_ccs,
            cfg.recall_push_cc,
        }
        for unclaimed_cc in (12, 24, 48, 61):
            self.assertNotIn(unclaimed_cc, claimed)

    def test_invalid_values_fall_back_to_defaults_with_errors(self):
        bad_cases = [
            {"MIDI_CHANNEL": 0},
            {"MIDI_CHANNEL": 17},
            {"MIDI_CHANNEL": True},
            {"PICKUP_MODE": "snap"},
            {"FADER_CCS": (25, 26)},
            {"RECALL_PUSH_CC": 25},  # clashes with FADER_CCS
            {"LED_ON": 200},
            {"DOUBLE_PRESS_SECONDS": 0},
        ]
        for override in bad_cases:
            with self.subTest(override=override):
                cfg, errors = config.validate_config(override)
                self.assertEqual(cfg, config.DEFAULT_CONFIG)
                self.assertTrue(errors)


class ColumnsTests(unittest.TestCase):
    def test_five_top_level_tracks_pads_columns_six_to_eleven_with_none(self):
        tracks = [FakeTrack(f"T{i}") for i in range(1, 6)]
        master = FakeTrack("Master")

        cols = select_column_tracks(tracks, master, num_track_columns=11)

        self.assertEqual(len(cols), 12)
        self.assertEqual(cols[:5], tuple(tracks))
        self.assertEqual(cols[5:11], (None,) * 6)
        self.assertIs(cols[11], master)

    def test_more_than_eleven_top_level_tracks_truncates_and_excludes_group_children(
        self,
    ):
        group = FakeTrack("Drums", is_grouped=False)
        kick = FakeTrack("Kick", is_grouped=True)
        snare = FakeTrack("Snare", is_grouped=True)
        others = [FakeTrack(f"T{i}") for i in range(2, 14)]
        master = FakeTrack("Master")

        cols = select_column_tracks(
            [group, kick, snare, *others], master, num_track_columns=11
        )

        self.assertIs(cols[0], group)
        self.assertIs(cols[1], others[0])
        self.assertIs(cols[10], others[9])
        self.assertIs(cols[11], master)
        self.assertNotIn(kick, cols)
        self.assertNotIn(snare, cols)

    def test_folding_or_unfolding_group_does_not_change_columns_or_fire_callback(self):
        group = FakeTrack("Drums", is_grouped=False)
        kick = FakeTrack("Kick", is_grouped=True)
        bass = FakeTrack("Bass", is_grouped=False)
        master = FakeTrack("Master")
        song = FakeSong([group, kick, bass], master)

        rebuilds: list[int] = []
        columns = Columns(song, on_rebuild=lambda: rebuilds.append(1))
        self.assertIs(columns.column_for_index(0), group)
        self.assertIs(columns.column_for_index(1), bass)

        # Folding or unfolding a group notifies visible_tracks, not tracks,
        # and never changes which Top-level Track is in Column 2.
        group.folded = True
        song.notify_visible_tracks()
        group.folded = False
        song.notify_visible_tracks()

        self.assertIs(columns.column_for_index(1), bass)
        self.assertEqual(len(rebuilds), 0)

    def test_reordering_adding_deleting_and_grouping_tracks_notifies_callbacks(self):
        t1 = FakeTrack("T1")
        t2 = FakeTrack("T2")
        t3 = FakeTrack("T3")
        master = FakeTrack("Master")
        song = FakeSong([t1, t2, t3], master)

        events: list[tuple[str | None, ...]] = []
        columns = Columns(
            song,
            on_rebuild=lambda: events.append(
                tuple(t.name if t is not None else None for t in columns.tracks[:3])
            ),
        )

        # Reorder T1 and T2
        song.tracks = [t2, t1, t3]
        song.notify_tracks()
        self.assertEqual(events[-1], ("T2", "T1", "T3"))

        # Delete T1
        song.tracks = [t2, t3]
        song.notify_tracks()
        self.assertEqual(events[-1], ("T2", "T3", None))

        # Group T3 inside a new Group Track
        grp = FakeTrack("Group")
        t3.is_grouped = True
        song.tracks = [t2, grp, t3]
        song.notify_tracks()
        self.assertEqual(events[-1], ("T2", "Group", None))

        # Regrouping where only visible_tracks fires still updates Columns
        t3.is_grouped = False
        song.notify_visible_tracks()
        self.assertEqual(events[-1], ("T2", "Group", "T3"))
        self.assertEqual(len(events), 4)

    def test_index_for_track_returns_column_or_none(self):
        t1 = FakeTrack("T1")
        child = FakeTrack("Child", is_grouped=True)
        outside = FakeTrack("Return A")
        master = FakeTrack("Master")
        song = FakeSong([t1, child], master)

        columns = Columns(song)
        self.assertEqual(columns.index_for_track(t1), 0)
        self.assertEqual(columns.index_for_track(master), 11)
        self.assertIsNone(columns.index_for_track(child))
        self.assertIsNone(columns.index_for_track(outside))
        self.assertIsNone(columns.index_for_track(None))

    def test_callback_exception_is_logged_and_not_raised(self):
        t1 = FakeTrack("T1")
        t2 = FakeTrack("T2")
        master = FakeTrack("Master")
        song = FakeSong([t1], master)
        logged: list[str] = []

        def broken_callback() -> None:
            raise RuntimeError("boom")

        columns = Columns(song, on_rebuild=broken_callback, log_error=logged.append)
        song.tracks = [t1, t2]
        song.notify_tracks()

        self.assertEqual(len(logged), 1)
        self.assertIn("boom", logged[0])
        self.assertIs(columns.column_for_index(1), t2)

    def test_disconnect_removes_all_song_listeners(self):
        song = FakeSong([FakeTrack("T1")], FakeTrack("Master"))
        columns = Columns(song)
        self.assertEqual(len(song._tracks_listeners), 1)
        self.assertEqual(len(song._visible_tracks_listeners), 1)

        columns.disconnect()
        self.assertEqual(len(song._tracks_listeners), 0)
        self.assertEqual(len(song._visible_tracks_listeners), 0)


if __name__ == "__main__":
    unittest.main()
