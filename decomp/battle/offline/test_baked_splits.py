"""A pair can already be over on one route and regress on a different one."""
import unittest

import numpy as np

from baked_splits import together, compare


def shots(*rows, lives=True):
    return {(1, lives): [np.array(row, np.int32) for row in rows]}


class SplitTurns(unittest.TestCase):
    def test_delay_and_hold(self):
        a, b = np.array([1, 2, 3]), np.array([10, 20])
        self.assertEqual(together(a, b, 2).tolist(), [11, 12, 13, 23])
        self.assertEqual(together(b, a, 0).tolist(), [11, 22, 23])

    def test_new_shot_in_old_pair(self):
        old = shots([700, 700], [680, 680])
        new = shots([700, 700], [680, 681])
        other = shots([600])
        rows = list(compare(new, other, old, other, {1: True}, 0, 1280))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][-6:], (1300, 1300, 2, 0, -1, 0))
        self.assertEqual(rows[1][-6:], (1280, 1281, 1, 1, 1, 1))

    def test_no_new_peak_but_higher(self):
        old, new = shots([700, 690]), shots([700, 694])
        other = shots([600])
        row, = compare(new, other, old, other, {1: True}, 0, 1280)
        self.assertEqual(row[-6:], (1300, 1300, 2, 0, -1, 1))

    def test_no_double_kill_of_lone_target(self):
        a = shots([800], lives=False)
        self.assertEqual(list(compare(a, a, a, a, {1: False}, 30, 1280)), [])
        self.assertEqual(len(list(compare(a, a, a, a, {1: True}, 30, 1280))), 1)

    def test_fail_on_unmatched_clocks(self):
        a = shots([800])
        with self.assertRaises(ValueError):
            list(compare(a, a, a, shots([800, 801]), {1: True}, 30, 1280))
