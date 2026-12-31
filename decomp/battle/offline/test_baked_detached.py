"""The full-field shadow probe must catch moving marks and preserve real bodies."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from baked_detached import Body, Mark, Pixels, decision, inspect, parse


class ShadowTests(unittest.TestCase):
    def setUp(self):
        self.none = Pixels(0, 0, 0, 0)
        self.a = Body(3051008, 7054416, 1, 490, 42, 31, self.none)
        self.mark = Mark(489, 3050532, 130, 0, 1, 1, 395, 52,
                         Pixels(0, 889, 0, 124), (self.a,))
        self.plain = replace(self.mark, pixels=self.none)

    def test_escort_248_departure_between_holds(self):
        self.assertEqual(decision(self.mark, self.plain), "new")
        # Do not require stationary pixels, two fields or a minimum brightness.
        speck = replace(self.mark, pixels=Pixels(0, 1, 0, 1))
        self.assertEqual(speck.status(), "alone")
        self.assertEqual(self.plain.status(), "clear")

    def test_visible_owner_can_be_in_centre_or_on_same_edge(self):
        for pixel in (Pixels(0, 0, 1, 1), Pixels(0, 1, 0, 1)):
            owner = replace(self.a, pixels=pixel)
            self.assertEqual(replace(self.mark, bodies=(owner,)).status(), "owner")
        other = replace(self.a, pixels=Pixels(73, 0, 0, 50))
        self.assertEqual(replace(self.mark, bodies=(other,)).status(), "opposite")

    def test_other_teammate_cannot_cover_a_missing_owner(self):
        neighbour = replace(self.a, slot=0, pixels=Pixels(0, 87, 0, 42))
        self.assertEqual(replace(self.mark, bodies=(neighbour, self.a)).status(), "alias")
        self.assertEqual(replace(self.mark, bodies=()).status(), "unbound")

    def test_original_motion_and_actor_pushed_offscreen_are_different(self):
        control = replace(self.plain, pixels=Pixels(0, 24, 0, 4))
        self.assertEqual(decision(self.mark, control), "both")
        owner = replace(self.a, pixels=Pixels(0, 30, 0, 23))
        self.assertEqual(decision(self.mark, replace(control, bodies=(owner,))), "lost_owner")
        for key in ("field", "tag", "kind", "role", "member", "slot"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "role"):
                decision(self.mark, replace(control, **{key: 5}))

    def test_repeated_clock_and_same_owner_keep_each_field(self):
        record = b"489,3050532,130,0,1,1,395,52,0,889,0,124,3051008,7054416,1,490,42,31,0,0,0,0\n"
        marks, stats = parse(record + record.replace(b"489,", b"490,") + b"end,12,4,2\n")
        self.assertEqual(marks[489, 3050532], self.mark)
        self.assertEqual(marks[490, 3050532], replace(self.mark, field=490))
        self.assertEqual(stats["visible"], 2)
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            parse(record * 2 + b"end,12,4,2\n")
        with self.assertRaisesRegex(ValueError, "missing requested"):
            parse(record + b"end,12,1,1\n", requested={(490, 3050532)})

    def test_only_a_positive_sample_can_replace_a_full_comparison(self):
        proof = b"550,32208,31888,7050832,10,0,0,33\n"
        _, stats = parse(b"end,100,5,0\n", proof)
        self.assertEqual(stats["witnesses"], 1)
        for bad in (proof * 2, proof.replace(b"10,0,0,33", b"0,0,0,0"),
                    proof.replace(b"10,0,0,33", b"1,0,0,33")):
            with self.assertRaises(ValueError):
                parse(b"end,100,5,0\n", bad)

    def test_missing_or_truncated_traces_fail(self):
        for data in (b"", b"end,2,0,1\n", b"end,3,1,0\ntruncated", b"end,1,2,0\n"):
            with self.assertRaises(ValueError):
                parse(data)
        with self.assertRaises(ValueError):
            Pixels(0, 3, 0, 0)

    @patch("baked_detached.capture")
    def test_same_camera_context_is_required(self, capture):
        from collections import Counter
        row = dict(size=100, ground=1, inputs={"ground": True})
        root = b"489,1,4,83,-1,-1,196,7,99\n"
        cmd = ["sim", "boot", "30000", "23"]
        key = 489, 3050532
        run = ({"size": 100}, b"calls", root, b"")
        wide = (run, {key: self.mark}, Counter(submitted=1))
        capture.side_effect = [wide, (run, {key: self.plain}, Counter())]
        _, records = inspect(cmd, {}, ".", run[1:3], row)
        self.assertEqual((records[0]["verdict"], records[0]["clock"]), ("new", 83))
        self.assertEqual(cmd[3], "23")
        self.assertEqual(capture.call_args.args[0][3], "0")
        shifted = (run[0], run[1], root.replace(b",83,", b",84,"), b"")
        capture.side_effect = [wide, (shifted, {key: self.plain}, Counter())]
        with self.assertRaisesRegex(ValueError, "different 4:3"):
            inspect(cmd, {}, ".", run[1:3], row)
        capture.side_effect = [wide]
        with self.assertRaisesRegex(ValueError, "count"):
            inspect(cmd, {}, ".", run[1:3], dict(row, ground=2))


if __name__ == "__main__":
    unittest.main()
