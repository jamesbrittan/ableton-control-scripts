"""Unit tests for OXI_E16_Selected.mapping."""

import unittest

import tests

# Keep tests imported first so tests/__init__.py adds remote_scripts/ to
# sys.path when `python3 -m unittest discover tests` runs from the repo root.
assert tests

from OXI_E16_Selected.config import DEFAULT_CONFIG  # noqa: E402
from OXI_E16_Selected.mapping import (  # noqa: E402
    apply_encoder_plan,
    build_encoder_plan,
    collect_tagged_candidates,
    resolve_push_target_track,
    resolve_return_mirror_track,
)
from OXI_E16_Selected.tags import Tag  # noqa: E402


class _StubParam:
    def __init__(self, name: str):
        self.name = name

    def __repr__(self) -> str:
        return f"_StubParam({self.name!r})"


class _StubDevice:
    def __init__(
        self,
        name: str,
        *,
        can_have_chains: bool = False,
        macros: tuple[_StubParam, ...] = (),
        trailing_params: tuple[_StubParam, ...] = (),
        visible_macro_count: int | None = None,
        chains: tuple["_StubChain", ...] = (),
    ):
        self.name = name
        self.can_have_chains = can_have_chains
        # Index 0 is always Device On on a Live device.
        self.parameters = (_StubParam("Device On"), *macros, *trailing_params)
        if visible_macro_count is not None:
            self.visible_macro_count = visible_macro_count
        self.chains = chains


class _StubChain:
    def __init__(self, devices: tuple[_StubDevice, ...] = ()):
        self.devices = devices


class _StubMixer:
    def __init__(self, sends: tuple[_StubParam, ...] = ()):
        self.sends = sends


class _StubTrack:
    def __init__(
        self,
        name: str,
        *,
        devices: tuple[_StubDevice, ...] = (),
        sends: tuple[_StubParam, ...] | None = (),
        track_id: int | None = None,
        is_grouped: bool = False,
    ):
        self.name = name
        self.devices = devices
        self.mixer_device = _StubMixer(sends or ()) if sends is not None else None
        self._track_id = track_id if track_id is not None else id(self)
        self.is_grouped = is_grouped

    def __eq__(self, other: object) -> bool:
        if isinstance(other, _StubTrack):
            return self._track_id == other._track_id
        return False


class _InvalidLiveObj:
    """Mimics a deleted Boost.Python Live object: not None, yet == None."""

    def __eq__(self, other: object) -> bool:
        return other is None


class _StubEncoder:
    def __init__(self):
        self.connected_param = None
        self.release_calls = 0
        self.sent_values: list[tuple[int, bool]] = []

    def connect_to(self, param) -> None:
        self.connected_param = param

    def release_parameter(self) -> None:
        self.connected_param = None
        self.release_calls += 1

    def send_value(self, value: int, force: bool = False) -> None:
        self.sent_values.append((value, force))


class CollectTaggedCandidatesTests(unittest.TestCase):
    def test_walk_order_includes_nested_racks_and_skips_plain_devices(self):
        p_outer_1 = _StubParam("!Outer 1")
        p_inner = _StubParam("!Inner")
        p_outer_2 = _StubParam("!Outer 2")
        p_plain = _StubParam("!Not A Rack")

        inner_rack = _StubDevice(
            "Inner Rack",
            can_have_chains=True,
            macros=(p_inner,),
            visible_macro_count=1,
        )
        outer_rack = _StubDevice(
            "Outer Rack",
            can_have_chains=True,
            macros=(p_outer_1, _StubParam("Untagged")),
            visible_macro_count=2,
            chains=(_StubChain(devices=(inner_rack,)),),
        )
        plain_device = _StubDevice(
            "EQ Eight",
            can_have_chains=False,
            macros=(p_plain,),
        )
        second_rack = _StubDevice(
            "Second Rack",
            can_have_chains=True,
            macros=(p_outer_2,),
            visible_macro_count=1,
        )
        track = _StubTrack("Synth", devices=(plain_device, outer_rack, second_rack))

        found = collect_tagged_candidates(track, "!")
        self.assertEqual([p for p, _ in found], [p_outer_1, p_inner, p_outer_2])

    def test_visible_macro_count_hides_hidden_macros_and_chain_selector(self):
        p_visible = _StubParam("!Visible")
        p_hidden = _StubParam("!Hidden")
        p_chain_sel = _StubParam("!Chain Selector")
        rack = _StubDevice(
            "Rack",
            can_have_chains=True,
            macros=(p_visible, p_hidden),
            trailing_params=(p_chain_sel,),
            visible_macro_count=1,
        )
        track = _StubTrack("Drums", devices=(rack,))

        found = collect_tagged_candidates(track, "!")
        self.assertEqual([p for p, _ in found], [p_visible])

    def test_fallback_when_visible_macro_count_missing(self):
        p_macro = _StubParam("!HPF")
        rack = _StubDevice("Legacy Rack", can_have_chains=True, macros=(p_macro,))
        track = _StubTrack("Bass", devices=(rack,))

        found = collect_tagged_candidates(track, "!")
        self.assertEqual([p for p, _ in found], [p_macro])

    def test_handles_none_and_invalid_live_objects_silently(self):
        self.assertEqual(collect_tagged_candidates(None, "!"), [])
        self.assertEqual(collect_tagged_candidates(_InvalidLiveObj(), "!"), [])


class BuildAndApplyEncoderPlanTests(unittest.TestCase):
    def test_extra_candidates_fill_free_selected_encoders_after_rack_tags(self):
        p_tagged = _StubParam("!Rack Tag")
        p_numbered = _StubParam("!2 Numbered")
        extra_a = _StubParam("Kick Cutoff")
        extra_b = _StubParam("Kick Reso")
        track = _StubTrack(
            "ST Kick",
            devices=(
                _StubDevice(
                    "FX",
                    can_have_chains=True,
                    macros=(p_tagged, p_numbered),
                    visible_macro_count=2,
                ),
            ),
        )

        plan = build_encoder_plan(
            DEFAULT_CONFIG.sections,
            track,
            _StubTrack("Main"),
            "!",
            extra_selected_candidates=[
                (extra_a, Tag(number=None, name="Cutoff")),
                (extra_b, Tag(number=None, name="Reso")),
            ],
        )

        self.assertEqual(plan.parameters[1], p_tagged)
        self.assertEqual(plan.parameters[2], p_numbered)
        self.assertEqual(plan.parameters[3], extra_a)
        self.assertEqual(plan.parameters[4], extra_b)
        self.assertEqual(plan.source_names[3], "Cutoff")
        # Only the encoders filled from extra candidates are Overbridge ones.
        self.assertEqual(plan.overbridge_encoders, frozenset({3, 4}))

    def test_extra_candidates_ignored_when_main_track_selected(self):
        main = _StubTrack("Main")
        plan = build_encoder_plan(
            DEFAULT_CONFIG.sections,
            main,
            main,
            "!",
            extra_selected_candidates=[(_StubParam("X"), Tag(None, "X"))],
            main_selected_sections=DEFAULT_CONFIG.main_selected_sections,
        )
        self.assertEqual(plan.parameters, {})
        self.assertEqual(plan.overbridge_encoders, frozenset())

    def test_selected_tagged_main_tagged_and_sends_mapping(self):
        p_hpf = _StubParam("!HPF")
        p_lpf = _StubParam("!LPF")
        p_drive = _StubParam("!5 Drive")
        p_glue = _StubParam("!Glue")
        send_a = _StubParam("Send A")
        send_b = _StubParam("Send B")

        selected_track = _StubTrack(
            "Synth",
            devices=(
                _StubDevice(
                    "FX",
                    can_have_chains=True,
                    macros=(p_hpf, p_lpf, p_drive),
                    visible_macro_count=3,
                ),
            ),
            sends=(send_a, send_b),
        )
        main_track = _StubTrack(
            "Main",
            devices=(
                _StubDevice(
                    "Main Chain",
                    can_have_chains=True,
                    macros=(p_glue,),
                    visible_macro_count=1,
                ),
            ),
            sends=(),
        )

        plan = build_encoder_plan(
            sections=DEFAULT_CONFIG.sections,
            selected_track=selected_track,
            main_track=main_track,
            tag_prefix="!",
        )

        self.assertEqual(plan.warnings, ())
        self.assertEqual(
            plan.parameters,
            {
                1: p_hpf,
                2: p_lpf,
                5: p_drive,
                9: p_glue,
                13: send_a,
                14: send_b,
            },
        )

    def test_selecting_main_track_falls_back_to_main_section_without_alt_layout(self):
        p_glue = _StubParam("!Glue")
        # Distinct Python objects sharing the same underlying Live track ID
        # mimic Boost.Python wrapper equality (`==` is True, `is` is False).
        main_wrapper_a = _StubTrack(
            "Main",
            devices=(
                _StubDevice(
                    "Main Chain",
                    can_have_chains=True,
                    macros=(p_glue,),
                    visible_macro_count=1,
                ),
            ),
            sends=(),
            track_id=999,
        )
        main_wrapper_b = _StubTrack(
            "Main",
            devices=main_wrapper_a.devices,
            sends=(),
            track_id=999,
        )

        plan = build_encoder_plan(
            sections=DEFAULT_CONFIG.sections,
            selected_track=main_wrapper_a,
            main_track=main_wrapper_b,
            tag_prefix="!",
        )

        self.assertEqual(plan.parameters, {9: p_glue})
        self.assertTrue(plan.selected_is_main)

    def test_selecting_main_track_maps_all_16_macros_and_normal_mirrors_global_slots(
        self,
    ):
        macros = tuple(_StubParam(f"!M{i}") for i in range(1, 17))
        # Distinct wrappers with the same track_id check Boost.Python `==`.
        main_wrapper_a = _StubTrack(
            "Main",
            devices=(
                _StubDevice(
                    "Master Rack",
                    can_have_chains=True,
                    macros=macros,
                    visible_macro_count=16,
                ),
            ),
            sends=(),
            track_id=999,
        )
        main_wrapper_b = _StubTrack(
            "Main",
            devices=main_wrapper_a.devices,
            sends=(),
            track_id=999,
        )

        plan = build_encoder_plan(
            sections=DEFAULT_CONFIG.sections,
            selected_track=main_wrapper_a,
            main_track=main_wrapper_b,
            tag_prefix="!",
            main_selected_sections=DEFAULT_CONFIG.main_selected_sections,
            main_global_encoders=DEFAULT_CONFIG.main_global_encoders,
        )

        self.assertTrue(plan.selected_is_main)
        self.assertEqual(plan.warnings, ())
        self.assertEqual(plan.parameters, {i: macros[i - 1] for i in range(1, 17)})
        self.assertEqual(plan.source_names, {i: f"M{i}" for i in range(1, 17)})

        # Selecting a normal track mirrors Main's encoders 1-4 onto 9-12
        # without logging overflow warnings for macros 5-16.
        normal_track = _StubTrack("Drums")
        normal_plan = build_encoder_plan(
            sections=DEFAULT_CONFIG.sections,
            selected_track=normal_track,
            main_track=main_wrapper_b,
            tag_prefix="!",
            main_selected_sections=DEFAULT_CONFIG.main_selected_sections,
            main_global_encoders=DEFAULT_CONFIG.main_global_encoders,
        )
        self.assertFalse(normal_plan.selected_is_main)
        self.assertEqual(normal_plan.warnings, ())
        self.assertEqual(
            normal_plan.parameters,
            {9: macros[0], 10: macros[1], 11: macros[2], 12: macros[3]},
        )

        # Custom main_global_encoders mirrors any four Main Track slots (e.g. 1, 2, 5, 6).
        custom_plan = build_encoder_plan(
            sections=DEFAULT_CONFIG.sections,
            selected_track=normal_track,
            main_track=main_wrapper_b,
            tag_prefix="!",
            main_selected_sections=DEFAULT_CONFIG.main_selected_sections,
            main_global_encoders=(1, 2, 5, 6),
        )
        self.assertEqual(custom_plan.warnings, ())
        self.assertEqual(
            custom_plan.parameters,
            {9: macros[0], 10: macros[1], 11: macros[4], 12: macros[5]},
        )

    def test_full_layout_track_maps_all_16_macros_and_omits_main_and_sends(self):
        fx_macros = tuple(_StubParam(f"!F{i}") for i in range(1, 17))
        main_macros = tuple(_StubParam(f"!M{i}") for i in range(1, 17))
        send_a = _StubParam("Send A")
        send_b = _StubParam("Send B")

        fx_bus = _StubTrack(
            "FX Bus",
            devices=(
                _StubDevice(
                    "FX Rack",
                    can_have_chains=True,
                    macros=fx_macros,
                    visible_macro_count=16,
                ),
            ),
            sends=(send_a, send_b),
        )
        main_track = _StubTrack(
            "Main",
            devices=(
                _StubDevice(
                    "Main Rack",
                    can_have_chains=True,
                    macros=main_macros,
                    visible_macro_count=16,
                ),
            ),
            sends=(),
        )

        plan = build_encoder_plan(
            sections=DEFAULT_CONFIG.sections,
            selected_track=fx_bus,
            main_track=main_track,
            tag_prefix="!",
            return_tracks=(_StubTrack("A-Reverb"), _StubTrack("B-Delay")),
            main_selected_sections=DEFAULT_CONFIG.main_selected_sections,
            full_layout_tracks=DEFAULT_CONFIG.full_layout_tracks,
            main_global_encoders=DEFAULT_CONFIG.main_global_encoders,
        )

        self.assertFalse(plan.selected_is_main)
        self.assertEqual(plan.warnings, ())
        self.assertEqual(plan.parameters, {i: fx_macros[i - 1] for i in range(1, 17)})
        self.assertEqual(plan.source_names, {i: f"F{i}" for i in range(1, 17)})

    def test_return_track_mirrors_fx_bus_controls_while_ignoring_non_returns(self):
        fx_macros = tuple(_StubParam(f"!F{i}") for i in range(1, 17))
        fx_bus = _StubTrack(
            "# FX Bus",
            devices=(
                _StubDevice(
                    "FX Rack",
                    can_have_chains=True,
                    macros=fx_macros,
                    visible_macro_count=16,
                ),
            ),
            track_id=100,
        )
        normal = _StubTrack("Synth", track_id=101)
        # Distinct wrappers with the same track_id check Boost.Python `==`.
        return_a_selected = _StubTrack("A-Reverb", track_id=501)
        return_a_in_list = _StubTrack("A-Reverb", track_id=501)
        return_b = _StubTrack("B-Delay", track_id=502)
        tracks = (normal, fx_bus)
        return_tracks = (return_a_in_list, return_b)

        mirrored = resolve_return_mirror_track(
            return_a_selected, return_tracks, tracks, "FX Bus"
        )
        self.assertIs(mirrored, fx_bus)

        # Building the plan from the mirrored track yields FX Bus's exact 16 macros.
        plan = build_encoder_plan(
            sections=DEFAULT_CONFIG.sections,
            selected_track=mirrored,
            main_track=_StubTrack("Main"),
            tag_prefix="!",
            return_tracks=return_tracks,
            main_selected_sections=DEFAULT_CONFIG.main_selected_sections,
            full_layout_tracks=DEFAULT_CONFIG.full_layout_tracks,
            main_global_encoders=DEFAULT_CONFIG.main_global_encoders,
        )
        self.assertFalse(plan.selected_is_main)
        self.assertEqual(plan.warnings, ())
        self.assertEqual(plan.parameters, {i: fx_macros[i - 1] for i in range(1, 17)})
        self.assertEqual(plan.source_names, {i: f"F{i}" for i in range(1, 17)})

        # Non-return tracks, missing mirror track, or empty config return None.
        self.assertIsNone(
            resolve_return_mirror_track(normal, return_tracks, tracks, "FX Bus")
        )
        self.assertIsNone(
            resolve_return_mirror_track(
                return_a_selected, return_tracks, (normal,), "FX Bus"
            )
        )
        self.assertIsNone(
            resolve_return_mirror_track(return_a_selected, return_tracks, tracks, "")
        )

    def test_full_layout_track_matches_case_insensitively_and_ignores_number_prefix(
        self,
    ):
        p_hpf = _StubParam("!HPF")
        p_tail = _StubParam("!16 Tail")
        p_glue = _StubParam("!Glue")
        send_a = _StubParam("Send A")
        main_track = _StubTrack(
            "Main",
            devices=(
                _StubDevice(
                    "Main Rack",
                    can_have_chains=True,
                    macros=(p_glue,),
                    visible_macro_count=1,
                ),
            ),
            sends=(),
        )

        for track_name in ("# FX Bus", "7 fx bus", "FX BUS"):
            with self.subTest(track_name=track_name):
                track = _StubTrack(
                    track_name,
                    devices=(
                        _StubDevice(
                            "FX Rack",
                            can_have_chains=True,
                            macros=(p_hpf, p_tail),
                            visible_macro_count=2,
                        ),
                    ),
                    sends=(send_a,),
                )
                plan = build_encoder_plan(
                    sections=DEFAULT_CONFIG.sections,
                    selected_track=track,
                    main_track=main_track,
                    tag_prefix="!",
                    return_tracks=(_StubTrack("A-Reverb"),),
                    main_selected_sections=DEFAULT_CONFIG.main_selected_sections,
                    full_layout_tracks=DEFAULT_CONFIG.full_layout_tracks,
                    main_global_encoders=DEFAULT_CONFIG.main_global_encoders,
                )
                self.assertFalse(plan.selected_is_main)
                self.assertEqual(plan.warnings, ())
                self.assertEqual(plan.parameters, {1: p_hpf, 16: p_tail})

        # Unlisted tracks keep the normal 3-section layout (Main on 9-12, Sends on 13-16).
        normal_track = _StubTrack(
            "Synth",
            devices=(
                _StubDevice(
                    "Rack",
                    can_have_chains=True,
                    macros=(p_hpf,),
                    visible_macro_count=1,
                ),
            ),
            sends=(send_a,),
        )
        normal_plan = build_encoder_plan(
            sections=DEFAULT_CONFIG.sections,
            selected_track=normal_track,
            main_track=main_track,
            tag_prefix="!",
            return_tracks=(_StubTrack("A-Reverb"),),
            main_selected_sections=DEFAULT_CONFIG.main_selected_sections,
            full_layout_tracks=DEFAULT_CONFIG.full_layout_tracks,
            main_global_encoders=DEFAULT_CONFIG.main_global_encoders,
        )
        self.assertEqual(normal_plan.warnings, ())
        self.assertEqual(normal_plan.parameters, {1: p_hpf, 9: p_glue, 13: send_a})

    def test_full_layout_track_warns_on_17th_macro_overflow(self):
        fx_macros = tuple(_StubParam(f"!F{i}") for i in range(1, 18))
        fx_bus = _StubTrack(
            "FX Bus",
            devices=(
                _StubDevice(
                    "FX Rack",
                    can_have_chains=True,
                    macros=fx_macros,
                    visible_macro_count=17,
                ),
            ),
        )

        plan = build_encoder_plan(
            sections=DEFAULT_CONFIG.sections,
            selected_track=fx_bus,
            main_track=_StubTrack("Main"),
            tag_prefix="!",
            full_layout_tracks=DEFAULT_CONFIG.full_layout_tracks,
        )

        self.assertEqual(len(plan.parameters), 16)
        self.assertEqual(len(plan.warnings), 1)
        self.assertIn("!F17", plan.warnings[0])

    def test_warnings_use_the_configured_tag_prefix(self):
        rack = _StubDevice(
            "Rack",
            can_have_chains=True,
            macros=(_StubParam("@9 Glue"),),
            visible_macro_count=1,
        )
        track = _StubTrack("Bass", devices=(rack,))

        plan = build_encoder_plan(
            sections=DEFAULT_CONFIG.sections,
            selected_track=track,
            main_track=None,
            tag_prefix="@",
        )

        self.assertEqual(len(plan.warnings), 1)
        self.assertIn("'@9 Glue'", plan.warnings[0])

    def test_empty_track_produces_empty_plan_without_errors(self):
        empty_track = _StubTrack("Empty", devices=(), sends=())
        main_track = _StubTrack("Main", devices=(), sends=())

        plan = build_encoder_plan(
            sections=DEFAULT_CONFIG.sections,
            selected_track=empty_track,
            main_track=main_track,
            tag_prefix="!",
        )

        self.assertEqual(plan.parameters, {})
        self.assertEqual(plan.warnings, ())

    def test_apply_encoder_plan_connects_mapped_and_blanks_unmapped(self):
        p_hpf = _StubParam("!HPF")
        selected_track = _StubTrack(
            "Lead",
            devices=(
                _StubDevice(
                    "FX",
                    can_have_chains=True,
                    macros=(p_hpf,),
                    visible_macro_count=1,
                ),
            ),
            sends=(),
        )
        plan = build_encoder_plan(
            sections=DEFAULT_CONFIG.sections,
            selected_track=selected_track,
            main_track=_StubTrack("Main"),
            tag_prefix="!",
        )
        encoders = {i: _StubEncoder() for i in range(1, 17)}

        apply_encoder_plan(encoders, plan)

        self.assertIs(encoders[1].connected_param, p_hpf)
        self.assertEqual(encoders[1].release_calls, 0)
        self.assertEqual(encoders[1].sent_values, [])

        for enc_num in range(2, 17):
            with self.subTest(enc_num=enc_num):
                self.assertIsNone(encoders[enc_num].connected_param)
                self.assertEqual(encoders[enc_num].release_calls, 1)
                self.assertEqual(encoders[enc_num].sent_values, [(0, True)])


class _UnreadableParam:
    """A macro Live deleted mid-refresh: reading its name raises."""

    @property
    def name(self) -> str:
        raise RuntimeError("parameter was deleted")


class _UnreadableTrack:
    """A track Live deleted mid-refresh: reading is_grouped raises."""

    @property
    def is_grouped(self) -> bool:
        raise RuntimeError("track was deleted")


class _FailingEncoder(_StubEncoder):
    def connect_to(self, param) -> None:
        raise RuntimeError("connect failed")


class PushTargetResolutionTests(unittest.TestCase):
    def test_resolves_top_level_tracks_skipping_group_children_and_invalid(self):
        t1 = _StubTrack("Drums")
        child = _StubTrack("Kick", is_grouped=True)
        t2 = _StubTrack("Bass")
        t3 = _StubTrack("# FX Bus")
        main = _StubTrack("Main")
        tracks = (t1, child, _InvalidLiveObj(), _UnreadableTrack(), t2, t3)

        self.assertIs(resolve_push_target_track(1, tracks, main), t1)
        self.assertIs(resolve_push_target_track(2, tracks, main), t2)
        self.assertIs(resolve_push_target_track(3, tracks, main), t3)
        self.assertIsNone(resolve_push_target_track(4, tracks, main))

    def test_resolves_named_track_and_main_track(self):
        t1 = _StubTrack("Drums")
        fx_bus = _StubTrack("# FX Bus")
        main = _StubTrack("Main")
        tracks = (t1, fx_bus)

        self.assertIs(resolve_push_target_track("FX Bus", tracks, main), fx_bus)
        self.assertIs(resolve_push_target_track(" fx bus ", tracks, main), fx_bus)
        self.assertIs(resolve_push_target_track("main", tracks, main), main)
        self.assertIs(resolve_push_target_track("MAIN", tracks, main), main)
        self.assertIs(resolve_push_target_track(" main ", tracks, main), main)
        self.assertIsNone(resolve_push_target_track("Missing", tracks, main))
        self.assertIsNone(resolve_push_target_track("main", tracks, None))
        self.assertIsNone(resolve_push_target_track("main", tracks, _InvalidLiveObj()))

    def test_invalid_or_empty_targets_return_none(self):
        tracks = (_StubTrack("Drums"),)
        main = _StubTrack("Main")
        for bad in (None, "", "   ", 0, -1, True, False):
            with self.subTest(bad=bad):
                self.assertIsNone(resolve_push_target_track(bad, tracks, main))


class RobustnessTests(unittest.TestCase):
    def test_unreadable_macro_is_skipped_and_the_rest_still_map(self):
        rack = _StubDevice(
            "Rack",
            can_have_chains=True,
            macros=(_UnreadableParam(), _StubParam("!HPF")),
        )
        track = _StubTrack("Bass", devices=(rack,))
        candidates = collect_tagged_candidates(track, "!")
        self.assertEqual([tag.name for _, tag in candidates], ["HPF"])

    def test_one_failing_encoder_is_reported_and_others_still_update(self):
        hpf = _StubParam("!HPF")
        lpf = _StubParam("!LPF")
        track = _StubTrack(
            "Bass",
            devices=(_StubDevice("Rack", can_have_chains=True, macros=(hpf, lpf)),),
        )
        plan = build_encoder_plan(DEFAULT_CONFIG.sections, track, None, "!")
        encoders = {n: _StubEncoder() for n in range(1, 17)}
        encoders[1] = _FailingEncoder()

        problems = apply_encoder_plan(encoders, plan)

        self.assertEqual(len(problems), 1)
        self.assertIn("Encoder 1", problems[0])
        self.assertEqual(encoders[1].sent_values[-1][0], 0)  # blanked instead
        self.assertIs(encoders[2].connected_param, lpf)


class _BrokenList:
    """A Live list that can be read but not looped over."""

    def __iter__(self):
        raise RuntimeError("list changed while reading")


class UnloopableListTests(unittest.TestCase):
    def test_lists_that_cannot_be_looped_over_are_skipped(self):
        good_rack = _StubDevice(
            "Good", can_have_chains=True, macros=(_StubParam("!HPF"),)
        )
        bad_rack = _StubDevice("Bad", can_have_chains=True)
        bad_rack.parameters = _BrokenList()
        bad_rack.chains = 7  # not a list at all
        track = _StubTrack("Bass", devices=(bad_rack, good_rack))
        self.assertEqual(
            [tag.name for _, tag in collect_tagged_candidates(track, "!")], ["HPF"]
        )
        odd_track = _StubTrack("Odd")
        odd_track.devices = 5
        self.assertEqual(collect_tagged_candidates(odd_track, "!"), [])


if __name__ == "__main__":
    unittest.main()
