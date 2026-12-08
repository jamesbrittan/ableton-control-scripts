"""Unit tests for OXI_E16_Selected.overbridge."""

import unittest

import tests

# Keep tests imported first so tests/__init__.py adds remote_scripts/ to
# sys.path when `python3 -m unittest discover tests` runs from the repo root.
assert tests

from OXI_E16_Selected.overbridge import (  # noqa: E402
    collect_voice_candidates,
    find_host_track,
    host_plugin_parameters,
    parameter_prefix,
    voice_name,
)
from OXI_E16_Selected.tags import Tag  # noqa: E402


class _StubParam:
    def __init__(self, name: str):
        self.name = name

    def __repr__(self) -> str:
        return f"_StubParam({self.name!r})"


class _StubDevice:
    def __init__(self, class_name: str, names: tuple[str, ...] = ()):
        self.class_name = class_name
        # Index 0 is always Device On on a Live device.
        self.parameters = (_StubParam("Device On"), *(_StubParam(n) for n in names))


class _StubTrack:
    def __init__(self, name: str, devices: tuple[_StubDevice, ...] = ()):
        self.name = name
        self.devices = devices


class _InvalidLiveObj:
    """Mimics a deleted Boost.Python Live object: not None, yet == None."""

    def __eq__(self, other: object) -> bool:
        return other is None


def _host(*names: str) -> _StubTrack:
    return _StubTrack("Overbridge", (_StubDevice("PluginDevice", names),))


class FindHostTrackTests(unittest.TestCase):
    def test_finds_track_ignoring_case_and_padding(self):
        host = _StubTrack(" overbridge ")
        tracks = [_StubTrack("Drums"), host]
        self.assertIs(find_host_track(tracks, "Overbridge"), host)

    def test_returns_none_when_missing_or_invalid(self):
        self.assertIsNone(find_host_track([_StubTrack("Drums")], "Overbridge"))
        self.assertIsNone(find_host_track([_InvalidLiveObj()], "Overbridge"))
        self.assertIsNone(find_host_track([], "Overbridge"))


class VoiceNameTests(unittest.TestCase):
    def test_prefix_including_space_gives_voice_name(self):
        self.assertEqual(voice_name(_StubTrack("ST Kick"), "ST "), "Kick")
        self.assertEqual(voice_name(_StubTrack("ST  Snare "), "ST "), "Snare")

    def test_other_tracks_are_not_voices(self):
        for name in ("STR Lead", "st Kick", "Kick", "ST ", "ST   ", ""):
            self.assertIsNone(voice_name(_StubTrack(name), "ST "), name)

    def test_invalid_track_or_empty_prefix(self):
        self.assertIsNone(voice_name(_InvalidLiveObj(), "ST "))
        self.assertIsNone(voice_name(_StubTrack("ST Kick"), ""))


class ParameterPrefixTests(unittest.TestCase):
    def test_voice_without_entry_uses_its_own_name(self):
        self.assertEqual(parameter_prefix("Kick", {}), "Kick")

    def test_entry_found_ignoring_case(self):
        self.assertEqual(parameter_prefix("kick", {"Kick": "T1"}), "T1")


class HostPluginParametersTests(unittest.TestCase):
    def test_skips_device_on_and_non_plugin_devices(self):
        host = _StubTrack(
            "Overbridge",
            (
                _StubDevice("Eq8", ("Gain",)),
                _StubDevice("PluginDevice", ("T1 Cutoff", "T1 Reso")),
                _StubDevice("AuPluginDevice", ("T2 Cutoff",)),
            ),
        )
        names = [p.name for p in host_plugin_parameters(host)]
        self.assertEqual(names, ["T1 Cutoff", "T1 Reso", "T2 Cutoff"])

    def test_bad_host_gives_nothing(self):
        self.assertEqual(host_plugin_parameters(_InvalidLiveObj()), [])
        self.assertEqual(host_plugin_parameters(None), [])


class CollectVoiceCandidatesTests(unittest.TestCase):
    def test_matches_voice_parameters_in_configured_order(self):
        host = _host("Kick Cutoff", "Snare Cutoff", "kick: Reso", "Kick-Drive")
        candidates, problems = collect_voice_candidates(
            _StubTrack("ST Kick"), host, "ST ", {}
        )
        self.assertEqual(problems, [])
        self.assertEqual(
            [(p.name, tag) for p, tag in candidates],
            [
                ("Kick Cutoff", Tag(number=None, name="Cutoff")),
                ("kick: Reso", Tag(number=None, name="Reso")),
                ("Kick-Drive", Tag(number=None, name="Drive")),
            ],
        )

    def test_voice_table_maps_to_another_prefix(self):
        host = _host("T1 Cutoff", "T10 Cutoff")
        candidates, problems = collect_voice_candidates(
            _StubTrack("ST Kick"), host, "ST ", {"Kick": "T1"}
        )
        self.assertEqual(problems, [])
        self.assertEqual([p.name for p, _ in candidates], ["T1 Cutoff"])

    def test_st_t_number_track_name_matches_overbridge_names(self):
        host = _host(
            "T1 Filter Frequency", "T10 Filter Frequency", "T2 Filter Frequency"
        )
        candidates, problems = collect_voice_candidates(
            _StubTrack("ST T1"), host, "ST ", {}
        )
        self.assertEqual(problems, [])
        self.assertEqual(
            [(p.name, t.name) for p, t in candidates],
            [("T1 Filter Frequency", "Filter Frequency")],
        )

    def test_first_word_of_voice_name_is_a_fallback_prefix(self):
        host = _host("T1 Filter Frequency", "T10 Filter Frequency", "Kick Drive")
        candidates, problems = collect_voice_candidates(
            _StubTrack("ST T1 Kick"), host, "ST ", {}
        )
        self.assertEqual(problems, [])
        self.assertEqual(
            [(p.name, t.name) for p, t in candidates],
            [("T1 Filter Frequency", "Filter Frequency")],
        )

    def test_whole_voice_name_wins_over_first_word(self):
        host = _host("T1 Cutoff", "T1 Kick Cutoff")
        candidates, _ = collect_voice_candidates(
            _StubTrack("ST T1 Kick"), host, "ST ", {}
        )
        self.assertEqual([t.name for _, t in candidates], ["Cutoff"])

    def test_prefix_must_end_at_a_separator(self):
        host = _host("Kicker Cutoff", "Kick")
        candidates, problems = collect_voice_candidates(
            _StubTrack("ST Kick"), host, "ST ", {}
        )
        self.assertEqual(candidates, [])
        self.assertEqual(len(problems), 1)

    def test_not_a_voice_track_does_nothing(self):
        candidates, problems = collect_voice_candidates(
            _StubTrack("Bass"), _host("Bass Cutoff"), "ST ", {}
        )
        self.assertEqual((candidates, problems), ([], []))

    def test_missing_host_reports_a_problem(self):
        candidates, problems = collect_voice_candidates(
            _StubTrack("ST Kick"), None, "ST ", {}
        )
        self.assertEqual(candidates, [])
        self.assertIn("no Overbridge Host Track", problems[0])

    def test_no_match_lists_available_names(self):
        host = _host("A", "B")
        _, problems = collect_voice_candidates(_StubTrack("ST Kick"), host, "ST ", {})
        self.assertIn("'A', 'B'", problems[0])

    def test_unconfigured_plugin_points_at_configure(self):
        _, problems = collect_voice_candidates(
            _StubTrack("ST Kick"), _host(), "ST ", {}
        )
        self.assertIn("Configure", problems[0])

    def test_long_name_list_is_truncated(self):
        host = _host(*(f"P{i}" for i in range(30)))
        _, problems = collect_voice_candidates(_StubTrack("ST Kick"), host, "ST ", {})
        self.assertIn("...", problems[0])
        self.assertNotIn("P29", problems[0])


if __name__ == "__main__":
    unittest.main()
