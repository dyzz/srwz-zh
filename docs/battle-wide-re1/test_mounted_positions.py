import unittest

import numpy as np

from wide_mounted_positions import interpolate, mounted_xy
from wide_tracks import SPRITE


class MountedPositions(unittest.TestCase):
    def test_ee_rounding(self):
        # TWP 39 (also 42), camera 11 and TWP 296 cameras 4 and 11.
        for a, b, t, duration, value in ((138, 264, 5, 6, 242),
                                         (117, 357, 7, 10, 284),
                                         (117, 357, 9, 10, 332)):
            for sign in (-1, 1):
                self.assertEqual(interpolate(a * sign, b * sign, t, duration), value * sign)
        self.assertEqual(interpolate(120, -120, 3, 4), -60)
        self.assertEqual(interpolate(-17, 17, 1, 2), 0)

    def test_selected_insertions_and_original_keys(self):
        s = np.zeros(18, SPRITE)
        s["b"][1] = 4
        s["cx"] = 8
        s["x"][[1, 6, 7, 13]] = [138, 243, 264, 96]
        s["y"] = -s["x"]
        expected = s.copy()
        expected["x"][6], expected["y"][6] = 242, -242
        mounted_xy(s, [1, 7, 13], {1, 6, 7, 8, 13, 14})
        self.assertEqual(s.tobytes(), expected.tobytes())

    def test_all_intervals_use_their_original_anchor(self):
        s = np.zeros(21, SPRITE)
        s["b"][[0, 10]] = 4
        s["x"][[0, 10, 20]] = [117, 357, 117]
        s["y"][[0, 10, 20]] = [-117, -357, -117]
        mounted_xy(s, [0, 10, 20])
        self.assertEqual(int(s["x"][7]), 284)
        self.assertEqual(int(s["x"][9]), 332)
        self.assertEqual(int(s["x"][15]), 237)
        self.assertEqual(s["x"].tolist(), (-s["y"]).tolist())

