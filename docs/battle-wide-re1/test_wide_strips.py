"""Every drawing listed in wide-strips.csv fits its picture, and packing keeps
clear of what is in use."""
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import numpy as np

import check_wide_art
import check_wide_strips
import wide_strips
from script_assets import DISC
from wide_textures import Textures
from wide_tracks import ALONGX, FLIP, KEYS, REVERSE, SKIP_TEX2, SOLID, SPRITE, TINT


@unittest.skipUnless(wide_strips.ART.is_dir(), "the drawings stay out of the repository")
class Strips(unittest.TestCase):
    def test_katz_glove_and_cuff(self):
        row, = wide_strips.listed()["TCI", 162]
        index, colours, clear = wide_strips.drawing(row)
        # The green glove continues at full width up to the raised navy cuff.
        ox, _ = row["origin"]
        glove = ~clear[:, :ox - 21]
        widths = glove.sum(axis=0)
        self.assertGreaterEqual(widths.min(), 94)
        self.assertLessEqual(np.ptp(widths), 4)
        top = (~clear[:, :ox]).argmax(axis=0)
        self.assertGreater(top[0], top[ox - 22])
        self.assertGreater(top[ox - 22], top[ox - 21])
        rgb = colours[index[top + 5, np.arange(ox)]]
        self.assertTrue((rgb[:ox - 21, 1] > rgb[:ox - 21, 2]).all())
        self.assertTrue((rgb[-16:, 2] > rgb[-16:, 1]).all())

    @unittest.skipUnless(DISC.is_file(), "needs the cut-in archive")
    def test_cutin_edges_without_allowances(self):
        for n, sides in ((39, ("right", "bottom")), (44, ("right", "left")), (46, ("right", "left")),
                         (65, ("left",)), (83, ("left", "right")), (104, ("right", "right")),
                         (105, ("right", "right")), (122, ("right",)), (162, ("left",))):
            with self.subTest(member=n):
                edges = check_wide_strips.one(("TCI", n))
                self.assertCountEqual([s for _, s, _, _ in edges], sides)
                for row, s, _, bad in edges:
                    self.assertNotIn(s, row["short"])
                    self.assertFalse(bad, row["name"])

    @unittest.skipUnless(DISC.is_file(), "needs the cut-in archive")
    def test_both_sides_retain_their_colours_in_a_shared_clut(self):
        from bake_wide_pieces import Baker
        row, = wide_strips.listed()["TCI", 39]
        index, colours, _ = wide_strips.drawing(row)
        ox, oy = row["origin"]
        with TemporaryDirectory() as folder:
            baker = Baker(folder)
            data, _ = baker.bake("TCI", 39)
            texture = Textures(data)
            palette = texture.colours(4, 8)
            for side in ("right", "bottom"):
                observed = set()
                for p in baker.parts[row["name"], side]:
                    self.assertEqual((p.m2, p.m3 & 3, p.size), (8, 1, 1))
                    for j in range(p.h):
                        for i in range(p.w):
                            c = palette[texture.index(4, p.m3 >> 2, p.u + i, p.v + j)]
                            if c[3]:
                                expected = colours[index[oy + p.y + j, ox + p.x + i]]
                                self.assertEqual(c[:3], tuple(expected[:3]))
                                observed.add(c)
                self.assertGreater(len(observed), 1)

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
    def test_short_side_review_is_local_to_a_pose(self):
        def seen(sp=919, clock=89, parent=134, camera=0, visit=0, more=6, limit=6):
            return check_wide_strips.accepted("TWP", sp, "twp0919-73fb737d", "right",
                                             (3, 6, clock), ((2, camera), parent, visit), more, limit)
        self.assertTrue(seen())
        self.assertTrue(seen(clock=120, parent=165))
        self.assertTrue(seen(clock=121, parent=166, more=4))
        self.assertFalse(seen(clock=121, parent=166))
        self.assertFalse(seen(clock=90))
        self.assertFalse(seen(parent=135))
        self.assertFalse(seen(camera=1))
        self.assertFalse(seen(visit=1))
        self.assertFalse(seen(sp=925))
        self.assertFalse(seen(limit=5))

    def test_extension_colours_and_original_are_independent(self):
        row = dict(origin=(1, 0), rect=(0, 0, 3, 1), left=1, right=0, top=0, bottom=0,
                   up=0, down=0, free=None, pads={})
        pal = [(0, 0, 0, 0), (40, 70, 80, 128), (200, 30, 10, 128), (40, 70, 80, 128)]
        original = np.array([[1, 1, 1]])
        idx = np.array([[3, 2, 1, 1]])  # alias of colour 1 and a painted join
        def check(packed=original, colours=pal):
            drawing = idx, np.array(pal), np.zeros_like(idx, bool)
            return check_wide_art.compare(row, drawing, original, packed, pal, colours)
        self.assertEqual(check(), (1, 0, 0, 0, 0))
        self.assertEqual(check(colours=pal[:3] + [pal[2]]), (1, 0, 1, 0, 0))
        idx[0, 0] = 2
        self.assertEqual(check(), (1, 1, 0, 0, 0))
        idx[0, 2] = 2
        self.assertEqual(check(), (1, 1, 0, 1, 0))
        self.assertEqual(check(packed=np.array([[1, 2, 1]])), (1, 1, 0, 1, 1))

    def test_child_progress_while_parent_clock_holds(self):
        play = [(5, "before", None), (6, "tip", None), (6, "hidden", None), (7, "after", None)]
        self.assertEqual(list(check_wide_strips.visits(play)),
                         [(5, 0, "before"), (6, 0, "tip"), (6, 1, "hidden"), (7, 0, "after")])

    def test_up_and_down(self):
        """A side may reach above and below its picture."""
        row = {"rect": (0, 0, 64, 50), "left": 8, "right": 9, "top": 0, "bottom": 0, "up": 5, "down": 7}
        self.assertEqual(wide_strips.box(row, "left"), (-8, -5, 8, 62))
        self.assertEqual(wide_strips.box(row, "right"), (64, -5, 9, 62))


class FourBits(unittest.TestCase):
    def test_palette_bounds_include_swizzling(self):
        p = SimpleNamespace(offset=0, header_size=0, image_size=0, clut_size=128)
        t = SimpleNamespace(packs={4: (None, [p])})
        out = bytearray(256)
        colours = np.array([[0, 0, 0, 0], [44, 55, 66, 255]])
        indices = np.array([0, 1])
        for row in (0, 1):
            got = wide_strips.sixteen(t, out, row, indices >= 0, indices, colours)
            np.testing.assert_array_equal(got, indices)
        for row in (-1, 2):
            with self.assertRaisesRegex(ValueError, "outside CLUT"):
                wide_strips.sixteen(t, out, row, indices >= 0, indices, colours)
        self.assertFalse(any(out[p.clut_size:]))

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

    def test_turned_column_keeps_corners_and_texel_interval(self):
        part = wide_strips.Turned(63, 4, 9, 52, None, 0, 48, 19, 1)
        ordinary = wide_strips.Part(*part)
        for flip in (0, FLIP[0] | FLIP[1]):
            self.s["b"] = flip
            for faint in (False, True):
                p, q = [wide_strips.sprite(self.row, self.s, piece, lambda _: True, "right", faint)
                        for piece in (ordinary, part)]
                self.assertEqual(int(q["rot"]), 90 * 4096)
                self.assertEqual((q["u"], q["v"]), (p["v"], p["u"]))
                self.assertEqual((q["cy"] + q["v"], q["cx"]), (-p["cx"], p["cy"]))
                self.assertEqual(q["b"], p["b"])
        # Removing texels from the drawing's right moves the start V of
        # the stored column. Removing them from the left keeps that start.
        p = wide_strips.Turned(-8, 0, 9, 64, None, 0, 48, 19, 1)
        left = wide_strips.trim(self.row, "left", p)
        self.assertEqual((left.x, left.w, left.v), (-8, 8, 20))
        right = wide_strips.trim(self.row, "right", part)
        self.assertEqual((right.x, right.w, right.v), (64, 8, 19))
        self.s["b"] = FLIP[0]
        with self.assertRaisesRegex(ValueError, "orientation"):
            wide_strips.sprite(self.row, self.s, part, lambda _: True, "right")

    def test_guard_only_moves_the_requested_end(self):
        for side in wide_strips.SIDES:
            axis, end = divmod(wide_strips.SIDES.index(side), 2)
            q = self.s.copy()
            q["sx"] = q["sy"] = 4096
            q["cx"], q["cy"] = 280, -67
            q["x"], q["y"] = 2, -13
            q["u"], q["v"] = 13, 20
            def ends(a):
                k = "xy"[a]
                return q[k] + q["s" + k] / 4096 * (int(q["c" + k]) + np.array([0, q["uv"[a]]]))
            before, across = ends(axis), ends(1-axis)
            units = 16 if axis else 12
            wide_strips.cover(q, (side,), units=units)
            self.assertEqual(ends(axis)[1-end], before[1-end])
            np.testing.assert_array_equal(across, ends(1-axis))
            distance = (ends(axis)[end] - before[end]) * (2 * end - 1)
            self.assertGreaterEqual(distance, 1 / units)
            self.assertLess(distance, 1 / units + 20 / 4096)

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


class Cover(unittest.TestCase):
    def test_thin(self):
        """A side in nearly solid colours is told, an outline across the seam and light are not."""
        row = {"rect": (0, 0, 20, 40), "origin": (0, 0), "pads": {}, "up": 0, "down": 0} | dict.fromkeys(wide_strips.SIDES, 0) | {"right": 10}
        colours = np.array([[200, 200, 200, 255], [190, 190, 190, 236], [0, 0, 0, 0], [200, 200, 200, 120]])
        index = np.zeros((40, 30), int)
        told = lambda q: check_wide_art.thin(row, q, colours)
        self.assertEqual(told(index), 0)
        faint = index.copy()
        faint[:, 20:] = 1
        self.assertEqual(told(faint), 40)
        line = index.copy()
        line[10:14, 20:] = 1
        self.assertEqual(told(line), 0)
        self.assertEqual(told(np.full_like(index, 3)), 0)
        faint[:, 20:] = 2
        self.assertEqual(told(faint), 0)
        left = np.zeros((40, 30), int)
        left[:, :10] = 1
        row.update(origin=(10, 0), left=10, right=0)
        self.assertEqual(told(left), 40)

    def test_seams(self):
        """A shade off and a slit are told; a slanted outline, a gradient and a line are not."""
        row = {"name": "x", "rect": (0, 0, 20, 40), "origin": (0, 0), "pads": {}, "up": 0, "down": 0} | dict.fromkeys(wide_strips.SIDES, 0) | {"right": 10}
        colours = np.array([[200, 200, 200, 255], [182, 180, 187, 255], [0, 0, 0, 0], [20, 20, 20, 255]] + [[k * 6, 0, 0, 255] for k in range(30)])
        found = lambda q: check_wide_art.seams(row, q, colours)["right"]
        index = np.zeros((40, 30), int)
        self.assertEqual(found(index), (0, 0))
        off = index.copy()
        off[:, 20:] = 1
        self.assertEqual(found(off), (40, 0))
        self.assertEqual(check_wide_art.told(row, {"right": found(off)}), ["right"])
        slit = index.copy()
        slit[5:25, 20] = -1
        self.assertEqual(found(slit), (0, 20))
        soft = index.copy()
        soft[5:8, 20] = soft[20:23, 20] = soft[30:33, 20] = -1
        self.assertEqual(found(soft), (0, 0))
        row["pads"] = {"right": 8}  # drawn from column 12 on
        self.assertEqual(found(off), (0, 0))
        off[:, 12:] = 1
        self.assertEqual(found(off), (40, 0))
        off[:, :] = index
        off[:, 20:] = 1
        row["pads"] = {}
        slant = index.copy()
        for y in range(40):
            slant[y, max(0, 30 - y):] = 1
        self.assertEqual(found(slant)[0], 0)
        line = index.copy()
        line[10:13] = 3
        self.assertEqual(found(line), (0, 0))
        self.assertEqual(found(np.tile(np.arange(4, 34), (40, 1)))[0], 0)
        row.update(origin=(10, 0), left=10, right=0)
        self.assertEqual(check_wide_art.seams(row, off[:, ::-1], colours)["left"], (40, 0))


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

    def test_parallel_cuts_keep_common_edge(self):
        # With only the area score the second piece turns a corner. The
        # last row has clear texels, but must keep the full first width.
        need = np.ones((30, 24), bool)
        need[24:, 16:] = False
        need = np.pad(need, ((1, 0), (2, 1)))
        for cuts in ("rows", "columns"):
            flip = cuts == "columns"
            mask = need.T if flip else need
            free = [(12, 24), (18, 16), (10, 24), (8, 24)]
            rooms = {(5, k): np.zeros(hw[::-1] if flip else hw, bool) for k, hw in enumerate(free)}
            pieces = wide_strips.Shelf(rooms, 5).lay(mask, cuts=cuts)
            self.assertEqual([p[4] for p in pieces], [0, 2, 3])
            for a, b, w, h, *_ in pieces:
                self.assertEqual((b, h) if flip else (a, w), (2, 24))
            with self.assertRaises(ValueError):
                wide_strips.Shelf({(5, 1): rooms[5, 1]}, 5).lay(mask, cuts=cuts)

    def test_keep_outer_clear_lines_in_full_height_and_width(self):
        mask = np.zeros((12, 18), bool)
        mask[3:10, 1:17] = True
        for axis, cuts in enumerate(("height", "width")):
            need = mask.T if axis else mask
            size = (8, 12) if axis else (12, 8)
            rooms = {(5, i): np.zeros(size, bool) for i in range(2)}
            parts = wide_strips.Shelf(rooms, 5).lay(need, cuts=cuts)
            self.assertEqual(len(parts), 2)
            for a, b, w, h, *_ in parts:
                self.assertEqual((a, w) if axis else (b, h), (0, 12))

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
