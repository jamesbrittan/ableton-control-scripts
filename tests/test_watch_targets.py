"""Unit tests for OXI_E16_Selected.watch_targets.

``watch.py`` imports ``ableton.v2`` and only runs inside Live, so its Live
slot behaviour is checked inside Live (todo.md T11 acceptance criteria), while
the pure target-collection rules live in ``watch_targets.py`` and are tested
here.
"""

import unittest

import tests

# Keep tests imported first so tests/__init__.py adds remote_scripts/ to
# sys.path when `python3 -m unittest discover tests` runs from the repo root.
assert tests

from OXI_E16_Selected.mapping import collect_tagged_candidates  # noqa: E402
from OXI_E16_Selected.watch_targets import (  # noqa: E402
    EVENT_CHAINS,
    EVENT_DEVICES,
    EVENT_NAME,
    EVENT_VALUE,
    EVENT_VISIBLE_MACRO_COUNT,
    WatchSubscription,
    collect_watch_subscriptions,
)


class _StubParam:
    def __init__(self, name: str):
        self.name = name

    def __repr__(self) -> str:
        # !r formats strings with quotes so test failure diffs stay readable.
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
        # Index 0 is always Device On on a Live device; * unpacks the tuples.
        self.parameters = (_StubParam("Device On"), *macros, *trailing_params)
        if visible_macro_count is not None:
            self.visible_macro_count = visible_macro_count
        self.chains = chains


class _StubChain:
    def __init__(self, devices: tuple[_StubDevice, ...] = ()):
        self.devices = devices


class _StubTrack:
    def __init__(
        self,
        name: str,
        *,
        devices: tuple[_StubDevice, ...] = (),
        track_id: int | None = None,
    ):
        self.name = name
        self.devices = devices
        self._track_id = track_id if track_id is not None else id(self)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, _StubTrack):
            return self._track_id == other._track_id
        return False


class _InvalidLiveObj:
    """Mimics a deleted Boost.Python Live object: not None, yet == None."""

    def __eq__(self, other: object) -> bool:
        return other is None


class _RaisingTrack:
    """Mimics a Live Track deleted mid-walk: reading ``devices`` raises."""

    name = "Deleted"

    @property
    def devices(self):
        raise RuntimeError("track was deleted")


class _RaisingRack:
    """Mimics a Live Rack whose chains/parameters raise mid-walk."""

    can_have_chains = True

    @property
    def chains(self):
        raise RuntimeError("rack was deleted")

    @property
    def parameters(self):
        raise RuntimeError("rack was deleted")


class CollectWatchSubscriptionsTests(unittest.TestCase):
    def test_plain_tracks_watch_selected_name_and_both_device_lists(self):
        plain_fx = _StubDevice("EQ Eight", can_have_chains=False)
        selected = _StubTrack("Synth", devices=(plain_fx,))
        main = _StubTrack("Main", devices=(_StubDevice("Limiter"),))

        subs = collect_watch_subscriptions(selected, main)

        self.assertEqual(
            subs,
            (
                WatchSubscription(selected, EVENT_NAME),
                WatchSubscription(selected, EVENT_DEVICES),
                WatchSubscription(main, EVENT_DEVICES),
            ),
        )

    def test_overbridge_host_name_and_devices_are_watched(self):
        selected = _StubTrack("ST Kick", track_id=1)
        main = _StubTrack("Main", track_id=2)
        host = _StubTrack("Overbridge", track_id=3)

        subs = collect_watch_subscriptions(selected, main, host)

        self.assertEqual(
            subs[-2:],
            (
                WatchSubscription(host, EVENT_NAME),
                WatchSubscription(host, EVENT_DEVICES),
            ),
        )

    def test_mode_parameter_values_are_watched(self):
        selected = _StubTrack("ST T1", track_id=1)
        mode = _StubParam("T1 Amp Mode")

        subs = collect_watch_subscriptions(selected, None, None, [mode])

        self.assertEqual(subs[-1], WatchSubscription(mode, EVENT_VALUE))

    def test_overbridge_host_not_watched_twice_when_already_selected(self):
        host = _StubTrack("Overbridge", track_id=3)
        main = _StubTrack("Main", track_id=2)

        subs = collect_watch_subscriptions(host, main, _StubTrack("x", track_id=3))

        self.assertEqual(len(subs), 3)  # selected name + devices, main devices

    def test_mirror_track_name_devices_and_racks_are_watched(self):
        fx_macro = _StubParam("!Mix")
        fx_rack = _StubDevice(
            "FX Rack",
            can_have_chains=True,
            macros=(fx_macro,),
            visible_macro_count=1,
        )
        return_a = _StubTrack("A-Reverb", track_id=10)
        fx_bus = _StubTrack("FX Bus", devices=(fx_rack,), track_id=20)
        main = _StubTrack("Main", track_id=30)

        subs = collect_watch_subscriptions(return_a, main, mirror_track=fx_bus)

        self.assertIn(WatchSubscription(return_a, EVENT_NAME), subs)
        self.assertIn(WatchSubscription(fx_bus, EVENT_NAME), subs)
        self.assertIn(WatchSubscription(fx_bus, EVENT_DEVICES), subs)
        self.assertIn(WatchSubscription(fx_rack, EVENT_CHAINS), subs)
        self.assertIn(WatchSubscription(fx_rack, EVENT_VISIBLE_MACRO_COUNT), subs)
        self.assertIn(WatchSubscription(fx_macro, EVENT_NAME), subs)

    def test_walks_racks_nested_chains_and_visible_macros_on_both_tracks(self):
        m_outer_tagged = _StubParam("!1 Cutoff")
        m_outer_untagged = _StubParam("Macro 2")
        m_outer_hidden = _StubParam("!Hidden")
        m_inner = _StubParam("Inner Macro")
        m_main = _StubParam("!Glue")

        inner_rack = _StubDevice(
            "Inner Rack",
            can_have_chains=True,
            macros=(m_inner,),
            visible_macro_count=1,
        )
        outer_chain = _StubChain(devices=(_StubDevice("Utility"), inner_rack))
        outer_rack = _StubDevice(
            "Outer Rack",
            can_have_chains=True,
            macros=(m_outer_tagged, m_outer_untagged, m_outer_hidden),
            trailing_params=(_StubParam("Chain Selector"),),
            visible_macro_count=2,
            chains=(outer_chain,),
        )
        main_rack = _StubDevice(
            "Main Rack",
            can_have_chains=True,
            macros=(m_main,),
            visible_macro_count=1,
        )

        selected = _StubTrack("Bass", devices=(outer_rack,))
        main = _StubTrack("Main", devices=(main_rack,))

        subs = collect_watch_subscriptions(selected, main)

        self.assertEqual(
            subs,
            (
                WatchSubscription(selected, EVENT_NAME),
                WatchSubscription(selected, EVENT_DEVICES),
                WatchSubscription(outer_rack, EVENT_CHAINS),
                WatchSubscription(outer_rack, EVENT_VISIBLE_MACRO_COUNT),
                WatchSubscription(outer_chain, EVENT_DEVICES),
                WatchSubscription(m_outer_tagged, EVENT_NAME),
                WatchSubscription(m_outer_untagged, EVENT_NAME),
                WatchSubscription(inner_rack, EVENT_CHAINS),
                WatchSubscription(inner_rack, EVENT_VISIBLE_MACRO_COUNT),
                WatchSubscription(m_inner, EVENT_NAME),
                WatchSubscription(main, EVENT_DEVICES),
                WatchSubscription(main_rack, EVENT_CHAINS),
                WatchSubscription(main_rack, EVENT_VISIBLE_MACRO_COUNT),
                WatchSubscription(m_main, EVENT_NAME),
            ),
        )
        # Hidden macro and Chain Selector must not be watched.
        watched_subjects = [sub.subject for sub in subs]
        self.assertNotIn(m_outer_hidden, watched_subjects)

    def test_zero_visible_macros_still_watches_rack_for_count_and_chains(self):
        rack = _StubDevice(
            "Closed Rack",
            can_have_chains=True,
            macros=(_StubParam("!1 Filter"),),
            visible_macro_count=0,
        )
        selected = _StubTrack("Drums", devices=(rack,))
        main = _StubTrack("Main")

        subs = collect_watch_subscriptions(selected, main)

        self.assertEqual(
            subs,
            (
                WatchSubscription(selected, EVENT_NAME),
                WatchSubscription(selected, EVENT_DEVICES),
                WatchSubscription(rack, EVENT_CHAINS),
                WatchSubscription(rack, EVENT_VISIBLE_MACRO_COUNT),
                WatchSubscription(main, EVENT_DEVICES),
            ),
        )

    def test_missing_visible_macro_count_falls_back_to_all_params_after_device_on(self):
        p1 = _StubParam("!1 Drive")
        p2 = _StubParam("Macro 2")
        rack = _StubDevice(
            "Fallback Rack",
            can_have_chains=True,
            macros=(p1, p2),
            visible_macro_count=None,
        )
        selected = _StubTrack("Keys", devices=(rack,))

        subs = collect_watch_subscriptions(selected, None)

        self.assertEqual(
            subs,
            (
                WatchSubscription(selected, EVENT_NAME),
                WatchSubscription(selected, EVENT_DEVICES),
                WatchSubscription(rack, EVENT_CHAINS),
                WatchSubscription(rack, EVENT_VISIBLE_MACRO_COUNT),
                WatchSubscription(p1, EVENT_NAME),
                WatchSubscription(p2, EVENT_NAME),
            ),
        )

    def test_selecting_main_track_deduplicates_devices_and_racks(self):
        # Distinct Python wrapper objects with the same track_id mirror Live's
        # Boost.Python API returning different wrappers for the same Track.
        main_macro = _StubParam("!Glue")
        main_rack = _StubDevice(
            "Main Rack",
            can_have_chains=True,
            macros=(main_macro,),
            visible_macro_count=1,
        )
        selected_wrapper = _StubTrack("Main", devices=(main_rack,), track_id=99)
        main_wrapper = _StubTrack("Main", devices=(main_rack,), track_id=99)

        subs = collect_watch_subscriptions(selected_wrapper, main_wrapper)

        self.assertEqual(
            subs,
            (
                WatchSubscription(selected_wrapper, EVENT_NAME),
                WatchSubscription(selected_wrapper, EVENT_DEVICES),
                WatchSubscription(main_rack, EVENT_CHAINS),
                WatchSubscription(main_rack, EVENT_VISIBLE_MACRO_COUNT),
                WatchSubscription(main_macro, EVENT_NAME),
            ),
        )

    def test_deleted_and_missing_objects_are_skipped_without_error(self):
        live_macro = _StubParam("!HPF")
        live_chain = _StubChain()
        rack = _StubDevice(
            "Mixed Rack",
            can_have_chains=True,
            macros=(_InvalidLiveObj(), live_macro),
            visible_macro_count=2,
            chains=(_InvalidLiveObj(), live_chain),
        )
        selected = _StubTrack(
            "Lead",
            devices=(_InvalidLiveObj(), _RaisingRack(), rack),
        )

        subs = collect_watch_subscriptions(selected, _InvalidLiveObj())

        self.assertIn(WatchSubscription(selected, EVENT_NAME), subs)
        self.assertIn(WatchSubscription(selected, EVENT_DEVICES), subs)
        self.assertIn(WatchSubscription(rack, EVENT_CHAINS), subs)
        self.assertIn(WatchSubscription(rack, EVENT_VISIBLE_MACRO_COUNT), subs)
        self.assertIn(WatchSubscription(live_chain, EVENT_DEVICES), subs)
        self.assertIn(WatchSubscription(live_macro, EVENT_NAME), subs)

    def test_raising_track_and_none_tracks_return_cleanly(self):
        self.assertEqual(collect_watch_subscriptions(None, None), ())
        self.assertEqual(
            collect_watch_subscriptions(_InvalidLiveObj(), _InvalidLiveObj()),
            (),
        )

        raising_track = _RaisingTrack()
        main = _StubTrack("Main")
        subs = collect_watch_subscriptions(raising_track, main)
        self.assertEqual(
            subs,
            (
                WatchSubscription(raising_track, EVENT_NAME),
                WatchSubscription(raising_track, EVENT_DEVICES),
                WatchSubscription(main, EVENT_DEVICES),
            ),
        )

    def test_every_tagged_candidate_from_mapping_is_watched_for_renames(self):
        p_sel = _StubParam("!1 Filter")
        p_nested = _StubParam("!2 Res")
        p_main = _StubParam("!Glue")
        nested_rack = _StubDevice(
            "Nested",
            can_have_chains=True,
            macros=(p_nested,),
            visible_macro_count=1,
        )
        sel_rack = _StubDevice(
            "Sel Rack",
            can_have_chains=True,
            macros=(p_sel, _StubParam("Untagged")),
            visible_macro_count=2,
            chains=(_StubChain(devices=(nested_rack,)),),
        )
        main_rack = _StubDevice(
            "Main Rack",
            can_have_chains=True,
            macros=(p_main,),
            visible_macro_count=1,
        )
        selected = _StubTrack("Pad", devices=(sel_rack,))
        main = _StubTrack("Main", devices=(main_rack,))

        subs = collect_watch_subscriptions(selected, main)
        watched_name_params = [
            sub.subject for sub in subs if sub.event_name == EVENT_NAME
        ]

        for track in (selected, main):
            for param, _tag in collect_tagged_candidates(track, "!"):
                self.assertIn(param, watched_name_params)


if __name__ == "__main__":
    unittest.main()
