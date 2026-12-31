"""Regression for ground marks that rest beyond the old centre-only bound."""
from dataclasses import replace
import unittest

from wide_cases import push_at
from shadow_waits import Wait, add_waits, covered_motion, handled, vertically_clear, waits


class ShadowWaits(unittest.TestCase):
    def test_ground_exit_preserves_the_original_exit_only_on_a_verified_pair(self):
        from hashlib import sha256
        from unittest.mock import patch
        from push_wide_shadows import GROUND_EXITS, reviewed_ground_exit

        key = ("sp", 756, (2, 2), (2, 2, 6))
        bounds, original, baked = GROUND_EXITS[key]
        self.assertEqual(bounds, (101, 121, 164))
        self.assertEqual(len(bytes.fromhex(original)), 32)
        self.assertEqual(len(bytes.fromhex(baked)), 32)
        args = (*key, range(101, 122), range(101, 165), b"a", b"b")
        self.assertFalse(reviewed_ground_exit(*args))
        proof = bounds, sha256(b"a").hexdigest(), sha256(b"b").hexdigest()
        with patch.dict(GROUND_EXITS, {key: proof}):
            self.assertTrue(reviewed_ground_exit(*args))
            for index, replacement in ((0, "best"), (1, 739), (2, (2, 6)), (3, (2, 2, 5)),
                                       (4, ()), (4, range(101, 121)), (4, range(100, 122)),
                                       (5, range(101, 166)), (5, range(102, 165)),
                                       (6, b"c"), (7, b"d")):
                other = args[:index] + (replacement,) + args[index+1:]
                self.assertFalse(reviewed_ground_exit(*other))

    def test_camera_138_below_stage_is_not_an_exposed_wait(self):
        self.assertTrue(vertically_clear(269, 0, 1.2))
        self.assertTrue(vertically_clear(-269, 0, -1.2))
        self.assertFalse(vertically_clear(146, 0, 1))
        self.assertFalse(vertically_clear(269, -1, 1.2))
        self.assertFalse(vertically_clear(2020, 0, 1))

    def test_moving_camera_407_cannot_hide_a_second_wait(self):
        legs = [(7, 6, 217, 217, -82, -82), (7, 6, 218, 237, -164, -164)]
        poses = [(t, -420, .68) for t in range(217, 227)]
        self.assertTrue(covered_motion(legs, 6, poses))
        for track, items in ((7, poses), (6, []), (6, poses + [(240, -420, .68)]),
                             (6, [(218, 420, .68)]), (6, [(218, -355, .2)])):
            self.assertFalse(covered_motion(legs, track, items))
        self.assertFalse(covered_motion(legs * 2, 6, poses))

    def test_706_motion_only_extends_the_existing_shadow_at_three_clocks(self):
        from wide_cases import EDITION, moving_shadows, shadow_pushes

        n = 706 if EDITION == "sp" else 689
        # The actor needs a longer move. Its shadow already has a larger
        # displacement from 64 onwards. Repeating the actor's full curve
        # would incorrectly classify the entire stop as covered by motion.
        fixed = shadow_pushes()["TWP", n][2, 3][4]
        legs = moving_shadows()["TWP", n][2, 3]
        motion = [(a, b, "line", (x, y)) for _, k, a, b, x, y in legs if k == 4]
        active = [t for t in range(132) if push_at(motion, t)]
        self.assertEqual(active, [61, 62, 63])
        self.assertTrue(all(push_at(fixed, t) < push_at(motion, t) == 144 for t in active))
        self.assertFalse(covered_motion(legs, 4, [(t, 360, 1) for t in range(62, 74)]))
        full = [(61, 69, "line", (144, 144)), (70, 77, "line", (128, 16))]
        for t in range(132):
            self.assertEqual(push_at(fixed + motion, t), push_at(fixed + full, t), t)

    def setUp(self):
        self.wait = Wait(1198, 3, 5, 315, 31, 33, 135, 140, -576, 250, -122)

    def test_held_target_beyond_centre_cutoff(self):
        # The 250-unit target is magnified 2x. The original left edge of
        # the mark is outside 4:3 while almost 101 units enter 16:9.
        self.wait.check(315, 33, -576, 2, 1)
        self.wait.check(315, 61, -572, -2, 1)
        with self.assertRaisesRegex(ValueError, "still reaches"):
            replace(self.wait, push=-96).check(315, 33, -576, 2, 1)
        with self.assertRaisesRegex(ValueError, "still reaches"):
            self.wait.check(315, 33, -576, 2, .5)

    def test_motion(self):
        legs = [(a, z, "line", (p, q)) for a, z, p, q in self.wait.lines()]
        self.assertEqual([push_at(legs, t) for t in (30, 31, 32, 33, 135, 136, 140, 141)],
                         [0, -41, -81, -122, -122, -102, -20, 0])
        self.assertEqual(list(replace(self.wait, start=33, through=33, end=33).lines()),
                         [(33, 33, -122, -122)])

    def test_source_must_match(self):
        for values in (dict(shadow=0), dict(x=576), dict(end=316), dict(first=30), dict(width=0)):
            with self.assertRaises(ValueError):
                replace(self.wait, **values)
        for clock, x, length in ((33, -560, 315), (61, 576, 315), (31, -210, 315), (33, -576, 314)):
            with self.assertRaisesRegex(ValueError, "changed ground track"):
                self.wait.check(length, clock, x, 2, 1)

    def test_disjoint_movement(self):
        prior = [("TWP", 1198, 2, 3, 5, 20, 30, -6, -3)]
        self.assertEqual(len(add_waits(prior, [self.wait])), 4)
        with self.assertRaisesRegex(ValueError, "competing"):
            add_waits(prior, [replace(self.wait, start=30)])
        self.assertEqual(len(prior), 1)

    def test_both_scans_see_the_same_hold(self):
        records = waits("sp")[1256]
        self.assertTrue(handled(records, (2, 1, 4), [40, 68, 95]))
        self.assertFalse(handled(records, (2, 1, 4), [40, 68, 96]))
        self.assertFalse(handled(records, (2, 1, 5), [40, 68, 95]))
        self.assertFalse(handled(records, (3, 1, 4), [40, 68, 95]))
        self.assertFalse(handled(records, (2, 1, 4), []))

    def test_reviewed_source(self):
        # Keep the original 4:3 interpolation intact up to the key at 33.
        sampled = replace(self.wait, start=33)
        self.assertIn(sampled, waits("sp")[1198])
        self.assertNotIn(self.wait, waits("sp")[1198])
        self.assertEqual(min(row[0] for row in sampled.lines()), 33)
        self.assertFalse(any(w.file == 1198 and w.sequence == 3 and w.shadow != 5
                             for w in waits("sp")[1198]))


if __name__ == "__main__":
    unittest.main()
