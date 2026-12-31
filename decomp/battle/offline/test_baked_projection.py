from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from baked_ground import Ground
from baked_projection import active, counterpart, paired, score, spans, verdict


class ShadowProjection(TestCase):
    def setUp(self):
        self.bar = Ground.parse(b"769,113276,130,128,100,15,1,0,2012,-1,1.0405,0.5202")
        self.spot = Ground.parse(b"717,101396,130,128,110,18,1,0,2002,108,2,1")

    def test_transient_far_vertex(self):
        hits = active([self.bar, self.spot])
        self.assertEqual(set(hits), {(769, 113276), (717, 101396)})
        for v in (self.bar, self.spot):
            self.assertTrue(v.candidate())
            self.assertTrue(replace(v, x=-v.x, sx=-v.sx).overflow())
            self.assertFalse(replace(v, x=1800).overflow())
        with self.assertRaises(ValueError):
            active([self.spot, self.spot])

    def test_vertical_overflow_can_reenter_the_middle(self):
        far = replace(self.bar, x=3, y=-2040, sy=-1)
        self.assertTrue(far.vertical_wrap())
        self.assertTrue(far.candidate())
        self.assertFalse(replace(far, y=2020).candidate())
        for field in ("alpha", "width", "height", "sx", "sy"):
            self.assertFalse(replace(far, **{field: 0}).overflow())
        self.assertTrue(replace(self.spot, y=122.99).overflow())
        self.assertFalse(replace(self.spot, y=123).overflow())

    def test_compare_same_draw_not_same_index(self):
        keys = active([self.bar])
        self.assertEqual(counterpart([self.spot], keys), {})
        b = replace(self.bar, x=101)
        self.assertEqual(counterpart([self.spot, b], keys), {(769, 113276): b})
        for bad in ([b, b], [replace(b, role=9)], [replace(b, member=1)], [replace(b, width=9)]):
            with self.assertRaises(ValueError):
                counterpart(bad, keys)

    def test_visible_in_which_aspect(self):
        empty, visible = (0, 0, 0, 20, 7), (0, 0, 2, 0, 1)
        self.assertEqual(verdict(self.bar, empty, None, empty), "clear")
        self.assertEqual(verdict(self.bar, visible, None, empty), "new")
        self.assertEqual(verdict(self.bar, visible, self.bar, empty), "new")
        self.assertEqual(verdict(self.bar, visible, replace(self.bar, x=200), visible), "new_wrap")
        self.assertEqual(verdict(self.bar, visible, replace(self.bar, x=2078), visible), "changed_pose")
        self.assertEqual(verdict(self.bar, visible, replace(self.bar, alpha=90), visible), "changed_pose")
        self.assertEqual(verdict(self.bar, visible, self.bar, visible), "both")

    def test_all_regions_and_native_parity(self):
        a = np.zeros((448, 640, 4), np.uint8)
        b = a.copy()
        b[1, [0, 79, 80, 559, 560], 0] = 1
        b[367, 100, 2] = 11
        b[369, 60, 0] = 22
        b[2, 0, 1] = 44
        self.assertEqual(score(a, b, 769), (2, 1, 3, 1, 22))
        self.assertEqual(score(a, b, 770), (1, 0, 0, 0, 44))

    def test_timeline_and_bounded_pairs(self):
        raw = b"1,1,2,4,0,0,0,0,0\n2,1,2,5,0,0,0,0,0\n"
        self.assertEqual(spans(raw), {1: (1, 2, 4), 2: (1, 2, 5)})
        with self.assertRaises(ValueError):
            spans(raw + raw)
        runs = []

        def simulation(cmd, env, work, marks):
            self.assertEqual(env["GROUND_SKIP"], "113276")
            self.assertEqual(env["GROUND_PAIR"], "1")
            runs.append(len(marks))
            return ({"calls": 2}, b"r", raw, bytes(len(marks) * 2 * 640 * 448 * 4))

        # The same field of different poses must never be counted twice.
        requested = active([replace(self.bar, field=i) for i in range(1, 42)])
        with TemporaryDirectory() as work, patch("baked_projection.probe", simulation):
            res = paired([], {}, Path(work), (b"r", raw), {"calls": 2}, requested)
            self.assertEqual(res.keys(), requested.keys())
            self.assertEqual(runs, [40, 1])
            with self.assertRaises(ValueError):
                paired([], {}, Path(work), (b"r", raw), {"calls": 9}, active([self.bar]))
            with self.assertRaises(ValueError):
                paired([], {}, Path(work), (b"r", b""), {}, active([self.bar]))
