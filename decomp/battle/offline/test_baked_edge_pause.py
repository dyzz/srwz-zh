import unittest
from dataclasses import replace
from baked_edge_pause import Measurement, paired, pauses


def sequence(xs, *, mirror=False, count=400):
    return [Measurement(2 * t + i, t, 0, count + i,
                        639 - x if mirror else 0, 639 if mirror else x)
            for t, x in enumerate(xs) for i in (0, 1)]


class HorizontalStops(unittest.TestCase):
    def test_exit_shaking_on_the_other_axis(self):
        for mirror in (False, True):
            result, = pauses(sequence([271, 188, 17, 16, 16, 18, 15, 0], mirror=mirror))
            self.assertEqual((result.first, result.last, result.start, result.end), (2, 6, 4, 13))
            self.assertEqual(result.side, "right" if mirror else "left")
            self.assertEqual(result.peak_pixels, 401)

    def test_anchored_but_continuously_arriving(self):
        self.assertFalse(pauses(sequence([0, 14, 28, 41, 55, 68])))
        self.assertFalse(pauses(sequence([31, 70, 109], mirror=True)))

    def test_drift_is_bounded_over_the_whole_window(self):
        self.assertFalse(pauses(sequence([1, 4, 7, 10, 13, 16])))
        self.assertTrue(pauses(sequence([52, 53, 57])))
        self.assertFalse(pauses(sequence([52, 53, 58])))

    def test_elapsed_fields_do_not_replace_clocks(self):
        self.assertFalse(pauses([replace(q, clock=7) for q in sequence([12] * 20)]))
        self.assertFalse(pauses(sequence([12] * 3)[1:]))

    def test_same_signal_in_original_view_breaks_hold(self):
        rows = sequence([9] * 5)
        rows[5] = replace(rows[5], plain_pixels=1)
        self.assertFalse(pauses(rows))

    def test_must_be_entirely_in_one_margin(self):
        self.assertFalse(pauses(sequence([80] * 5)))
        self.assertTrue(pauses(sequence([79] * 3)))
        self.assertFalse(pauses(sequence([16] * 5, count=2)))
        seq = sequence([10] * 4)
        seq[4:] = sequence([10] * 4, mirror=True)[4:]
        self.assertFalse(pauses(seq))

    def test_no_merging_over_gaps_or_cut(self):
        rows = sequence([14] * 4)
        self.assertFalse(pauses(rows[:4] + [replace(q, field=q.field + 1) for q in rows[4:]]))
        self.assertFalse(pauses(rows[:4] + [replace(q, clock=q.clock + 1) for q in rows[4:]]))
        self.assertFalse(pauses(rows[:4] + [replace(q, clock=q.clock - 2) for q in rows[4:]]))
        self.assertFalse(pauses(rows[:3] + rows[4:]))

    def test_changing_outer_boundary_is_also_motion(self):
        rows = sequence([45] * 4)
        self.assertFalse(pauses([replace(q, left=7 * q.clock) for q in rows]))

    def test_restarts_after_a_wide_span(self):
        results = pauses(sequence([10, 10, 10, 17, 18, 19]))
        self.assertEqual([(q.first, q.last) for q in results], [(0, 2), (3, 5)])

    def test_reject_bad_input(self):
        with self.assertRaises(ValueError):
            pauses(sequence([12] * 4), margin=360)
        with self.assertRaises(ValueError):
            pauses(sequence([12] * 4)[::-1])
        with self.assertRaises(ValueError):
            pauses(sequence([640]))

    def test_paired_isolations_use_different_signal_floors(self):
        def row(i, value):
            raw = [value, 0, 13, i * 30, i * 30 + 23] if value else [0]
            return [i // 2, "on", "off", [value, raw, raw if value >= 8 else [0], [0]]]
        a = {str(i): row(i, 12) for i in range(6, 12)}
        b = {str(i): row(i, 0) for i in range(6, 12)}
        self.assertEqual(pauses(paired(a, b))[0].start, 6)
        b["9"] = row(9, 1)
        self.assertFalse(pauses(paired(a, b)))
        b["9"] = row(10, 0)
        with self.assertRaises(ValueError):
            list(paired(a, b))
        del b["9"]
        with self.assertRaises(ValueError):
            list(paired(a, b))
