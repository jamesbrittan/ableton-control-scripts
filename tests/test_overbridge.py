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
    read_mode_name,
    toggle_amp_mode_for_encoder,
    voice_name,
)
from OXI_E16_Selected.config import DEFAULT_CONFIG  # noqa: E402
from OXI_E16_Selected.labels import make_label  # noqa: E402
from OXI_E16_Selected.tags import Tag  # noqa: E402


class _StubParam:
    def __init__(self, name: str):
        self.name = name

    def __repr__(self) -> str:
        return f"_StubParam({self.name!r})"


class _ModeParam(_StubParam):
    """A quantised parameter such as 'T1 Amp Mode'."""

    def __init__(self, name: str, value: float, items=("AHD", "ADSR")):
        super().__init__(name)
        self.value = value
        self.value_items = items


class _StubDevice:
    def __init__(self, class_name: str, names: tuple = ()):
        self.class_name = class_name
        # Index 0 is always Device On on a Live device. A str becomes a plain
        # parameter; anything else is used as given.
        self.parameters = (
            _StubParam("Device On"),
            *(_StubParam(n) if isinstance(n, str) else n for n in names),
        )


class _StubTrack:
    def __init__(self, name: str, devices: tuple[_StubDevice, ...] = ()):
        self.name = name
        self.devices = devices


class _InvalidLiveObj:
    """Mimics a deleted Boost.Python Live object: not None, yet == None."""

    def __eq__(self, other: object) -> bool:
        return other is None


def _host(*names) -> _StubTrack:
    return _StubTrack("Overbridge", (_StubDevice("PluginDevice", names),))


class FindHostTrackTests(unittest.TestCase):
    def test_finds_track_ignoring_case_and_padding(self):
        host = _StubTrack(" overbridge ")
        tracks = [_StubTrack("Drums"), host]
        self.assertIs(find_host_track(tracks, "Overbridge"), host)

    def test_ignores_live_hash_or_track_number_prefix(self):
        for label in ("# Overbridge", "#Overbridge", "4 Overbridge", "12-Overbridge"):
            with self.subTest(label=label):
                host = _StubTrack(label)
                self.assertIs(find_host_track([host], "Overbridge"), host)

    def test_returns_none_when_missing_or_invalid(self):
        self.assertIsNone(find_host_track([_StubTrack("Drums")], "Overbridge"))
        self.assertIsNone(find_host_track([_InvalidLiveObj()], "Overbridge"))
        self.assertIsNone(find_host_track([], "Overbridge"))


class VoiceNameTests(unittest.TestCase):
    def test_prefix_including_space_gives_voice_name(self):
        self.assertEqual(voice_name(_StubTrack("ST Kick"), "ST "), "Kick")
        self.assertEqual(voice_name(_StubTrack("ST  Snare "), "ST "), "Snare")

    def test_ignores_live_hash_or_track_number_prefix(self):
        for label in (
            "# ST T1 Kick",
            "#ST T1 Kick",
            "#-ST T1 Kick",
            "4 ST T1 Kick",
            "12-ST T1 Kick",
            "4. ST T1 Kick",
        ):
            with self.subTest(label=label):
                self.assertEqual(voice_name(_StubTrack(label), "ST "), "T1 Kick")

    def test_custom_hash_prefix_still_matches_literally(self):
        self.assertEqual(voice_name(_StubTrack("# Kick"), "# "), "Kick")

    def test_other_tracks_are_not_voices(self):
        for name in (
            "STR Lead",
            "st Kick",
            "Kick",
            "ST ",
            "ST   ",
            "# ST ",
            "4 STR Lead",
            "4 ",
            "",
        ):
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
        candidates, problems, _ = collect_voice_candidates(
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
        candidates, problems, _ = collect_voice_candidates(
            _StubTrack("ST Kick"), host, "ST ", {"Kick": "T1"}
        )
        self.assertEqual(problems, [])
        self.assertEqual([p.name for p, _ in candidates], ["T1 Cutoff"])

    def test_st_t_number_track_name_matches_overbridge_names(self):
        host = _host(
            "T1 Filter Frequency", "T10 Filter Frequency", "T2 Filter Frequency"
        )
        candidates, problems, _ = collect_voice_candidates(
            _StubTrack("ST T1"), host, "ST ", {}
        )
        self.assertEqual(problems, [])
        self.assertEqual(
            [(p.name, t.name) for p, t in candidates],
            [("T1 Filter Frequency", "Filter Frequency")],
        )

    def test_first_word_of_voice_name_is_a_fallback_prefix(self):
        host = _host("T1 Filter Frequency", "T10 Filter Frequency", "Kick Drive")
        candidates, problems, _ = collect_voice_candidates(
            _StubTrack("ST T1 Kick"), host, "ST ", {}
        )
        self.assertEqual(problems, [])
        self.assertEqual(
            [(p.name, t.name) for p, t in candidates],
            [("T1 Filter Frequency", "Filter Frequency")],
        )

    def test_whole_voice_name_wins_over_first_word(self):
        host = _host("T1 Cutoff", "T1 Kick Cutoff")
        candidates, _, _ = collect_voice_candidates(
            _StubTrack("ST T1 Kick"), host, "ST ", {}
        )
        self.assertEqual([t.name for _, t in candidates], ["Cutoff"])

    def test_prefix_must_end_at_a_separator(self):
        host = _host("Kicker Cutoff", "Kick")
        candidates, problems, _ = collect_voice_candidates(
            _StubTrack("ST Kick"), host, "ST ", {}
        )
        self.assertEqual(candidates, [])
        self.assertEqual(len(problems), 1)

    def test_not_a_voice_track_does_nothing(self):
        candidates, problems, _ = collect_voice_candidates(
            _StubTrack("Bass"), _host("Bass Cutoff"), "ST ", {}
        )
        self.assertEqual((candidates, problems), ([], []))

    def test_missing_host_reports_a_problem(self):
        candidates, problems, _ = collect_voice_candidates(
            _StubTrack("ST Kick"), None, "ST ", {}
        )
        self.assertEqual(candidates, [])
        self.assertIn("no Overbridge Host Track", problems[0])

    def test_no_match_lists_available_names(self):
        host = _host("A", "B")
        _, problems, _ = collect_voice_candidates(_StubTrack("ST Kick"), host, "ST ", {})
        self.assertIn("'A', 'B'", problems[0])

    def test_unconfigured_plugin_points_at_configure(self):
        _, problems, _ = collect_voice_candidates(
            _StubTrack("ST Kick"), _host(), "ST ", {}
        )
        self.assertIn("Configure", problems[0])

    def test_long_name_list_is_truncated(self):
        host = _host(*(f"P{i}" for i in range(30)))
        _, problems, _ = collect_voice_candidates(_StubTrack("ST Kick"), host, "ST ", {})
        self.assertIn("...", problems[0])
        self.assertNotIn("P29", problems[0])


_RULES = {
    "Amp Mode": {
        "AHD": ("Amp Sustain Level", "Amp Release Time"),
        "ADSR": ("Amp Hold Time",),
    }
}


def _amp_host(mode: _ModeParam) -> _StubTrack:
    return _host(
        "T1 Amp Attack Time",
        "T1 Amp Decay Time",
        "T1 Amp Hold Time",
        "T1 Amp Sustain Level",
        "T1 Amp Release Time",
        mode,
        "T2 Amp Hold Time",
    )


class ModeRuleTests(unittest.TestCase):
    def _labels(self, mode, rules=_RULES):
        result = collect_voice_candidates(
            _StubTrack("ST T1"), _amp_host(mode), "ST ", {}, rules
        )
        return result, [tag.name for _, tag in result.candidates]

    def test_ahd_mode_shows_hold_and_never_maps_the_mode_parameter(self):
        mode = _ModeParam("T1 Amp Mode", 0)
        result, labels = self._labels(mode)
        self.assertEqual(labels, ["Amp Attack Time", "Amp Decay Time", "Amp Hold Time"])
        self.assertEqual(result.mode_parameters, [mode])
        self.assertEqual(result.problems, [])

    def test_adsr_mode_hides_hold(self):
        _, labels = self._labels(_ModeParam("T1 Amp Mode", 1))
        self.assertEqual(
            labels,
            [
                "Amp Attack Time",
                "Amp Decay Time",
                "Amp Sustain Level",
                "Amp Release Time",
            ],
        )

    def test_names_and_modes_ignore_case(self):
        rules = {"amp mode": {"adsr": ("amp hold time",)}}
        _, labels = self._labels(_ModeParam("T1 Amp Mode", 1), rules)
        self.assertNotIn("Amp Hold Time", labels)

    def test_unknown_mode_name_hides_nothing(self):
        result, labels = self._labels(_ModeParam("T1 Amp Mode", 1, ("A", "B")))
        self.assertIn("Amp Hold Time", labels)
        self.assertIn("Amp Sustain Level", labels)
        self.assertIn("'B'", result.problems[0])

    def test_unreadable_mode_shows_everything_and_reports(self):
        mode = _ModeParam("T1 Amp Mode", 5)  # index outside value_items
        result, labels = self._labels(mode)
        self.assertIn("Amp Hold Time", labels)
        self.assertEqual(len(result.problems), 1)

    def test_no_rules_leaves_mode_parameter_mapped(self):
        _, labels = self._labels(_ModeParam("T1 Amp Mode", 1), {})
        self.assertIn("Amp Mode", labels)

    def test_other_voices_mode_is_not_used(self):
        result = collect_voice_candidates(
            _StubTrack("ST T2"), _amp_host(_ModeParam("T1 Amp Mode", 1)), "ST ", {}, _RULES
        )
        self.assertEqual([t.name for _, t in result.candidates], ["Amp Hold Time"])
        self.assertEqual(result.mode_parameters, [])


class ParameterOrderTests(unittest.TestCase):
    ORDER = ("Cutoff", "Reso", "Drive")

    def _labels(self, host, order=ORDER):
        result = collect_voice_candidates(
            _StubTrack("ST T1"), host, "ST ", {}, None, order
        )
        return [t.name for _, t in result.candidates]

    def test_follows_the_order_list_whatever_order_live_lists_them(self):
        host = _host("T1 Drive", "T1 cutoff", "T1 Reso")
        self.assertEqual(self._labels(host), ["cutoff", "Reso", "Drive"])

    def test_unlisted_parameters_follow_in_live_order(self):
        host = _host("T1 Zed", "T1 Drive", "T1 Alpha", "T1 Cutoff")
        self.assertEqual(self._labels(host), ["Cutoff", "Drive", "Zed", "Alpha"])

    def test_empty_order_keeps_live_order(self):
        host = _host("T1 Drive", "T1 Cutoff")
        self.assertEqual(self._labels(host, ()), ["Drive", "Cutoff"])

    def test_order_applies_after_hiding_by_mode(self):
        host = _host("T1 Amp Hold Time", "T1 Amp Attack Time", _ModeParam("T1 Amp Mode", 1))
        result = collect_voice_candidates(
            _StubTrack("ST T1"),
            host,
            "ST ",
            {},
            _RULES,
            ("Amp Attack Time", "Amp Hold Time"),
        )
        self.assertEqual([t.name for _, t in result.candidates], ["Amp Attack Time"])


class ReadModeNameTests(unittest.TestCase):
    def test_uses_value_items(self):
        self.assertEqual(read_mode_name(_ModeParam("m", 1.0)), "ADSR")

    def test_falls_back_to_str_for_value(self):
        param = _ModeParam("m", 1, items=())
        param.str_for_value = lambda value: "ADSR" if value == 1 else "AHD"
        self.assertEqual(read_mode_name(param), "ADSR")

    def test_continuous_parameter_skips_value_items_and_uses_str_for_value(self):
        class _ContinuousModeParam:
            value = 1.0
            is_quantized = False

            @property
            def value_items(self):
                raise RuntimeError("Only quantized parameters have value items")

            def str_for_value(self, value: float) -> str:
                return f"{value:.2f}"

        self.assertEqual(read_mode_name(_ContinuousModeParam()), "1.00")

    def test_none_when_unreadable(self):
        self.assertIsNone(read_mode_name(_StubParam("m")))
        self.assertIsNone(read_mode_name(_ModeParam("m", 3)))


class DefaultOverbridgeLabelsTests(unittest.TestCase):
    def test_default_short_names_produce_clean_labels_for_both_modes(self):
        class _ContinuousMode(_StubParam):
            is_quantized = False

            def __init__(self, name: str, value: float):
                super().__init__(name)
                self.value = value

            def str_for_value(self, value: float) -> str:
                return f"{value:.2f}"

        names = (
            "T1 Filter Frequency",
            "T1 Filter Resonance",
            "T1 Filter Env. Depth",
            "T1 Filter Decay Time",
            "T1 Amp Attack Time",
            "T1 Amp Decay Time",
            "T1 Amp Hold Time",
            "T1 Amp Sustain Level",
            "T1 Amp Release Time",
            "T1 LFO1 Depth",
        )
        short_names = DEFAULT_CONFIG.short_names_dict()

        ahd = collect_voice_candidates(
            _StubTrack("ST T1 Kick"),
            _host(*names, _ContinuousMode("T1 Amp Mode", 0.0)),
            DEFAULT_CONFIG.overbridge_voice_track_prefix,
            DEFAULT_CONFIG.overbridge_voices_dict(),
            DEFAULT_CONFIG.overbridge_modes_dict(),
            DEFAULT_CONFIG.overbridge_parameter_order,
        )
        self.assertEqual(ahd.problems, [])
        self.assertEqual(
            [make_label(tag.name, short_names) for _, tag in ahd.candidates],
            ["Freq", "Res", "Fdep", "Fdec", "Attk", "Dec", "Hold", "LFO"],
        )

        adsr = collect_voice_candidates(
            _StubTrack("ST T1 Kick"),
            _host(*names, _ContinuousMode("T1 Amp Mode", 1.0)),
            DEFAULT_CONFIG.overbridge_voice_track_prefix,
            DEFAULT_CONFIG.overbridge_voices_dict(),
            DEFAULT_CONFIG.overbridge_modes_dict(),
            DEFAULT_CONFIG.overbridge_parameter_order,
        )
        self.assertEqual(adsr.problems, [])
        self.assertEqual(
            [make_label(tag.name, short_names) for _, tag in adsr.candidates[:8]],
            ["Freq", "Res", "Fdep", "Fdec", "Attk", "Dec", "Sust", "Rel"],
        )


class ToggleAmpModeTests(unittest.TestCase):
    class _WritableModeParam:
        def __init__(
            self,
            name: str = "T1 Amp Mode",
            value: float = 0.0,
            *,
            param_min: float = 0.0,
            param_max: float = 1.0,
            is_enabled: bool = True,
        ):
            self.name = name
            self.value = value
            self.min = param_min
            self.max = param_max
            self.is_enabled = is_enabled

    def test_pressing_hold_flips_ahd_to_adsr(self):
        mode = self._WritableModeParam("T1 Amp Mode", 0.0)
        toggled, problem = toggle_amp_mode_for_encoder(
            7, {7: "Amp Hold Time"}, [mode]
        )
        self.assertEqual((toggled, problem), (True, None))
        self.assertEqual(mode.value, 1.0)

    def test_pressing_sust_flips_adsr_to_ahd(self):
        mode = self._WritableModeParam("T2 Amp Mode", 1.0)
        toggled, problem = toggle_amp_mode_for_encoder(
            7, {7: "Amp Sustain Level"}, [mode]
        )
        self.assertEqual((toggled, problem), (True, None))
        self.assertEqual(mode.value, 0.0)

    def test_works_on_any_encoder_position(self):
        mode = self._WritableModeParam("T1 Amp Mode", 0.0)
        toggled, problem = toggle_amp_mode_for_encoder(
            8, {1: "Drive", 8: "Amp Hold Time"}, [mode]
        )
        self.assertEqual((toggled, problem), (True, None))
        self.assertEqual(mode.value, 1.0)

    def test_pressing_other_encoders_does_nothing(self):
        mode = self._WritableModeParam("T1 Amp Mode", 0.0)
        for enc, names in (
            (1, {1: "Filter Frequency", 7: "Amp Hold Time"}),
            (8, {7: "Amp Hold Time", 8: "Amp Release Time"}),
            (7, {}),
        ):
            with self.subTest(enc=enc, names=names):
                toggled, problem = toggle_amp_mode_for_encoder(enc, names, [mode])
                self.assertEqual((toggled, problem), (False, None))
                self.assertEqual(mode.value, 0.0)

    def test_missing_or_disabled_mode_param_reports_problem(self):
        toggled, problem = toggle_amp_mode_for_encoder(7, {7: "Amp Hold Time"}, [])
        self.assertFalse(toggled)
        self.assertIsNotNone(problem)

        disabled = self._WritableModeParam("T1 Amp Mode", 0.0, is_enabled=False)
        toggled, problem = toggle_amp_mode_for_encoder(
            7, {7: "Amp Hold Time"}, [disabled]
        )
        self.assertFalse(toggled)
        self.assertIn("disabled", problem or "")
        self.assertEqual(disabled.value, 0.0)

    def test_write_exception_is_caught_and_reported(self):
        class _ReadOnlyModeParam:
            name = "T1 Amp Mode"
            min = 0.0
            max = 1.0
            is_enabled = True

            @property
            def value(self) -> float:
                return 0.0

            @value.setter
            def value(self, _new: float) -> None:
                raise RuntimeError("locked")

        toggled, problem = toggle_amp_mode_for_encoder(
            7, {7: "Amp Hold Time"}, [_ReadOnlyModeParam()]
        )
        self.assertFalse(toggled)
        self.assertIn("locked", problem or "")


if __name__ == "__main__":
    unittest.main()
