"""Every drawing listed in wide-strips.csv fits its picture, and packing keeps
clear of what is in use."""
import unittest

import numpy as np

import check_wide_strips
import wide_strips
from wide_tracks import ALONGX, FLIP, KEYS, REVERSE, SKIP_TEX2, SOLID, SPRITE, TINT


@unittest.skipUnless(wide_strips.ART.is_dir(), "the drawings stay out of the repository")
class Strips(unittest.TestCase):
    def test_drawings_fit(self):
        for rows in wide_strips.listed().values():
            for row in rows:
                index, colours, clear = wide_strips.drawing(row)
                ox, oy = row["origin"]
                _, _, w, h = row["rect"]
                self.assertEqual(index.shape, clear.shape)
                self.assertGreaterEqual(index.shape[0], oy + h, row["name"])
                self.assertGreaterEqual(index.shape[1], ox + w, row["name"])
                for side in wide_strips.SIDES:
                    if row[side]:
                        x, y, a, b = wide_strips.box(row, side)
                        self.assertGreaterEqual(min(ox + x, oy + y), 0, row["name"])
                        self.assertLessEqual(ox + x + a, index.shape[1], row["name"])
                        self.assertLessEqual(oy + y + b, index.shape[0], row["name"])
                        self.assertTrue((~clear[oy + y:oy + y + b, ox + x:ox + x + a]).any(), row["name"])
                self.assertLess(index.max(), len(colours))


class Reach(unittest.TestCase):
    def test_up_and_down(self):
        """A side may reach above and below its picture."""
        row = {"rect": (0, 0, 64, 50), "left": 8, "right": 9, "top": 0, "bottom": 0, "up": 5, "down": 7}
        self.assertEqual(wide_strips.box(row, "left"), (-8, -5, 8, 62))
        self.assertEqual(wide_strips.box(row, "right"), (64, -5, 9, 62))


class FourBits(unittest.TestCase):
    def test_tex2(self):
        """emit_sprite takes every picture for 8-bit until TEX2 says otherwise."""
        s = np.zeros(1, KEYS)["s"][0]
        s["b"], s["u"], s["v"] = 0x13080, 64, 64
        s["m"][0], s["color"][3] = wide_strips.PLAIN, 128
        row = {"rect": (0, 0, 64, 64), "pads": {}, "right": 8, "up": 0, "down": 0}
        for m2, m3, skips in ((None, 0, True), (16, 1, False)):
            part = wide_strips.Part(64, 0, 8, 8, m2, m3, 0, 0, 1)
            q = wide_strips.sprite(row, s, part, lambda _: True, "right")
            self.assertEqual(bool(int(q["b"]) & SKIP_TEX2), skips)


class Beside(unittest.TestCase):
    def setUp(self):
        self.s = np.zeros(1, KEYS)["s"][0]
        self.s["u"], self.s["v"], self.s["m"][0], self.s["color"][3] = 64, 64, wide_strips.PLAIN, 128
        self.row = {"rect": (0, 0, 64, 64), "pads": {}, "left": 8, "right": 8, "up": 0, "down": 0}

    def test_trim(self):
        """Half clear, a part must not lie on the picture's last line too."""
        for side, x, want in (("right", 63, (64, 8, 1)), ("left", -8, (-8, 8, 0))):
            part = wide_strips.Part(x, 0, 9, 64, None, 0, 0, 0, 1)
            for alpha, (at, w, u) in ((128, (x, 9, 0)), (64, want)):
                self.s["color"][3] = alpha
                q = wide_strips.sprite(self.row, self.s, part, lambda _: True, side)
                self.assertEqual((int(q["cx"]), int(q["u"]), int(q["du"])), (at, w, u), side)

    def test_faint(self):
        """Nor where only a parent makes the picture half clear."""
        part = wide_strips.Part(63, 0, 9, 64, None, 0, 0, 0, 1)
        for faint, at in ((False, 63), (True, 64)):
            q = wide_strips.sprite(self.row, self.s, part, lambda _: True, "right", faint)
            self.assertEqual(int(q["cx"]), at)

    def test_joint(self):
        """Without the lines both have, the picture ends where its part begins."""
        row = dict(self.row, pads={"right": 2})
        self.assertEqual([wide_strips.joint(row, self.s, k) for k in ("left", "right", "top")], [1, 3, 0])
        part = wide_strips.Part(61, 0, 11, 64, None, 0, 0, 0, 1)
        q = wide_strips.sprite(row, self.s, part, lambda _: True, "right", True, True)
        self.assertEqual(int(q["cx"]), 64 - 3)
        self.s["u"] = 50  # the key leaves out the picture's right
        self.assertEqual([wide_strips.joint(row, self.s, k) for k in ("left", "right")], [1, 0])

    def test_beside(self):
        """A flat layer goes on at the side asked for; one shaded across cannot."""
        self.s["b"] = SOLID | 0x200
        for side, flip, at in (("left", 0, -20), ("right", 0, 64), ("left", 1, 64), ("right", 1, -20)):
            s = self.s.copy()
            s["b"] |= np.uint32(flip * FLIP[0])
            q = wide_strips.beside(s, side, 20, lambda _: True)
            self.assertEqual((int(q["cx"]), int(q["u"]), int(q["v"])), (at, 20, 64), side)
        self.s["b"] |= np.uint32(ALONGX)
        with self.assertRaises(Exception):
            wide_strips.beside(self.s, "left", 20, lambda _: True)

    def test_held(self):
        """Beside a picture shaded from end to end its drawing has the end's colour."""
        self.s["b"], self.s["color"], self.s["m"][4:8] = 0x200 | ALONGX | TINT, 100, 50
        for side, flags, colour in (("right", 0, 100), ("left", 0, 50), ("left", REVERSE, 100),
                                    ("right", FLIP[0], 50)):
            s = self.s.copy()
            s["b"] |= np.uint32(flags)
            q = wide_strips.held(s, side)
            self.assertEqual((int(q["color"][0]), int(q["b"]) & 0x300), (colour, 0), side)
        self.assertEqual(int(wide_strips.held(self.s, "top")["b"]), int(self.s["b"]))

    def test_rest(self):
        """A key that zooms in on the picture goes on with the rest of it first."""
        self.s["du"], self.s["u"] = 6, 50
        row = dict(self.row, texture="0000", top=0, bottom=0)
        for m, want in (((14, 0, 0, 1, -350, 0), ("left", "right")), ((1, 0, 0, 1, 0, 0), ()), (None, ())):
            self.assertEqual(wide_strips.shows(row, self.s, m), want)
        self.assertEqual([(k, q.x, q.w, q.u) for k, q in wide_strips.rest(self.row, self.s)],
                         [("left", 0, 6, 0), ("right", 56, 8, 56)])


class Seam(unittest.TestCase):
    def test_even(self):
        """A dark line down the seam goes; an outline that crosses it stays."""
        colours = np.array([[100, 100, 100, 255], [90, 90, 90, 255], [0, 0, 0, 255]])
        index = np.zeros((20, 12), int)
        index[2:12, 5] = 1
        index[16, :] = 2
        index[15:18, 5] = 2
        want = index.copy()
        want[2:12, 5] = 0
        for side, at in (("left", 5), ("right", 5), ("left", 6), ("right", 4)):
            got = index.copy()
            wide_strips.even(got, colours, side, at, slice(0, 20))
            np.testing.assert_array_equal(got, want, f"{side} {at}")
        got = index.T.copy()
        wide_strips.even(got, colours, "top", 5, slice(0, 20))
        np.testing.assert_array_equal(got, want.T)


class Packing(unittest.TestCase):
    def test_slit(self):
        part = wide_strips.Part(x=-58, y=40, w=58, h=100, m2=0, m3=0, u=8, v=16, size=1)
        whole = wide_strips.between(part, 0, 256)
        self.assertEqual(whole, part)
        some = wide_strips.between(part, 60, 30)
        self.assertEqual((some.y, some.v, some.h), (60, 36, 30))
        self.assertEqual((some.x, some.u, some.w), (part.x, part.u, part.w))
        self.assertEqual(wide_strips.between(part, 130, 90).h, 10)
        self.assertIsNone(wide_strips.between(part, 0, 40))
        self.assertIsNone(wide_strips.between(part, 140, 20))

    def test_lacks(self):
        row = {"rect": (0, 0, 64, 64), "left": 0, "right": 10, "up": 0, "down": 0, "slit": False}
        s = np.zeros((), SPRITE)
        s["m"][0], s["color"][3], s["v"] = wide_strips.PLAIN, 128, 64
        m, solid = np.array([1, 0, 0, 1, 0, 0], float), np.full((64, 4), 255)
        until = lambda x: [(0, 0), (x, 0), (x, 64), (0, 64)]  # what 16:9 shows of the picture
        lacks = lambda x, line, s=s: check_wide_strips.lacks(row, s, m, "right", until(x), line)
        self.assertEqual(lacks(70, solid), 0)  # does not reach the end
        self.assertIn(lacks(94, solid), (20, 21))
        self.assertEqual(lacks(94, solid * [1, 1, 1, 0]), 0)  # the outline has closed
        few = solid.copy()
        few[4:, 3] = 0
        self.assertEqual(lacks(94, few), 0)  # too short an end to see
        dark = solid * [0, 0, 0, 1]
        self.assertGreater(lacks(94, dark), 0)
        s["m"][0] = 0x48
        self.assertEqual(lacks(94, dark), 0)  # light that has faded out

    def test_differs(self):
        a = np.zeros((224, 640, 3), np.uint8)
        b = a.copy()
        b[100:104, 600:603] = 200
        self.assertFalse(check_wide_strips.differs(a, b, "right", False))
        b[100:110, 600:603] = 200
        self.assertTrue(check_wide_strips.differs(a, b, "right", False))
        c = a.copy()
        c[200:220, 600:603] = 200  # behind the message window
        self.assertFalse(check_wide_strips.differs(a, c, "right", False))
        self.assertTrue(check_wide_strips.differs(a, c, "right", True))

    def test_no_overlap(self):
        used = np.zeros((256, 256), bool)
        used[:, :100] = True
        used[60:90] = True
        shelf = wide_strips.Shelf({(5, 0): used, (4, 0): np.ones((8, 8), bool)}, 5)
        taken = used.copy()
        for size in ((40, 30), (20, 80), (100, 50)):
            need = np.ones(size, bool)
            got = np.zeros(size, bool)
            for a, b, w, h, k, u, v in shelf.lay(need):
                self.assertEqual(k, 0)
                self.assertFalse(taken[v:v + h, u:u + w].any())
                taken[v:v + h, u:u + w] = True
                got[b:b + h, a:a + w] = True
            self.assertTrue(got.all())


if __name__ == "__main__":
    unittest.main()
