"""Test reviewed unit movements separately from the disc-level render check."""
import unittest
from dataclasses import replace
from unittest.mock import patch
from io import StringIO

from wide_cases import push_at
from wide_mount_holds import COMMON_HOLDS, Hold, held, with_holds


class MountHolds(unittest.TestCase):
    def setUp(self):
        self.hold = Hold(1119, 9, 11, 16, 20, 37, 42, -236)

    def test_no_gap_on_the_hold(self):
        rows = list(self.hold.legs())
        self.assertEqual(rows, [(16, 20, "out", -236), (21, 36, "all", -236), (37, 42, "in", -236)])
        for t in range(15, 44):
            self.assertEqual(sum(a <= t <= b for a, b, _, _ in rows), int(16 <= t <= 42))
        self.assertAlmostEqual(push_at(rows, 16), -236/5)
        self.assertAlmostEqual(push_at(rows, 42), -236/6)
        self.assertEqual({push_at(rows, t) for t in range(20, 38)}, {-236})
        self.assertEqual(push_at(rows, 15), 0)
        self.assertEqual(push_at(rows, 43), 0)

    def test_third_target_stays_out_until_the_transfer(self):
        # The long ship reaches the right margin as the camera pans.
        # At 352 the weapon takes the target straight through the centre.
        for edition in ("sp", "original"):
            hold, = [h for h in held(edition, "scene")["TWP", 52]
                     if (h.sequence, h.actor) == (1, 15)]
            legs = list(hold.legs())
            self.assertEqual({push_at(legs, t) for t in range(253, 352)}, {148})
            self.assertEqual([push_at(legs, t) for t in (247, 352, 353)], [0, 0, 0])

    def test_boundaries(self):
        start = replace(self.hold, start=0, first=0)
        self.assertEqual(list(start.legs()), [(0, 36, "all", -236), (37, 42, "in", -236)])
        end = replace(self.hold, end=37)
        self.assertEqual(list(end.legs()), [(16, 20, "out", -236), (21, 37, "all", -236)])
        flat = replace(self.hold, start=20, through=20, end=20, push=122)
        self.assertEqual(list(flat.legs()), [(20, 20, "all", 122)])

    def test_malformed_windows(self):
        for changes in (dict(actor=0), dict(file=0), dict(start=-1), dict(first=15),
                        dict(through=19), dict(end=36), dict(push=0), dict(sequence=-1)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(self.hold, **changes)
        with self.assertRaises(ValueError):
            list(replace(self.hold, through=20).legs())

    def test_scan_and_manual_move(self):
        record = ("TWP", 1119, 2, 9, 11, 14, 26, "all", -50)
        adjusted = with_holds([record], [self.hold])
        self.assertEqual(len(adjusted), 4)
        self.assertEqual(push_at([r[5:] for r in adjusted], 16), -50)
        self.assertEqual(push_at([r[5:] for r in adjusted], 22), -236)
        self.assertEqual(len(with_holds([record], [replace(self.hold, actor=12, push=33)])), 4)
        with self.assertRaises(ValueError):
            with_holds([record], [replace(self.hold, push=33)])

    def test_common_camera_wait_is_not_a_weapon_move(self):
        rows = with_holds([], COMMON_HOLDS, "TRICMN")
        self.assertEqual(len(rows), 4)
        for j, actor in ((8, 3), (12, 4)):
            moves = [r[5:] for r in rows if r[:5] == ("TRICMN", 2, 2, j, actor)]
            self.assertEqual([push_at(moves, t) for t in (153, 154, 155, 156, 157, 164, 165)],
                             [0, 80, 80, 80, 80, 10, 0])
        opposite = ("TRICMN", 2, 2, 8, 3, 157, 159, "all", -8)
        with self.assertRaises(ValueError):
            with_holds([opposite], COMMON_HOLDS, "TRICMN")

    def test_conflicting_reviews(self):
        header = "edition," + ",".join(Hold.__annotations__) + "\n"
        row = "sp,1119,9,11,16,20,37,42,-236\n"
        with patch("wide_mount_holds.Path.open", return_value=StringIO(header + row*2)):
            with self.assertRaises(ValueError):
                held("sp")
        with patch("wide_mount_holds.Path.open", return_value=StringIO(header + row)):
            self.assertEqual(held("original"), {})

    def test_prepared_attacker_and_target_checks(self):
        header = "edition," + ",".join(Hold.__annotations__) + ",check\n"
        actor = "sp,513,1,25,29,29,38,38,-112,"
        target = "sp,1119,9,11,16,20,37,42,-236,model\n"
        with patch("wide_mount_holds.Path.open", side_effect=lambda: StringIO(
                header + target + actor + "scene\n")):
            self.assertEqual(set(held("sp")), {("TWP", 1119), ("TWP", 513)})
            self.assertEqual(set(held("sp", "model")), {("TWP", 1119)})
            self.assertEqual(set(held("sp", "scene")), {("TWP", 513)})
        for entries in [actor + "scene\n" + actor + "model\n", actor + "unknown\n"]:
            with patch("wide_mount_holds.Path.open", return_value=StringIO(header + entries)):
                with self.assertRaises(ValueError):
                    held("sp", "scene")

    def test_representative_wide_ship(self):
        reviews = held("sp")[("TWP", 1119)]
        self.assertIn(self.hold, reviews)
        self.assertEqual({h.sequence for h in reviews if h.first == 20 and h.through == 37}, {9, 10, 11})


if __name__ == "__main__":
    unittest.main()
