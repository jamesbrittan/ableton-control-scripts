"""Unit tests for OXI_E16_Selected.tags."""

import unittest

import tests

# Keep tests imported first so tests/__init__.py adds remote_scripts/ to sys.path
# even when `unittest discover tests` runs without top-level package context.
assert tests

from OXI_E16_Selected.tags import Tag, assign_sections, parse_tag  # noqa: E402

DEFAULT_SECTIONS = [
    {"source": "selected_tagged", "encoders": range(1, 9)},
    {"source": "main_tagged", "encoders": range(9, 13)},
    {"source": "selected_sends", "encoders": range(13, 17)},
]

DEFAULT_MAIN_SELECTED_SECTIONS = [
    {"source": "main_tagged", "encoders": range(1, 17)},
]


class ParseTagTests(unittest.TestCase):
    def test_numbered_tag_with_name(self):
        self.assertEqual(parse_tag("!5 Cutoff", "!"), Tag(5, "Cutoff"))

    def test_unnumbered_tag(self):
        self.assertEqual(parse_tag("!HPF", "!"), Tag(None, "HPF"))

    def test_digit_not_followed_by_whitespace_is_unnumbered(self):
        self.assertEqual(parse_tag("!3D Width", "!"), Tag(None, "3D Width"))

    def test_numbered_tag_without_name(self):
        self.assertEqual(parse_tag("!12", "!"), Tag(12, ""))

    def test_untagged_name_returns_none(self):
        self.assertIsNone(parse_tag("Cutoff", "!"))

    def test_leading_and_trailing_whitespace_stripped(self):
        self.assertEqual(parse_tag("! Drive", "!"), Tag(None, "Drive"))
        self.assertEqual(parse_tag("!5   Cutoff  ", "!"), Tag(5, "Cutoff"))

    def test_custom_prefix(self):
        self.assertEqual(parse_tag("E165 Cutoff", "E16"), Tag(5, "Cutoff"))
        self.assertEqual(parse_tag("E16HPF", "E16"), Tag(None, "HPF"))
        self.assertEqual(parse_tag("E16 Drive", "E16"), Tag(None, "Drive"))
        self.assertIsNone(parse_tag("!5 Cutoff", "E16"))

    def test_three_digits_not_treated_as_numbered(self):
        self.assertEqual(parse_tag("!100 Cutoff", "!"), Tag(None, "100 Cutoff"))

    def test_empty_inputs(self):
        self.assertIsNone(parse_tag("", "!"))
        self.assertIsNone(parse_tag("!HPF", ""))


class AssignSectionsTests(unittest.TestCase):
    def test_numbered_placement_and_unnumbered_fill_order(self):
        selected = [
            ("hpf", parse_tag("!HPF", "!")),
            ("lpf", parse_tag("!LPF", "!")),
            ("drive", parse_tag("!5 Drive", "!")),
            ("res", parse_tag("!1 Res", "!")),
        ]
        main = [
            ("glue", parse_tag("!Glue", "!")),
            ("limit", parse_tag("!11 Limit", "!")),
        ]

        assignments, warnings = assign_sections(
            DEFAULT_SECTIONS, selected, main, selected_is_main=False
        )

        # Numbered tags placed first (1 and 5 on Selected, 11 on Main);
        # unnumbered tags then fill the lowest remaining free encoders.
        self.assertEqual(
            assignments,
            {
                1: "res",
                2: "hpf",
                3: "lpf",
                5: "drive",
                9: "glue",
                11: "limit",
            },
        )
        self.assertEqual(warnings, [])

    def test_numbered_tag_outside_its_track_section_warns_and_drops(self):
        selected = [("wrong_sec", parse_tag("!9 Glue", "!"))]
        main = [("also_wrong", parse_tag("!1 Cutoff", "!"))]

        assignments, warnings = assign_sections(
            DEFAULT_SECTIONS, selected, main, selected_is_main=False
        )

        self.assertEqual(assignments, {})
        self.assertEqual(len(warnings), 2)
        self.assertIn("encoder 9", warnings[0])
        self.assertIn("encoder 1", warnings[1])

    def test_numbered_tag_targeting_sends_section_warns_and_drops(self):
        selected = [("send_clash", parse_tag("!13 Reverb", "!"))]

        assignments, warnings = assign_sections(
            DEFAULT_SECTIONS, selected, [], selected_is_main=False
        )

        self.assertEqual(assignments, {})
        self.assertEqual(len(warnings), 1)
        self.assertIn("encoder 13", warnings[0])

    def test_duplicate_numbered_tag_first_in_walk_order_wins(self):
        selected = [
            ("first", parse_tag("!5 Cutoff", "!")),
            ("second", parse_tag("!5 Drive", "!")),
        ]

        assignments, warnings = assign_sections(
            DEFAULT_SECTIONS, selected, [], selected_is_main=False
        )

        self.assertEqual(assignments, {5: "first"})
        self.assertEqual(len(warnings), 1)
        self.assertIn("encoder 5", warnings[0])

    def test_extra_candidates_fill_only_encoders_left_free_by_tags(self):
        selected = [
            ("pinned", parse_tag("!2 Pinned", "!")),
            ("tagged", parse_tag("!Tagged", "!")),
        ]
        extras = [(f"x{i}", Tag(number=None, name=f"Extra {i}")) for i in range(1, 4)]

        assignments, warnings = assign_sections(
            DEFAULT_SECTIONS,
            selected,
            [],
            selected_is_main=False,
            selected_extra_candidates=extras,
        )

        self.assertEqual(
            assignments,
            {1: "tagged", 2: "pinned", 3: "x1", 4: "x2", 5: "x3"},
        )
        self.assertEqual(warnings, [])

    def test_extra_candidate_overflow_warning_does_not_look_like_a_tag(self):
        extras = [(f"x{i}", Tag(number=None, name=f"Extra {i}")) for i in range(1, 10)]

        assignments, warnings = assign_sections(
            DEFAULT_SECTIONS,
            [],
            [],
            selected_is_main=False,
            selected_extra_candidates=extras,
        )

        self.assertEqual(len(assignments), 8)
        self.assertEqual(len(warnings), 1)
        self.assertIn("Extra 9", warnings[0])
        self.assertNotIn("!", warnings[0])
        self.assertNotIn("tag", warnings[0].lower())

    def test_overflow_produces_warning(self):
        # 5 Main Track unnumbered tags for a 4-encoder main_tagged section (9-12)
        main = [(f"m{i}", parse_tag(f"!M{i}", "!")) for i in range(1, 6)]

        assignments, warnings = assign_sections(
            DEFAULT_SECTIONS, [], main, selected_is_main=False
        )

        self.assertEqual(
            assignments,
            {9: "m1", 10: "m2", 11: "m3", 12: "m4"},
        )
        self.assertEqual(len(warnings), 1)
        self.assertIn("overflow", warnings[0].lower())

    def test_warnings_show_tags_with_the_real_prefix(self):
        selected = [
            ("wrong_sec", parse_tag("@9 Glue", "@")),
            ("bare", parse_tag("@9", "@")),
        ]
        main = [(f"m{i}", parse_tag(f"@M{i}", "@")) for i in range(1, 6)]

        _, warnings = assign_sections(
            DEFAULT_SECTIONS, selected, main, selected_is_main=False, tag_prefix="@"
        )

        self.assertEqual(len(warnings), 3)
        self.assertIn("'@9 Glue'", warnings[0])
        self.assertIn("'@9'", warnings[1])
        self.assertIn("'@M5'", warnings[2])
        self.assertFalse(any("#" in warning for warning in warnings))

    def test_main_track_selected_leaves_selected_section_empty_without_alt_layout(self):
        # Without main_selected_sections, selected_is_main=True falls back to
        # sections' main_tagged range (9-12) and ignores selected candidates.
        main = [
            ("glue", parse_tag("!Glue", "!")),
            ("tone", parse_tag("!12 Tone", "!")),
        ]

        assignments, warnings = assign_sections(
            DEFAULT_SECTIONS, main, main, selected_is_main=True
        )

        self.assertEqual(assignments, {9: "glue", 12: "tone"})
        self.assertEqual(warnings, [])

    def test_main_track_selected_uses_all_16_encoders_with_main_selected_sections(self):
        main = [(f"m{i}", parse_tag(f"!M{i}", "!")) for i in range(1, 17)]
        extras = [("ob", Tag(number=None, name="Cutoff"))]

        assignments, warnings = assign_sections(
            DEFAULT_SECTIONS,
            selected_candidates=main,
            main_candidates=main,
            selected_is_main=True,
            selected_extra_candidates=extras,
            main_selected_sections=DEFAULT_MAIN_SELECTED_SECTIONS,
        )

        self.assertEqual(assignments, {i: f"m{i}" for i in range(1, 17)})
        self.assertEqual(warnings, [])

    def test_normal_track_mirrors_main_encoders_1_to_4_not_9_to_12(self):
        main = [
            ("lpf", parse_tag("!1 LPF", "!")),
            ("hpf", parse_tag("!2 HPF", "!")),
            ("drive", parse_tag("!3 Drive", "!")),
            ("comp", parse_tag("!4 Comp", "!")),
            ("echo", parse_tag("!9 Echo", "!")),
            ("delay", parse_tag("!12 Delay", "!")),
            ("bad_num", parse_tag("!17 Bad", "!")),
            *[(f"m{i}", parse_tag(f"!M{i}", "!")) for i in range(1, 12)],
        ]

        assignments, warnings = assign_sections(
            DEFAULT_SECTIONS,
            [],
            main,
            selected_is_main=False,
            main_selected_sections=DEFAULT_MAIN_SELECTED_SECTIONS,
            main_global_encoders=(1, 2, 3, 4),
        )

        # Normal track mirrors Main's encoders 1-4 onto 9-12; !9 Echo and !12 Delay
        # stay on Main's encoders 9 and 12 without hijacking normal tracks.
        self.assertEqual(assignments, {9: "lpf", 10: "hpf", 11: "drive", 12: "comp"})
        # 6 pinned + 10 unnumbered fit in Main's 16 encoders; !17 Bad and !M11 warn.
        self.assertEqual(len(warnings), 2)
        self.assertIn("encoder 17", warnings[0])
        self.assertIn("!M11", warnings[1])

    def test_normal_track_mirrors_custom_main_global_encoders_and_preserves_gaps(self):
        main = [
            ("lpf", parse_tag("!LPF", "!")),
            ("hpf", parse_tag("!HPF", "!")),
            ("sc", parse_tag("!SC", "!")),
            ("res", parse_tag("!Res", "!")),
            ("drive", parse_tag("!Drive", "!")),
            ("comp", parse_tag("!Comp", "!")),
        ]

        assignments, warnings = assign_sections(
            DEFAULT_SECTIONS,
            [],
            main,
            selected_is_main=False,
            main_selected_sections=DEFAULT_MAIN_SELECTED_SECTIONS,
            main_global_encoders=(1, 2, 5, 6),
        )

        self.assertEqual(assignments, {9: "lpf", 10: "hpf", 11: "drive", 12: "comp"})
        self.assertEqual(warnings, [])

        # Missing slots in the mirrored range stay blank to keep column alignment.
        sparse_main = [
            ("lpf", parse_tag("!1 LPF", "!")),
            ("comp", parse_tag("!4 Comp", "!")),
        ]
        sparse_assignments, sparse_warnings = assign_sections(
            DEFAULT_SECTIONS,
            [],
            sparse_main,
            selected_is_main=False,
            main_selected_sections=DEFAULT_MAIN_SELECTED_SECTIONS,
            main_global_encoders=(1, 2, 3, 4),
        )
        self.assertEqual(sparse_assignments, {9: "lpf", 12: "comp"})
        self.assertEqual(sparse_warnings, [])

    def test_layout_without_main_section_skips_main_candidates_without_warnings(self):
        full_selected_sections = [
            {"source": "selected_tagged", "encoders": range(1, 17)},
        ]
        selected = [(f"s{i}", parse_tag(f"!S{i}", "!")) for i in range(1, 17)]
        main = [(f"m{i}", parse_tag(f"!M{i}", "!")) for i in range(1, 17)]

        assignments, warnings = assign_sections(
            full_selected_sections,
            selected,
            main,
            selected_is_main=False,
            main_selected_sections=DEFAULT_MAIN_SELECTED_SECTIONS,
            main_global_encoders=(1, 2, 3, 4),
        )

        self.assertEqual(assignments, {i: f"s{i}" for i in range(1, 17)})
        self.assertEqual(warnings, [])

    def test_layout_without_main_section_skips_main_candidates_without_warnings(self):
        full_selected_sections = [
            {"source": "selected_tagged", "encoders": range(1, 17)},
        ]
        selected = [(f"s{i}", parse_tag(f"!S{i}", "!")) for i in range(1, 17)]
        main = [(f"m{i}", parse_tag(f"!M{i}", "!")) for i in range(1, 17)]

        assignments, warnings = assign_sections(
            full_selected_sections,
            selected,
            main,
            selected_is_main=False,
            main_selected_sections=DEFAULT_MAIN_SELECTED_SECTIONS,
        )

        self.assertEqual(assignments, {i: f"s{i}" for i in range(1, 17)})
        self.assertEqual(warnings, [])

    def test_no_candidates(self):
        assignments, warnings = assign_sections(
            DEFAULT_SECTIONS, [], [], selected_is_main=False
        )

        self.assertEqual(assignments, {})
        self.assertEqual(warnings, [])


if __name__ == "__main__":
    unittest.main()
