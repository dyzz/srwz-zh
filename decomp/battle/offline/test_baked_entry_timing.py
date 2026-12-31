"""Tests use small paired contribution counts, without requiring game assets."""
import unittest
from baked_entry_timing import timing, compare


def rows(*wide, plain=(19, 20, 0, 0, 0, 0, 48, 49, 701, 700)):
    if not wide:
        wide = (20, 21, 0, 0, 0, 0, 515, 524, 1295, 1296)
    return [(i+1, 175+i//2, w, p) for i, (w, p) in enumerate(zip(wide, plain, strict=True))]


class EntryTiming(unittest.TestCase):
    def test_broader_silhouette_does_not_mean_earlier(self):
        r = timing(rows(), 176)
        self.assertEqual(r["early"], [])
        self.assertEqual(r["wide_entry"], r["plain_entry"])
        self.assertEqual(r["at_entry"], dict(wide=515, plain=48))

    def test_holes_separate_flashes_and_reversal_finds_regression(self):
        old = rows(20, 21, 1, 0, 16, 18, 515, 524, 1295, 1296)
        r = compare(old, rows(), 176)
        self.assertEqual([a["fields"] for a in r["before"]["spans"]], [1, 2])
        self.assertEqual(r["after"]["spans"], [])
        self.assertEqual(r["changes"]["early"]["removed"],
                         compare(rows(), old, 176)["changes"]["early"]["added"])

    def test_reduced_count_can_hide_a_new_single_field(self):
        old = rows(20, 21, 7, 12, 0, 0, 515, 524, 1295, 1296)
        new = rows(20, 21, 0, 0, 0, 1, 515, 524, 1295, 1296)
        self.assertEqual(compare(old, new, 176)["changes"]["early"]["added"], [(6, 177)])

    def test_do_not_round_an_entry_to_a_whole_clock(self):
        q = rows(plain=(19, 20, 0, 0, 0, 0, 0, 1, 701, 700))
        self.assertEqual(timing(q, 176)["early"], [(7, 178, 515)])
        self.assertFalse(timing(rows(20, 21, 0, 0, 0, 0, 0, 1, 700, 800), 176)["retained"])

    def test_shadow_and_body_are_independent(self):
        result = compare(rows(), rows(), 176, new_shadows=[(5, 177, 1), (7, 178, 1)])
        self.assertEqual(result["changes"]["orphan"]["added"], [(5, 177)])
        self.assertEqual(result["changes"]["early"]["added"], [])
        self.assertEqual(result["after"]["shadows"], 2)

    def test_unknowns_and_restarted_shots_do_not_pass(self):
        for data in ([], rows()[1:3]+rows()[4:], rows(plain=(0,)*10),
                     rows()[:4]+rows()[2:], rows()[:-2], rows(plain=(0, 0, 2, 0, 0, 0, 1, 2, 3, 4))):
            with self.assertRaises(ValueError):
                timing(data, 176)
        for samples in ([(1, 175, 1)]*2, [(7, 177, 1)], [(42, 180, 1)], [(2, 175, -1)]):
            with self.assertRaises(ValueError):
                timing(rows(), 176, shadows=samples)

    def test_original_drift_blocks_comparison(self):
        with self.assertRaises(ValueError):
            compare(rows(), rows(plain=(19, 20, 0, 0, 0, 0, 48, 50, 701, 700)), 176)


    def test_first_plain_glint_does_not_hide_later_exposure(self):
        q = rows(20, 21, 0, 3, 17, 0, 515, 524, 1295, 1296,
                 plain=(0, 0, 0, 1, 0, 0, 48, 49, 701, 700))
        r = timing(q, 176, reference_clock=178)
        self.assertEqual(r["prior_plain"], [(4, 176, 1)])
        self.assertEqual(r["early"], [(4, 176, 3), (5, 177, 17)])
        self.assertEqual(r["plain_entry"], (7, 178))
        for bad in (175, 177, 179, 214):
            with self.assertRaises(ValueError):
                timing(q, 176, reference_clock=bad)
