"""Unit tests for OXI_E16_Selected.labels."""

import unittest

import tests

# Keep tests imported first so tests/__init__.py adds remote_scripts/ to
# sys.path when `python3 -m unittest discover tests` runs from the repo root.
assert tests

from OXI_E16_Selected.labels import (  # noqa: E402
    dedupe_labels,
    make_label,
    make_title,
    to_ascii,
)


class ToAsciiTests(unittest.TestCase):
    def test_strips_accents_and_non_ascii(self):
        self.assertEqual(to_ascii("Café Drive 🎛️"), "Cafe Drive ")

    def test_replaces_control_chars_and_collapses_whitespace(self):
        self.assertEqual(to_ascii("Low\t\tPass\n\rFilter\x7f"), "Low Pass Filter ")

    def test_only_printable_ascii_bytes_remain(self):
        result = to_ascii("Über\x00\x1f  Synth — 100%")
        for ch in result:
            self.assertGreaterEqual(ord(ch), 0x20)
            self.assertLessEqual(ord(ch), 0x7E)


class MakeLabelTests(unittest.TestCase):
    def test_single_word_consonants(self):
        self.assertEqual(make_label("Cutoff", {}), "Ctff")

    def test_two_words_shared_budget(self):
        self.assertEqual(make_label("Filter Cutoff", {}), "FlCt")
        self.assertEqual(make_label("Filter Res", {}), "FlRs")

    def test_short_word_passes_unused_budget_to_next_word(self):
        self.assertEqual(make_label("A-Reverb", {}), "ARvr")

    def test_four_chars_or_fewer_unchanged(self):
        self.assertEqual(make_label("HPF", {}), "HPF")
        self.assertEqual(make_label("Gain", {}), "Gain")

    def test_punctuation_in_word_does_not_crash(self):
        label = make_label("Dry/Wet", {})
        self.assertEqual(len(label), 4)
        self.assertEqual(label, "DryW")

    def test_accented_characters_become_ascii_only(self):
        label = make_label("Café Drive", {})
        self.assertTrue(all(0x20 <= ord(c) <= 0x7E for c in label))
        self.assertEqual(label, "CfDr")

    def test_empty_and_whitespace_only_return_empty(self):
        self.assertEqual(make_label("", {}), "")
        self.assertEqual(make_label("   \t\n", {}), "")

    def test_short_name_table_case_insensitive_hit(self):
        table = {"Filter Cutoff": "FltC", "High Pass": "HPF!!"}
        self.assertEqual(make_label("filter cutoff", table), "FltC")
        self.assertEqual(make_label("HIGH PASS", table), "HPF!")

    def test_five_or_more_words_takes_first_four_initials(self):
        self.assertEqual(make_label("One Two Three Four Five", {}), "OTTF")

    def test_three_words_two_one_one_split(self):
        self.assertEqual(make_label("Low Pass Filter", {}), "LwPF")

    def test_digits_count_as_consonants(self):
        self.assertEqual(make_label("3D Width", {}), "3DWd")

    def test_word_running_out_of_consonants_tops_up_with_vowels(self):
        self.assertEqual(make_label("Audio", {}), "Audi")


class DedupeLabelsTests(unittest.TestCase):
    def test_two_clashing_four_char_labels(self):
        self.assertEqual(
            dedupe_labels({1: "Filt", 2: "Filt"}),
            {1: "Filt", 2: "Fil2"},
        )

    def test_lowest_encoder_keeps_original_even_if_dict_unsorted(self):
        self.assertEqual(
            dedupe_labels({5: "Filt", 2: "Filt", 8: "Filt"}),
            {2: "Filt", 5: "Fil2", 8: "Fil3"},
        )

    def test_shorter_label_gets_suffix_appended_without_padding(self):
        self.assertEqual(
            dedupe_labels({1: "HPF", 2: "HPF", 3: "EQ", 4: "EQ", 5: "A", 6: "A"}),
            {1: "HPF", 2: "HPF2", 3: "EQ", 4: "EQ2", 5: "A", 6: "A2"},
        )

    def test_never_renames_a_label_that_did_not_clash(self):
        # "Fil2" on encoder 3 is unique, so it must stay; the duplicate
        # "Filt" on encoder 2 has to skip past it.
        self.assertEqual(
            dedupe_labels({1: "Filt", 2: "Filt", 3: "Fil2"}),
            {1: "Filt", 2: "Fil3", 3: "Fil2"},
        )

    def test_ten_or_more_duplicates_use_two_digit_suffix(self):
        result = dedupe_labels({enc: "Filt" for enc in range(1, 12)})
        self.assertEqual(result[1], "Filt")
        self.assertEqual(result[9], "Fil9")
        self.assertEqual(result[10], "Fi10")
        self.assertEqual(result[11], "Fi11")
        self.assertEqual(len(set(result.values())), 11)

    def test_clashes_are_case_sensitive(self):
        self.assertEqual(
            dedupe_labels({1: "Filt", 2: "filt"}),
            {1: "Filt", 2: "filt"},
        )

    def test_empty_labels_not_deduped(self):
        self.assertEqual(
            dedupe_labels({1: "", 2: "", 3: "HPF"}),
            {1: "", 2: "", 3: "HPF"},
        )

    def test_avoids_secondary_clash_with_existing_numbered_label(self):
        self.assertEqual(
            dedupe_labels({1: "Fil2", 2: "Filt", 3: "Filt"}),
            {1: "Fil2", 2: "Filt", 3: "Fil3"},
        )


class MakeTitleTests(unittest.TestCase):
    def test_main_track_returns_main(self):
        self.assertEqual(make_title("Master", is_main=True), "Main")

    def test_regular_track_cut_to_fifteen_ascii_chars(self):
        self.assertEqual(
            make_title("12345678901234567890", is_main=False),
            "123456789012345",
        )
        self.assertEqual(
            make_title("  Café Bassline Deluxe  ", is_main=False),
            "Cafe Bassline D",
        )

    def test_pinned_title_prefixes_asterisk_within_fifteen_chars(self):
        self.assertEqual(make_title("Drums", is_main=False, pinned=True), "*Drums")
        self.assertEqual(make_title("Master", is_main=True, pinned=True), "*Main")
        self.assertEqual(
            make_title("12345678901234567890", is_main=False, pinned=True),
            "*12345678901234",
        )
        self.assertEqual(make_title("", is_main=False, pinned=True), "")


if __name__ == "__main__":
    unittest.main()
