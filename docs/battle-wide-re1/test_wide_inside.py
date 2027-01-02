"""Movement across an aperture and tiny pieces left on the rim."""
import unittest
from unittest.mock import patch

from check_wide_fragments import glints
from check_wide_picture import reviewed_edges, reviewed_motion, verdict


class MotionReview(unittest.TestCase):
    def test_edge_reviews_do_not_cover_new_layers_or_a_neighbouring_pose(self):
        self.assertTrue(reviewed_edges())
        for n, *row in reviewed_edges():
            self.assertEqual(verdict({}, "TWP", n, row), "art")
            self.assertEqual(verdict({}, "TCI", n, row), "new")
            key = "TWP", n, row[0], row[1], row[2], row[5]
            old = (row[-1], row[8], row[10])
            known = {key: [(*old, "art")]}
            for offset in (1, 2, 3, 6, 7, 8, 9, 10, 11, 12):
                different = row.copy()
                different[offset] += 1
                self.assertEqual(verdict({}, "TWP", n, different), "new", (n, row, different))
                if row[0] == "leap" and different[9] == 1:
                    self.assertEqual(verdict(known, "TWP", n, different), "new", (n, row, different))
            known[key].append((*old, "fault"))
            self.assertEqual(verdict(known, "TWP", n, row), "fault")

    def test_signature_includes_clock_duration_contrast_and_place(self):
        items = reviewed_motion()
        self.assertTrue(items)
        for n, *row in items:
            self.assertEqual(verdict({}, "TWP", n, row), "art")
            self.assertEqual(verdict({}, "TCI", n, row), "new")
            for offset in (1, 2, 3, 6, 7, 8, 9, 10, 11, 12):
                different = row.copy()
                different[offset] += 1
                self.assertEqual(verdict({}, "TWP", n, different), "new", (n, row, different))

    def test_explicit_fault_takes_priority_over_motion_review(self):
        n, *row = next(iter(reviewed_motion()))
        key = "TWP", n, "inside", 2, row[2], ""
        known = {key: [(row[-1], row[8], row[10], "fault")]}
        self.assertEqual(verdict(known, "TWP", n, row), "fault")

    def test_glints_are_limited_to_the_two_source_bursts(self):
        mapping = {("TWP", 1109): (1126, "same"), ("TWP", 1139): (1139, "same"),
                   ("TWP", 1126): (1126, "other"), ("TWP", 995): (995, "same")}
        with patch("check_wide_fragments.sp_numbers", return_value=mapping):
            for n in (1109, 1139):
                self.assertEqual(glints(n), {(301, 0, 29, 121, 122, 23), (302, 8, 13, 123, 124, 5)})
            for n in (1126, 995):
                self.assertFalse(glints(n))


if __name__ == "__main__":
    unittest.main()
