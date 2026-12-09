"""Unit tests for OXI_E16_Selected.display and MappingPlan Label source names."""

import math
import unittest

import tests

# Keep tests imported first so tests/__init__.py adds remote_scripts/ to
# sys.path when `python3 -m unittest discover tests` runs from the repo root.
assert tests

from OXI_E16_Selected.config import DEFAULT_CONFIG  # noqa: E402
from OXI_E16_Selected.display import (  # noqa: E402
    E16Display,
    build_labels,
    scale_parameter_value14,
)
from OXI_E16_Selected.mapping import MappingPlan, build_encoder_plan  # noqa: E402
from OXI_E16_Selected.tags import Tag  # noqa: E402
from OXI_E16_Selected.sysex import (  # noqa: E402
    CMD_HELLO,
    CMD_LABEL,
    CMD_TITLE,
    CMD_VALUE,
    DEFAULT_MANUFACTURER_ID,
    Message,
    MessageKind,
    encode_label,
    encode_title,
    encode_value,
    is_valid_frame,
)


class _StubParam:
    def __init__(
        self,
        name: str,
        *,
        value: float = 0.0,
        min_val: float = 0.0,
        max_val: float = 1.0,
    ) -> None:
        self.name = name
        self.value = value
        self.min = min_val
        self.max = max_val


class _StubDevice:
    def __init__(
        self,
        name: str,
        *,
        can_have_chains: bool = True,
        macros: tuple[_StubParam, ...] = (),
        visible_macro_count: int | None = None,
    ) -> None:
        self.name = name
        self.can_have_chains = can_have_chains
        # Index 0 is always Device On on a Live Rack; * unpacks macros after it.
        self.parameters = (_StubParam("Device On"), *macros)
        if visible_macro_count is not None:
            self.visible_macro_count = visible_macro_count
        self.chains = ()


class _StubMixer:
    def __init__(self, sends: tuple[_StubParam, ...] = ()) -> None:
        self.sends = sends


class _StubTrack:
    def __init__(
        self,
        name: str,
        *,
        devices: tuple[_StubDevice, ...] = (),
        sends: tuple[_StubParam, ...] = (),
        track_id: int | None = None,
    ) -> None:
        self.name = name
        self.devices = devices
        self.mixer_device = _StubMixer(sends)
        self._track_id = track_id if track_id is not None else id(self)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, _StubTrack):
            return self._track_id == other._track_id
        return False


class _DeletedLiveObj:
    """Mimics a deleted Boost.Python Live object: not None, yet == None."""

    def __eq__(self, other: object) -> bool:
        return other is None


class _RaisingParam:
    @property
    def value(self) -> float:
        raise RuntimeError("parameter was deleted")


class BuildLabelsTests(unittest.TestCase):
    def test_tagged_send_short_name_and_dedupe_labels(self):
        p_hpf = _StubParam("!HPF")
        p_filt_1 = _StubParam("!Filter")
        p_filt_2 = _StubParam("!Filter")
        p_cutoff = _StubParam("!5 Filter Cutoff")
        p_glue = _StubParam("!Glue")
        send_a = _StubParam("Send A")
        send_b = _StubParam("Send B")
        send_c = _StubParam("Send C")

        selected = _StubTrack(
            "Bass Synth",
            devices=(
                _StubDevice(
                    "Rack",
                    macros=(p_hpf, p_filt_1, p_filt_2, p_cutoff),
                    visible_macro_count=4,
                ),
            ),
            sends=(send_a, send_b, send_c),
        )
        main = _StubTrack(
            "Main",
            devices=(
                _StubDevice("Main Rack", macros=(p_glue,), visible_macro_count=1),
            ),
        )
        # Only 2 return tracks for 3 sends: send C gets an empty Label safely.
        returns = (_StubTrack("A-Reverb"), _StubTrack("B-Delay"))

        plan = build_encoder_plan(
            sections=DEFAULT_CONFIG.sections,
            selected_track=selected,
            main_track=main,
            tag_prefix="!",
            return_tracks=returns,
        )
        labels = build_labels(plan, short_names={"Filter Cutoff": "Cut"})

        self.assertEqual(labels[1], "HPF")
        self.assertEqual(labels[2], "Fltr")
        self.assertEqual(labels[3], "Flt2")
        self.assertEqual(labels[4], "")
        self.assertEqual(labels[5], "Cut")
        self.assertEqual(labels[9], "Glue")
        self.assertEqual(labels[13], "ARvr")
        self.assertEqual(labels[14], "BDly")
        self.assertEqual(labels[15], "")
        self.assertEqual(labels[16], "")


class OverbridgeShortNamesTests(unittest.TestCase):
    def _plan(self):
        # A Rack macro and an Overbridge parameter share the name "Filter
        # Frequency"; only the Overbridge one may use the Overbridge table.
        rack_param = _StubParam("!Filter Frequency")
        track = _StubTrack(
            "ST T1",
            devices=(
                _StubDevice("Rack", macros=(rack_param,), visible_macro_count=1),
            ),
        )
        extras = [
            (_StubParam("T1 Filter Frequency"), Tag(None, "Filter Frequency")),
            (_StubParam("T1 Amp Hold Time"), Tag(None, "Amp Hold Time")),
        ]
        return build_encoder_plan(
            DEFAULT_CONFIG.sections,
            track,
            _StubTrack("Main"),
            "!",
            extra_selected_candidates=extras,
        )

    def test_overbridge_table_labels_only_overbridge_encoders(self):
        labels = build_labels(
            self._plan(),
            short_names={},
            overbridge_short_names=DEFAULT_CONFIG.overbridge_short_names_dict(),
        )

        self.assertEqual(labels[2], "Freq")
        self.assertEqual(labels[3], "Hold")
        # The Rack macro keeps its automatic abbreviation.
        self.assertEqual(labels[1], "FlFr")

    def test_user_short_names_win_over_the_overbridge_table(self):
        labels = build_labels(
            self._plan(),
            short_names={"filter frequency": "Cut"},
            overbridge_short_names=DEFAULT_CONFIG.overbridge_short_names_dict(),
        )

        self.assertEqual(labels[1], "Cut")
        self.assertEqual(labels[2], "Cut2")
        self.assertEqual(labels[3], "Hold")


class ScaleParameterValue14Tests(unittest.TestCase):
    def test_scales_clamps_and_rounds_half_up(self):
        self.assertEqual(scale_parameter_value14(_StubParam("P", value=0.0)), 0)
        self.assertEqual(scale_parameter_value14(_StubParam("P", value=1.0)), 16383)
        # 0.5 * 16383 == 8191.5 -> half-up rounds to 8192.
        self.assertEqual(scale_parameter_value14(_StubParam("P", value=0.5)), 8192)
        self.assertEqual(
            scale_parameter_value14(
                _StubParam("P", value=0.0, min_val=-1.0, max_val=1.0)
            ),
            8192,
        )
        # Out-of-bounds values clamp cleanly to 0..16383.
        self.assertEqual(scale_parameter_value14(_StubParam("P", value=-5.0)), 0)
        self.assertEqual(scale_parameter_value14(_StubParam("P", value=5.0)), 16383)

    def test_degenerate_deleted_or_unreadable_parameters_handled_safely(self):
        self.assertEqual(
            scale_parameter_value14(
                _StubParam("Flat", value=1.0, min_val=1.0, max_val=1.0)
            ),
            0,
        )
        self.assertIsNone(scale_parameter_value14(None))
        self.assertIsNone(scale_parameter_value14(_DeletedLiveObj()))
        self.assertIsNone(scale_parameter_value14(_RaisingParam()))
        self.assertIsNone(scale_parameter_value14(_StubParam("NaN", value=math.nan)))
        self.assertIsNone(scale_parameter_value14(_StubParam("Inf", value=math.inf)))
        self.assertIsNone(scale_parameter_value14(_StubParam("Bool", value=True)))


class E16DisplayTests(unittest.TestCase):
    def _build_plan_for_track(self, track, main, returns=()):
        return build_encoder_plan(
            sections=DEFAULT_CONFIG.sections,
            selected_track=track,
            main_track=main,
            tag_prefix="!",
            return_tracks=returns,
        )

    def test_initial_refresh_sends_16_labels_then_title_and_no_values_by_default(self):
        sent: list[tuple[int, ...]] = []
        display = E16Display(
            send_midi=sent.append,
            manufacturer_id=DEFAULT_MANUFACTURER_ID,
            send_sysex_values=False,
        )

        selected = _StubTrack(
            "Lead Synth",
            devices=(
                _StubDevice(
                    "Rack",
                    macros=(_StubParam("!HPF", value=0.5),),
                    visible_macro_count=1,
                ),
            ),
            sends=(_StubParam("Send A", value=0.25),),
        )
        main = _StubTrack(
            "Main",
            devices=(
                _StubDevice(
                    "Main Rack",
                    macros=(_StubParam("!Glue", value=0.75),),
                    visible_macro_count=1,
                ),
            ),
        )
        returns = (_StubTrack("A-Reverb"),)

        plan = self._build_plan_for_track(selected, main, returns)
        display.refresh(plan, selected, force=True)

        # Exactly 16 Label messages followed by 1 Title message; zero Value messages.
        self.assertEqual(len(sent), 17)
        for idx0 in range(16):
            self.assertEqual(sent[idx0][2], CMD_LABEL)
            self.assertEqual(sent[idx0][3], idx0)
        self.assertEqual(sent[0], encode_label(0, "HPF"))
        self.assertEqual(sent[1], encode_label(1, ""))
        self.assertEqual(sent[8], encode_label(8, "Glue"))
        self.assertEqual(sent[12], encode_label(12, "ARvr"))
        self.assertEqual(sent[16], encode_title("Lead Synth"))

        # all()/any() check every frame against T4's validator and command byte.
        self.assertTrue(all(is_valid_frame(frame) for frame in sent))
        self.assertFalse(any(frame[2] == CMD_VALUE for frame in sent))

    def test_subsequent_refresh_sends_only_changed_labels_and_title(self):
        sent: list[tuple[int, ...]] = []
        display = E16Display(send_midi=sent.append)

        p1 = _StubParam("!HPF")
        p2 = _StubParam("!LPF")
        selected = _StubTrack(
            "Drums",
            devices=(_StubDevice("Rack", macros=(p1, p2), visible_macro_count=2),),
        )
        main = _StubTrack("Main")

        display.refresh(
            self._build_plan_for_track(selected, main), selected, force=True
        )
        sent.clear()

        # Identical refresh sends nothing.
        display.refresh(self._build_plan_for_track(selected, main), selected)
        self.assertEqual(sent, [])

        # Renaming one macro sends only that encoder's Label.
        p1.name = "!Drive"
        display.refresh(self._build_plan_for_track(selected, main), selected)
        self.assertEqual(sent, [encode_label(0, "Driv")])

        # Renaming the Selected Track sends only the Title.
        sent.clear()
        selected.name = "Percussion"
        display.refresh(self._build_plan_for_track(selected, main), selected)
        self.assertEqual(sent, [encode_title("Percussion")])

    def test_force_resend_resends_everything_after_hello_or_set_load(self):
        sent: list[tuple[int, ...]] = []
        display = E16Display(send_midi=sent.append)

        selected = _StubTrack(
            "Keys",
            devices=(
                _StubDevice(
                    "Rack", macros=(_StubParam("!Tone"),), visible_macro_count=1
                ),
            ),
        )
        main = _StubTrack("Main")
        plan = self._build_plan_for_track(selected, main)

        display.refresh(plan, selected, force=True)
        sent.clear()

        # Forced resend sends all 16 Labels and the Title even when unchanged.
        display.refresh(plan, selected, force=True)
        self.assertEqual(len(sent), 17)
        self.assertEqual(sent[0], encode_label(0, "Tone"))
        self.assertEqual(sent[-1], encode_title("Keys"))

    def test_main_track_selected_sends_main_title(self):
        sent: list[tuple[int, ...]] = []
        display = E16Display(send_midi=sent.append)

        # Distinct wrappers with the same ID mimic Boost.Python equality; even
        # if the track's raw name differs, Main Track always displays "Main".
        main_selected = _StubTrack("Main Out", track_id=42)
        main_ref = _StubTrack("Main Out", track_id=42)
        plan = self._build_plan_for_track(main_selected, main_ref)

        display.refresh(plan, main_selected, force=True)
        self.assertEqual(sent[-1], encode_title("Main"))

    def test_send_sysex_values_enabled_sends_values_on_refresh_change_and_clear(self):
        sent: list[tuple[int, ...]] = []
        display = E16Display(send_midi=sent.append, send_sysex_values=True)

        p1 = _StubParam("!HPF", value=0.5)
        selected = _StubTrack(
            "Pad",
            devices=(_StubDevice("Rack", macros=(p1,), visible_macro_count=1),),
        )
        main = _StubTrack("Main")
        plan = self._build_plan_for_track(selected, main)

        display.refresh(plan, selected, force=True)

        # 16 Labels + 1 Title + 16 Values (mapped encoder 1 = 8192, unmapped 2-16 = 0).
        self.assertEqual(len(sent), 33)
        self.assertTrue(all(is_valid_frame(frame) for frame in sent))
        value_frames = [frame for frame in sent if frame[2] == CMD_VALUE]
        self.assertEqual(len(value_frames), 16)
        self.assertEqual(value_frames[0], encode_value(0, 8192))
        self.assertEqual(value_frames[1], encode_value(1, 0))

        # No-op parameter notification sends nothing; changed value sends one 02 frame.
        sent.clear()
        display.send_parameter_value(1, p1)
        self.assertEqual(sent, [])

        p1.value = 1.0
        display.send_parameter_value(1, p1)
        self.assertEqual(sent, [encode_value(0, 16383)])

        # Switching to an empty track blanks encoder 1's Label and clears its Value to 0.
        sent.clear()
        empty_track = _StubTrack("Empty")
        empty_plan = self._build_plan_for_track(empty_track, main)
        display.refresh(empty_plan, empty_track)
        self.assertEqual(
            sent,
            [
                encode_label(0, ""),
                encode_title("Empty"),
                encode_value(0, 0),
            ],
        )

    def test_send_parameter_value_does_nothing_when_send_sysex_values_is_false(self):
        sent: list[tuple[int, ...]] = []
        display = E16Display(send_midi=sent.append, send_sysex_values=False)

        display.send_parameter_value(1, _StubParam("!HPF", value=0.5), force=True)
        self.assertEqual(sent, [])

    def test_send_failure_logs_and_does_not_cache_unsent_state(self):
        logs: list[str] = []
        sent: list[tuple[int, ...]] = []
        fail_first = True

        def flaky_send(frame: tuple[int, ...]) -> None:
            # nonlocal lets this nested function reassign fail_first outside it.
            nonlocal fail_first
            if fail_first and frame[2] == CMD_TITLE:
                fail_first = False
                raise RuntimeError("MIDI port busy")
            sent.append(frame)

        display = E16Display(send_midi=flaky_send, log=logs.append)
        plan = MappingPlan(
            parameters={}, warnings=(), source_names={}, selected_is_main=False
        )
        track = _StubTrack("Vox")

        display.refresh(plan, track, force=True)
        self.assertEqual(len(logs), 1)
        self.assertFalse(any(frame[2] == CMD_TITLE for frame in sent))

        # Next normal refresh retries the Title because it wasn't cached as sent.
        sent.clear()
        display.refresh(plan, track)
        self.assertEqual(sent, [encode_title("Vox")])

    def test_send_returning_false_does_not_cache_unsent_state(self):
        sent: list[tuple[int, ...]] = []
        reject_title = True

        def selective_send(frame: tuple[int, ...]) -> bool:
            nonlocal reject_title
            if reject_title and frame[2] == CMD_TITLE:
                reject_title = False
                return False
            sent.append(frame)
            return True

        display = E16Display(send_midi=selective_send)
        plan = MappingPlan(
            parameters={}, warnings=(), source_names={}, selected_is_main=False
        )
        track = _StubTrack("Brass")

        display.refresh(plan, track, force=True)
        self.assertFalse(any(frame[2] == CMD_TITLE for frame in sent))

        sent.clear()
        display.refresh(plan, track)
        self.assertEqual(sent, [encode_title("Brass")])

    def test_decode_incoming_sysex_handles_hello_and_junk(self):
        display = E16Display(send_midi=lambda _frame: None, manufacturer_id=0x7D)

        self.assertEqual(
            display.decode_incoming_sysex((CMD_HELLO,)),
            Message(kind=MessageKind.HELLO),
        )
        self.assertIsNone(display.decode_incoming_sysex((0x99,)))
        self.assertIsNone(display.decode_incoming_sysex(()))
        self.assertIsNone(display.decode_incoming_sysex(None))
        self.assertIsNone(display.decode_incoming_sysex("hello"))

    def test_custom_manufacturer_id_is_used_for_outgoing_and_incoming_sysex(self):
        sent: list[tuple[int, ...]] = []
        display = E16Display(send_midi=sent.append, manufacturer_id=0x7E)
        plan = MappingPlan(
            parameters={},
            warnings=(),
            source_names={1: "HPF"},
            selected_is_main=False,
        )

        display.refresh(plan, _StubTrack("Synth"), force=True)
        self.assertEqual(sent[0], encode_label(0, "HPF", manufacturer_id=0x7E))
        self.assertEqual(sent[-1], encode_title("Synth", manufacturer_id=0x7E))
        self.assertEqual(
            display.decode_incoming_sysex((CMD_HELLO,)),
            Message(kind=MessageKind.HELLO),
        )


if __name__ == "__main__":
    unittest.main()
