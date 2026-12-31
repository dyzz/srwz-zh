import unittest

from baked_edge_targets import intervals


def trace(xs, side="left", *, power=65, area=83):
    n = 2 * len(xs)
    return dict(start=10, end=9 + n,
                anchors=[[10 + i, 103 + i // 2, xs[i // 2], -156 + i % 3] for i in range(n)],
                comparison=dict(fields=[
                    dict(field=10 + i, power=power, wide=area, left=area if side == "left" else 0,
                         right=area if side == "right" else 0, middle=0, plain=0)
                    for i in range(n)]))


class TargetWindowTests(unittest.TestCase):
    def test_stop_followed_by_flight(self):
        hits = intervals(trace([-392] * 20 + [-398, -408, -422, -440]))
        self.assertEqual([(q.first, q.last, q.start, q.end) for q in hits],
                         [(103, 122, 10, 49)])

    def test_moving_approach_and_right_side(self):
        hits = intervals(trace([510, 489, 452, 449, 450, 449, 449], "right"))
        self.assertEqual([(q.first, q.last, q.side) for q in hits],
                         [(105, 109, "right")])
        self.assertFalse(intervals(trace([10, 12, 14, 16, 18])))

    def test_long_last_clock_counts_once(self):
        a = trace([12] * 5)
        for z in a["anchors"][2:]:
            z[1] = 104
        self.assertFalse(intervals(a))

    def test_visibility_and_contrast(self):
        for key, value in [("plain", 1), ("power", 7)]:
            a = trace([10] * 5)
            a["comparison"]["fields"][5][key] = value
            self.assertFalse(intervals(a))
        self.assertFalse(intervals(trace([10] * 5, area=7)))
        a = trace([10] * 5)
        a["comparison"]["fields"][4].update(middle=1, left=82)
        self.assertFalse(intervals(a))

    def test_no_merge_across_gap(self):
        a = trace([10] * 4)
        for z in a["anchors"][4:]:
            z[1] += 1
        self.assertFalse(intervals(a))
        a["anchors"].pop()
        with self.assertRaises(ValueError):
            intervals(a)

    def test_partial_motion_and_clock_validation(self):
        a = trace([10] * 4)
        a["anchors"][3][2] += 50
        self.assertFalse(intervals(a))
        a["comparison"]["fields"][1]["field"] += 1
        with self.assertRaises(ValueError):
            intervals(a)
        with self.assertRaises(ValueError):
            intervals(trace([10] * 5), min_clocks=1)
