from dataclasses import replace
import unittest

from baked_detached import Pixels
from baked_interrupted_entry import exit_turns, interrupted, measure, turns
from baked_reentry import Presence


class InterruptedEntryTests(unittest.TestCase):
    def setUp(self):
        # A moving wing, two fields with an interior witness, a measured gap,
        # then a genuine entrance in the same camera.
        self.clocks = {f: (6, 8, f // 2) for f in range(1, 20)}
        self.points = [
            Presence(f, 50, 1000, 128, 1, 0, 2, -510 + f * 6, 90, 8, 3, Pixels(2200, 0, 18, 150))
            for f in self.clocks]
        for j in range(3, 5):
            self.points[j] = replace(self.points[j], mode=2, pixels=Pixels(0, 0, 200, 95))
        for j in range(9, 15):
            self.points[j] = replace(self.points[j], mode=0, pixels=Pixels(0, 0, 0, 0))
        for j in range(15, 19):
            self.points[j] = replace(self.points[j], x=-90, pixels=Pixels(0, 0, 20000, 180))

    def events(self, **settings):
        return list(interrupted(reversed(self.points), self.clocks, **settings))

    def test_moving_sliver_and_repeated_clocks(self):
        event, = self.events()
        self.assertEqual((event["count"], event["empty"], event["returned"]), (9, 6, 16))
        self.assertEqual((event["dx"], event["witness"], event["measured_edge"]), (48, 2, 2200))
        self.assertTrue(event["reaches_center"])

    def test_original_tip_is_measured(self):
        wide = {(p.field, p.identity()): replace(p, mode=3, pixels=Pixels(2300, 0, 18, 140))
                for p in self.points[:9]}
        plain = {k: replace(p, pixels=Pixels(22, 0, 0, 98)) for k, p in wide.items()}
        result, = measure(self.events(), wide, plain)
        self.assertEqual((result["increased"], result["original_empty"], result["original_peak"]), (9, 0, 22))
        self.assertEqual(result["maximum"]["increment"], 2296)
        same, = measure(self.events(), wide, wide)
        self.assertIsNone(same["maximum"])
        plain.popitem()
        with self.assertRaises(ValueError):
            list(measure(self.events(), wide, plain))

    def test_no_merger_across_cuts_and_clock_reset(self):
        for replacement in [(7, 8, 7), (6, 9, 7), (6, 8, 0)]:
            self.clocks[14] = replacement
            self.assertFalse(self.events())

    def test_unknown_is_not_absent(self):
        self.points[12] = replace(self.points[12], mode=1)
        self.assertFalse(self.events())
        self.points.pop(12)
        self.assertFalse(self.events())

    def test_matched_entity_and_unchanged_side(self):
        initial = self.points[4]
        for override in (dict(tag=99), dict(node=90), dict(member=2), dict(role=0), dict(slot=1)):
            self.points[4] = replace(initial, **override)
            # The four subsequent fields form a valid new visit by themselves.
            event, = self.events()
            self.assertEqual((event["start"], event["count"]), (6, 4))
            self.assertFalse(self.events(minimum=5))
        for value in (388, -25):
            self.points[4] = replace(initial, x=value)
            self.assertFalse(self.events())

    def test_motion_without_a_break_does_not_match(self):
        self.assertFalse(self.events(minimum=10))
        self.assertFalse(self.events(gap=7))
        for j in range(9, 15):
            self.points[j] = replace(self.points[j], mode=3, pixels=Pixels(300, 0, 8, 123))
        self.assertFalse(self.events())

    def test_exit_or_unmeasured_return_is_not_an_interruption(self):
        self.points = self.points[:15]
        self.assertFalse(self.events())

    def test_bad_clock_or_duplicate_is_rejected(self):
        with self.assertRaises(ValueError):
            self.events(gap=0)
        self.points.append(self.points[-1])
        with self.assertRaises(ValueError):
            self.events()
        del self.clocks[1]
        with self.assertRaises(ValueError):
            self.events()


class ExitTurnTests(unittest.TestCase):
    def setUp(self):
        self.clocks = {f: (6, 2, f // 2) for f in range(1, 17)}
        self.points = [Presence(f, 16, 17, 128, 0, 1, 2, x, 90, 8, 3, Pixels(200, 0, 12, 60))
                       for f, x in enumerate([-180, -400, -712, -778, -778, -766, -757, -748,
                                              -739, -730], 1)]
        self.points.extend(replace(self.points[-1], field=i, mode=0, pixels=Pixels(0, 0, 0, 0))
                           for i in range(11, 17))

    def test_counts_only_the_returning_tip(self):
        event, = exit_turns(self.points, self.clocks)
        self.assertEqual((event["apex"], event["start"], event["end"], event["dx"]), (5, 6, 10, 48))
        self.assertFalse(list(exit_turns(self.points, self.clocks, drift=50)))
        self.assertFalse(list(exit_turns(self.points[1:], self.clocks)))
        self.assertFalse(list(exit_turns(self.points[:-1], self.clocks)))

    def test_continuous_exit_and_partial_gaps(self):
        self.points[12] = replace(self.points[12], mode=1)
        self.assertFalse(list(exit_turns(self.points, self.clocks)))
        self.points[12] = replace(self.points[12], mode=0)
        self.points[9] = replace(self.points[9], x=-810)
        self.assertFalse(list(exit_turns(self.points, self.clocks)))


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.clocks = {f: (6, 1, 335 + (f - 1) // 2) for f in range(1, 37)}
        self.points = [
            Presence(f, 140940, 31, 128, 1, 2, 6, 569 - 0.8 * f, 75, 8, 3,
                     Pixels(0, 2200, 10, 180)) for f in self.clocks]
        for j in range(6):
            self.points[j] = replace(self.points[j], mode=0, pixels=Pixels(0, 0, 0, 0))
        for j in range(24, 34):
            self.points[j] = replace(self.points[j], mode=2, pixels=Pixels(0, 0, 10, 180))
        for j in range(34, 36):
            self.points[j] = replace(self.points[j], x=-7, pixels=Pixels(0, 0, 5954, 135))

    def events(self, **kw):
        return list(turns(reversed(self.points), self.clocks, **kw))

    def test_only_the_wing_is_paired(self):
        self.assertFalse(list(interrupted(self.points, self.clocks)))
        event, = self.events()
        self.assertEqual((event["first"], event["last"], event["return_clock"]), (338, 351, 352))
        self.assertEqual((event["empty_before"], event["count"], event["witness"]), (6, 28, 10))
        wide = {(p.field, p.identity()): replace(p, mode=3, pixels=Pixels(0, 2200, 10, 180))
                for p in self.points[6:34]}
        plain = {k: replace(p, pixels=Pixels(0, 0, 24, 128)) for k, p in wide.items()}
        center = self.points[34]
        with self.assertRaises(ValueError):
            list(measure(self.events(), wide, plain))
        wide[35, center.identity()] = plain[35, center.identity()] = center
        result, = measure(self.events(), wide, plain)
        self.assertEqual(result["center"]["wide"], 5954)
        self.assertEqual((result["increased"], result["original_empty"]), (28, 0))
        self.assertFalse(self.events(jump=600))
        self.points = [replace(p, x=-p.x) for p in self.points]
        self.assertEqual(self.events()[0]["side"], "left")

    def test_smooth_entry_or_unmeasured_transfer(self):
        self.points[33] = replace(self.points[33], x=306)
        self.points[34] = replace(self.points[34], x=290)
        self.assertFalse(self.events())
        self.points[34] = replace(self.points[34], x=2, mode=1, pixels=Pixels(0, 0, 0, 0))
        self.assertTrue(self.events()[0]["center_unmeasured"])

    def test_gap_actor_and_camera_must_match(self):
        self.assertFalse(self.events(gap=7))
        for i, changes in [(3, dict(mode=1)), (34, dict(node=7)), (20, dict(x=-400))]:
            previous = self.points[i]
            self.points[i] = replace(previous, **changes)
            self.assertFalse(self.events())
            self.points[i] = previous
        self.clocks[35] = (6, 2, 352)
        self.assertFalse(self.events())
        with self.assertRaises(ValueError):
            self.events(jump=0)


if __name__ == "__main__":
    unittest.main()
