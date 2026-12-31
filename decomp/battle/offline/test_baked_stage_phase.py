import unittest

from baked_stage_phase import compare_durations, field_extent, timing_header


class StageBackground(unittest.TestCase):
    def test_changes_the_stage_only(self):
        main = "case 20:\n    count = stage ? 11 : back ? 12 : 13;\n    break;"
        self.assertEqual(timing_header(main), main.replace("? 11", "? 12"))
        for source in ("", main * 2, main.replace("20:", "21:"), main.replace(" 11", " 10")):
            with self.assertRaises(ValueError):
                timing_header(source)

    def test_missing_cut_repeat(self):
        a = {21: ((1, 0),), 22: ((1, 1),), 23: ((1, 1),)}
        b = {35: ((1, 0),), 36: ((1, 0),), 37: ((1, 1),), 38: ((1, 1),)}
        record = compare_durations(a, b)
        self.assertTrue(record["comparable"])
        self.assertEqual(record["paired"], 3)
        self.assertEqual(record["changes"][0]["observed_only"], [36])
        self.assertFalse(compare_durations(a, {**b, 38: ((2, 1),)})["comparable"])

    def test_distinguish_a_gap_from_a_continuous_repeat(self):
        a = {1: ((1, 0),)}
        b = {5: ((1, 0),), 7: ((1, 0),)}
        self.assertFalse(compare_durations(a, b)["comparable"])

    def test_keep_early_shadow_from_either_phase(self):
        a = [(5, 2, 2, 0, []), (6, 2, 2, 1, []), (7, 2, 2, 2, [1])]
        b = [(9, 2, 2, 0, []), (10, 2, 2, 0, []), (11, 2, 2, 1, [3]),
             (12, 2, 2, 2, [5]), (13, 3, 2, 2, [])]
        q = field_extent(a, b)
        self.assertTrue(q[0]["sensitive"])
        self.assertFalse(q[0]["observed"])
        self.assertTrue(q[1]["sensitive"] and q[1]["observed"])
        self.assertFalse(q[2]["sensitive"])
        self.assertTrue(q[3]["incomplete"])
        self.assertEqual(q[1]["hits"], (0, 1))

    def test_reject_unmeasured(self):
        a = [(1, 0, 0, 0, [])]
        for b in ([], a * 2, [(1, 0, 0, 0, None)], [(1, 0, 0, -1, [])]):
            with self.assertRaises(ValueError):
                field_extent(a, b)
