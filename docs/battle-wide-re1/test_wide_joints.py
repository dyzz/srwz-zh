"""Two unblended field grids. Test the GS edge rule without a disc."""
import ctypes as ct
from tempfile import TemporaryDirectory
import unittest

from check_wide_joints import paired, regressions
from wide_tracks import compiled


class Differential(unittest.TestCase):
    def test_more_edges_on_the_same_sample(self):
        # TWP 252, camera 3, clock 52. Reducing four overlapping
        # pairs to two removes a bright pinhole, despite the same peak.
        def row(first, value):
            return (2, 3, 52, 0, first, first+1, 227, 177, value, 0, 0, 0, value, 0, 0, 0)
        good = [row(54, 59), row(58, 119)]
        bad = [row(38, 119), row(39, 59), row(40, 59), row(41, 119)]
        self.assertEqual(list(regressions(good, bad, 24)), bad[2:])
        self.assertFalse(list(regressions(bad, good, 24)))
        self.assertFalse(list(regressions(good[::-1], good, 24)))
        self.assertEqual(list(regressions(good, bad, 100)), [bad[-1]])

    def test_renumbering_and_both_fields(self):
        def row(track=4, value=24, phase=1, opposite=False):
            return (7, 0, 11, 0, track, track+1, 599, 223, value,
                    0 if opposite else value, 0, 0, value if opposite else 0, 0, 0, phase)
        previous = [row(), row(value=8)]
        current = [row(8), row(value=16), row(9, phase=0), row(11, value=25), row(10, opposite=True)]
        self.assertEqual(list(regressions(previous, current, 24)), current[2:])
        self.assertEqual(list(regressions([], current, 25)), [row(11, value=25)])

    def test_repeated_clock_and_unaligned_timelines(self):
        poses = [((7, 0), 11, 'a'), ((7, 0), 11, 'b')]
        self.assertEqual([q[2:] for q in paired(poses, poses, 'cut-in')], [('a', 'a'), ('b', 'b')])
        for truncated in (poses[:-1], poses + poses, [((7, 1), 11, 'a')] + poses[1:]):
            with self.assertRaisesRegex(ValueError, "camera or clock mismatch"):
                list(paired(poses, truncated, "cut-in"))


class Edge(ct.Structure):
    _fields_ = [(name, ct.c_float) for name in "xyuv"] + [
        (name, ct.c_int) for name in ("vertical", "lower", "draw")
    ]


class JointPixels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as tmp:
            cls.code = compiled(tmp, "wide_joints")
        cls.code.joint_pixels.argtypes = [ct.POINTER(Edge), ct.POINTER(Edge), ct.c_void_p, ct.c_int]
        cls.code.joint_samples.argtypes = [*cls.code.joint_pixels.argtypes, ct.c_int]
        cls.code.joint_fixed.argtypes = [ct.c_float, ct.c_int]

    def pixels(self, a, b, vertical=False, cap=16):
        out = ((ct.c_int * 2) * 16)()
        n = self.code.joint_pixels(Edge(*a, vertical, 1, 0), Edge(*b, vertical, 0, 1), out, cap)
        return [tuple(p) for p in out[:n]] if n >= 0 else n

    def test_tci105_right_shoulder(self):
        # 16:9, clock 47. Different lengths along one nominal straight edge.
        a = (559.3595, 166.2617, 632.1796, 167.7590)
        b = (559.3595, 166.2617, 645.7276, 168.0376)
        self.assertEqual(self.pixels(a, b), [(596, 167)])
        def next_field(x, y, u, v):
            return (x, y - .5, u, v - .5)
        c, d = next_field(*a), next_field(*b)
        self.assertEqual(self.pixels(c, d), [(620, 167), (621, 167)])
        self.assertEqual(self.pixels(c, d, cap=1), -1)
        self.assertEqual(self.pixels(c, c), [])
        self.assertEqual(self.pixels(d, c), [])

    def test_clip_and_transpose(self):
        a = (565.3538, 180.3257, 642.2466, 181.0713)
        b = (565.3538, 180.3257, 656.5522, 181.2100)
        self.assertEqual(self.pixels(a, b), [(636, 181)])
        self.assertEqual(self.pixels(a, b, vertical=True), [])
        def translated(x, y, u, v):
            return (x - 500, y, u - 500, v)
        self.assertEqual(self.pixels(translated(*a), translated(*b), True), [(181, 136)])
        self.assertEqual(self.pixels(a, (565, 185, 641, 186)), [])

    def test_quantize_before_clipping(self):
        # x=y+0.04. At y=10 the two snapped lines straddle the
        # sample if their endpoints fall in different sixteenths.
        self.assertEqual(self.pixels((10.03, 10.07, 14, 14.04), (8, 8.04, 17, 17.04), True),
                         [(i, i) for i in range(10, 14)])
        self.assertEqual(self.pixels((5, 5.04, 10.03, 10.07), (8, 8.04, 17, 17.04), True), [(8, 8), (9, 9)])

    def test_hud_squeezes_fixed_x_only(self):
        # TCI 64, t=48. XY from the emitted draw packet, relative to
        # (1728, 1936). floor(projected_x * 16) would give 9740.
        fixed = self.code.joint_fixed
        self.assertEqual(fixed(608.8007, True), 9741)
        self.assertEqual(fixed(608.8007, False), 9740)
        for x in range(-36, 37):
            screen = 320 + (x + .25) * .75 / 16
            self.assertEqual(fixed(screen, True), 5120 + x + ((2 - x) >> 2))

    def test_roundoff_at_slanted_t_junctions(self):
        # TWP 659, camera 1, t=749. SW shows three bright samples
        # beyond the point where the nominal intersection changes sign.
        a = (118.482666, 640.4496, 186.47192, 615.0221)
        b = (116.63501, 641.140625, 189.70532, 613.81287)
        def near(u, v, cap=16):
            out = ((ct.c_int * 2) * 16)()
            n = self.code.joint_samples(Edge(*u, 1, 1, 0), Edge(*v, 1, 0, 1), out, cap, 1)
            return {tuple(p) for p in out[:n]} if n >= 0 else n
        hits = near(a, b)
        self.assertTrue({(629, 149), (626, 157), (623, 165)} <= hits)
        self.assertFalse(hits.intersection(self.pixels(a, b, True)))
        self.assertEqual(near(a, b, 2), -1)
        self.assertEqual(near(a, a), set())
        self.assertEqual(near((0, 45, 18, 45), (0, 45, 21, 45)), set())
        # Camera 2, t=56. Phase 1 samples half a line below row zero.
        c = (-31.88086, 59.52542, 28.769531, 30.012207)
        d = (-33.49829, 60.31241, 29.693726, 29.562408)
        self.assertIn((44, 0), near(d, c))


if __name__ == "__main__":
    unittest.main()
