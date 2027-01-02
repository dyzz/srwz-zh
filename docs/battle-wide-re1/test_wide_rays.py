"""Subpixel joins must still tile the original drawing exactly before GS rounding."""
import unittest
from types import SimpleNamespace

import numpy as np

from bake_wide_pieces import Picture
from wide_rays import Fit, joins_for, numbers, place, table, validate
from wide_tracks import SPRITE


class RayJoins(unittest.TestCase):
    def test_mainline_track_numbers_only_shift_in_camera_zero(self):
        sp = joins_for(("TWP", 659), 659)
        main = joins_for(("TWP", 659), 645)
        self.assertEqual(len(main), len(sp))
        self.assertIn(123, main[2, 0, 17])
        self.assertIs(main[2, 0, 17], sp[2, 0, 18])
        for camera in (1, 2, 3):
            self.assertIs(main[2, camera, 17], sp[2, camera, 17])
        self.assertIs(sp, table()["TWP", 659])

    def test_all_reviewed_joins_keep_endpoints_and_texture(self):
        cases = table()
        self.assertIn(("TCI", 65), cases)
        self.assertIn(("TWP", 659), cases)
        for fit in {fit for group in cases.values() for track in group.values() for fit in track.values()}:
            axis, end = divmod(fit.side, 2)
            field, length = "xy"[axis], "uv"[axis]
            extent = fit.width
            for i, (u, v) in enumerate(zip(fit.shifts, fit.shifts[1:])):
                q = np.zeros(1, SPRITE)[0]
                q["b"], q["sx"], q["sy"] = 0x100, 4096, 4096
                q["m"][5 + 2 * axis] = q[length] = extent
                q["vu"[axis]], q["cy" if not axis else "cx"] = 56, -28
                q["c" + field], q[field] = 296, i * extent
                before = q.copy()
                place(q, i, fit)
                if not end:
                    u, v = -v, -u
                for point, displacement in ((0, u), (extent, v)):
                    actual = int(q[field]) * 4096 + (int(q["c" + field]) + point) * int(q["s" + field])
                    self.assertEqual(actual, (296 + i * extent + point) * 4096 + extent * displacement)
                for k in ("u", "v", "du", "dv", "m", "b", "color", "rot"):
                    np.testing.assert_array_equal(q[k], before[k])

    def test_reject_inexact_or_unbounded_offsets(self):
        for offsets in ((0, 11, 4, 0), (1, 0), (0, -1), (0, 274, 0), (0, 1, 1, 0)):
            with self.assertRaises(ValueError):
                validate(Fit(1, 6, False, offsets))
        self.assertEqual(list(numbers("2-4 8")), [2, 3, 4, 8])
        for item in ("7-", "3-1", "", "-4", "7-65537"):
            with self.assertRaises(ValueError):
                list(numbers(item))

    def test_first_strip_follows_parent(self):
        q = np.zeros(1, SPRITE)[0]
        q["sx"], q["sy"], q["u"] = 4096, 4156, 6
        q["b"], q["m"][5] = 0x100, 6
        place(q, 0, Fit(1, 6, True, (0, 0, 0)))
        self.assertEqual(q["sy"], 4096)
        q["b"] = 0
        with self.assertRaisesRegex(ValueError, "unexpected clamped strip"):
            place(q, 1, Fit(1, 6, False, (0, 0, 0)))

    def test_perpendicular_span_is_bounded(self):
        q = np.zeros(1, SPRITE)[0]
        q["sx"], q["sy"], q["u"], q["v"], q["cy"] = 4096, 4156, 6, 56, -28
        q["b"], q["m"][5] = 0x100, 6
        fit = Fit(1, 6, False, (0, 0, 0), ((1, -7),))
        validate(fit)
        place(q, 1, fit)
        self.assertEqual((q["sx"], q["sy"]), (4096, 4149))
        for span in (((2, 4),), ((0, 7), (0, -1)), ((1, 0),)):
            with self.assertRaises(ValueError):
                validate(fit._replace(span=span))
        with self.assertRaisesRegex(ValueError, "quarter texel"):
            place(q, 1, fit._replace(span=((1, -37),)))

    def test_span_follows_alignment_on_the_first_strip(self):
        # TWP 659, camera 1, clock 60. The endpoints on the opposite
        # side of this strip would otherwise double a sample on field 1.
        q = np.zeros(1, SPRITE)[0]
        q["sx"], q["sy"], q["u"], q["v"], q["cy"] = 4096, 4255, 20, 88, -32
        q["b"], q["m"][5] = 0x100, 20
        fit = Fit(1, 20, True, (0, -60, 0), ((0, 3),))
        validate(fit)
        place(q, 0, fit)
        self.assertEqual((q["sx"], q["sy"]), (4036, 4099))
        self.assertEqual((q["v"], q["cy"]), (88, -32))

    def test_columns_keep_same_horizontal_cut(self):
        # The second column is absent at clock 0. The demand at that
        # clock still determines where both columns divide at clock 1.
        p = SimpleNamespace(n=3, none=np.array([True, False, False]), shared_none=None)
        ask = np.zeros((3, 6))
        ask[:, 0] = [0.15, 0.14, 0.14]
        size = np.full(3, 96.)
        short = Picture.steady(p, ask, size)
        p.shared_none = np.zeros(3, bool)
        full = Picture.steady(p, ask, size)
        self.assertEqual(short[1, 0], 0.14)
        self.assertEqual(full[1, 0], 0.15)
        self.assertTrue(p.none[0])


if __name__ == "__main__":
    unittest.main()
