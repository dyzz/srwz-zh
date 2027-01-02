"""Host checks of emit_mesh_wide (decomp/sp/wide) against the matched
emit_mesh, on synthetic background layers. No ROM is needed."""

import ctypes as ct
import random
import shutil
import tempfile
import unittest
from collections import defaultdict

from test_bindings import native_adapter

HALF169 = 640 / 3


class Sprite(ct.Structure):
    _fields_ = [
        ("x", ct.c_short), ("y", ct.c_short), ("z", ct.c_short), ("w", ct.c_short),
        ("sx", ct.c_float), ("sy", ct.c_float), ("rot", ct.c_float),
        ("color", ct.c_ubyte * 4), ("a", ct.c_uint), ("b", ct.c_uint),
        ("u", ct.c_short), ("v", ct.c_short), ("du", ct.c_short), ("dv", ct.c_short),
        ("cx", ct.c_short), ("cy", ct.c_short), ("m", ct.c_ubyte * 8),
    ]


class Mesh:
    def __init__(self, folder):
        self.lib = native_adapter(folder, "-O2", "mesh_wide")
        f = ct.c_float
        self.lib.mesh_blend.argtypes = self.lib.mesh_setup.argtypes = [ct.c_int]
        self.lib.mesh_band.argtypes = [ct.c_int] * 2
        self.lib.mesh_kept.argtypes = [ct.c_int] * 3
        self.lib.mesh_hold.argtypes = [ct.POINTER(Sprite), ct.c_int, f, ct.POINTER(ct.c_short)]
        self.lib.mesh_probe.argtypes = [ct.POINTER(Sprite), f] + [ct.c_int] * 6 + [
            f, f, f, ct.POINTER(f), ct.c_int, ct.POINTER(ct.c_short)]
        self.lib.mesh_bounds.argtypes = [ct.POINTER(Sprite), f, ct.c_int, f] + [ct.POINTER(ct.c_short)] * 2
        self.lib.unit_place.argtypes, self.lib.unit_place.restype = [ct.c_int, f, f], f

    def hold(self, cameras, face=1.0):
        """[(top, bottom, whether it is a cut)] that the caps go by at each clock of a shot."""
        out = (ct.c_short * (3 * len(cameras)))()
        self.lib.mesh_hold((Sprite * len(cameras))(*cameras), len(cameras), face, out)
        return list(zip(out[::3], out[1::3], out[2::3]))

    def run(self, camera, face, layer, shift, half):
        """Tiles and bounds."""
        out = (ct.c_float * (8 * 4096))()
        bounds = (ct.c_short * 5)()
        n = self.lib.mesh_probe(ct.byref(camera), face, *layer, *shift, half, out, 4096, bounds)
        assert n >= 0, n
        return [tuple(out[8 * i : 8 * i + 8]) for i in range(n)], tuple(bounds)


def camera(rot=0.0, x=0, y=0, scale=1.0):
    """facing_transform units: scale 4096 = 1, rotation 1474560 = one turn."""
    s = Sprite()
    s.x, s.y, s.sx, s.sy = x, y, 4096 * scale, 4096 * scale
    s.rot = rot * 1474560 / 6.283185307
    s.color[:] = (128, 128, 128, 128)
    return s


@unittest.skipUnless(shutil.which("clang"), "Clang required")
class MeshWideTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.mesh = Mesh(cls.tmp.name)

    def check(self, cam, face, layer, shift, opaque=True, band=None):
        """One layer; opaque makes it the whole backdrop, so it gets caps.
        band is what the data gives (top, bottom), 0 the whole depth."""
        x, y, width, height, w, h = layer
        period, depth = width * w, height * h
        self.mesh.lib.mesh_blend(0x44 if opaque else 0x48)
        self.mesh.lib.mesh_band(*(band or (0, 0)))
        native, nb = self.mesh.run(cam, face, layer, shift, 0)
        drawn, wb = self.mesh.run(cam, face, layer, shift, HALF169)
        # The wider window contains the 4:3 one.
        self.assertLessEqual(wb[0], nb[0])
        self.assertGreaterEqual(wb[1], nb[1])
        # Every tile the 4:3 path draws is drawn identically.
        self.assertLessEqual(set(native), set(drawn))
        # A cap on a side whenever 16:9 looks past that edge above the text
        # box, by no more than it looks past it (and 1: bounds are cut), drawn once
        # across the whole output, into the 4:3 window too where 4:3 itself
        # sees past the edge ("inside": cap tiles within the 4:3 bounds).
        cap_top, cap_bottom = opaque and wb[2] <= y, opaque and wb[4] >= y + depth
        self.assertEqual(len(set(drawn)), len(drawn))
        wide, caps = [], []
        for t in drawn:
            (wide if t[1] >= y - 1e-3 and t[3] <= y + depth + 1e-3 and abs(t[3] - t[1] - (t[7] - t[5])) < 1e-3
             else caps).append(t)
        self.assertEqual(bool(caps), cap_top or cap_bottom)
        caps_left = len(caps)
        for top, on in ((1, cap_top), (0, cap_bottom)):
            if on:
                size = (band or (0, 0))[0 if top else 1] or depth
                past = 1 + (y - wb[2] if top else wb[4] - y - depth)
                mine = [t for t in caps if abs((t[3] - t[1]) / (t[7] - t[5]) - 1 - past / size) < 1e-3]
                caps_left -= len(mine)
                self.check_cap(mine, top, layer, shift, size, past, wb)
        self.assertEqual(caps_left, 0)
        inside = [t for t in caps if (t[1] < y or t[3] > y + depth)
                  and min(t[3], nb[3]) > (nb[2] if t[1] < y else max(nb[2], y + depth))
                  and max(t[1], nb[2]) < (nb[3] if t[3] > y + depth else min(nb[3], y))
                  and t[0] < nb[1] and t[2] > nb[0]]
        rows = defaultdict(list)
        for x0, y0, x1, y1, u0, v0, u1, v1 in wide:
            # Identity pose: one source texel per unit, and the UV phase
            # follows the scroll on both sides of the footprint.
            self.assertEqual(x1 - x0, u1 - u0)
            s = (int(round(x0)) - x + int(shift[0])) % period
            self.assertEqual(u0, 64 * (s // width) + s % width, (x0, u0, shift))
            self.assertAlmostEqual(y1 - y0, v1 - v0, places=3)
            rows[(round(y0, 2), round(y1, 2))].append((x0, x1))
        self.assertTrue(rows)
        for (y0, y1), spans in rows.items():
            spans.sort()
            # Pieces abut without overlap and reach both 16:9 bounds.
            for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
                self.assertAlmostEqual(a1, b0, places=3)
            self.assertLessEqual(spans[0][0], wb[0])
            self.assertGreaterEqual(spans[-1][1], wb[1])
        bands = sorted(rows)
        for (a0, a1), (b0, b1) in zip(bands, bands[1:]):
            self.assertAlmostEqual(a1, b0, places=3)
        self.assertGreaterEqual(bands[0][0], y)
        self.assertLessEqual(bands[-1][1], y + depth)
        return native, drawn, inside

    def check_cap(self, tiles, top, layer, shift, band, past, wb):
        """The band's lines, all drawn higher by the same from its inner end on:
        never upside down, joined, and out to where 16:9 looks."""
        x, y, width, height, w, h = layer
        depth = height * h
        inner = y + band if top else y + depth - band
        higher = (band + past) / band
        rows = defaultdict(list)
        for x0, y0, x1, y1, u0, v0, u1, v1 in tiles:
            self.assertGreater(v1, v0)
            self.assertAlmostEqual(y1 - y0, (v1 - v0) * higher, places=2)
            line = round((y0 - inner) / higher) + (band if top else depth - band)  # of the layer, from its top
            s = (line + int(shift[1])) % depth
            self.assertEqual(v0, 64 * (s // height) + s % height)
            s = (int(round(x0)) - x + int(shift[0])) % (width * w)
            self.assertEqual(u0, 64 * (s // width) + s % width)
            rows[round(y0, 2), round(y1, 2)].append((x0, x1))
        ends = sorted(rows)
        for (_, a), (b, _) in zip(ends, ends[1:]):
            self.assertAlmostEqual(a, b, delta=0.02)
        self.assertAlmostEqual(ends[-1][1] if top else ends[0][0], inner, delta=0.02)
        self.assertAlmostEqual(ends[0][0] if top else ends[-1][1], y - past if top else y + depth + past, delta=0.02)
        for spans in rows.values():
            spans.sort()
            for (_, a), (b, _) in zip(spans, spans[1:]):
                self.assertAlmostEqual(a, b, places=3)
            self.assertLessEqual(spans[0][0], wb[0])
            self.assertGreaterEqual(spans[-1][1], wb[1])

    def test_narrow_footprint_repeats(self):
        # A 192-wide footprint repeats across a window more than twice as
        # wide; native draws one period from the row origin only.
        native, wide, _ = self.check(camera(), 1.0, (-40, -100, 48, 50, 4, 4), (0, 0))
        self.assertGreater(len(wide), len(native))

    def test_scroll_phases(self):
        for sx in (-129, -48, -1, 0, 1, 47, 48, 191, 500):
            self.check(camera(), 1.0, (-100, -100, 48, 50, 4, 4), (sx, 7))

    def test_caps_only_on_the_backdrop(self):
        # The 4:3 view stays inside the layer and the turned 16:9 one does
        # not: capped above and below when the layer is the opaque backdrop,
        # left alone when it is an additive overlay.
        for opaque in (True, False):
            for sy in (0, 13, -70, 260):
                native, wide, inside = self.check(
                    camera(0.4), 1.0, (-100, -175, 48, 35, 4, 10), (5, sy), opaque)
                capped = [t for t in wide if t[1] < -175 or t[3] > 175]
                self.assertEqual(bool(capped), opaque)
                self.assertFalse(inside)
        # 4:3 already sees past a short layer: its caps reach into the 4:3
        # window and fill what native 4:3 leaves empty there.
        native, wide, inside = self.check(camera(0.4), 1.0, (-100, -70, 48, 40, 4, 3),
                                          (5, 13), True)
        self.assertTrue(inside)

    def test_ground_behind_the_text_box(self):
        """Background 35's ground ends at 112. A view that passes it only
        behind the text box draws it as 4:3 does (SP TWP 11: to 137)."""
        layer = (-480, -80, 80, 96, 12, 2)
        for y, scale, more in ((0, 1, 0), (0, 0.82, 0), (30, 1, 0), (45, 1, 6), (80, 1, 41)):
            tiles, bounds = self.mesh_tiles(camera(0, 0, y, scale), layer)
            low = max(t[3] for t in tiles)
            self.assertAlmostEqual(low, 112 + more, delta=1.1, msg=(y, scale, bounds))
            self.assertEqual(any(abs(t[3] - t[1] - (t[7] - t[5])) > 1e-3 for t in tiles), more > 0)

    def mesh_tiles(self, cam, layer):
        self.mesh.lib.mesh_blend(0x44)
        self.mesh.lib.mesh_band(-1, 112)
        return self.mesh.run(cam, 0.0, layer, (0, 0), HALF169)

    def test_shaking_camera(self):
        """What a shake has shown stays, then goes back a little at a time; a cut and a pan are followed at once."""
        level = self.mesh.hold([camera()])[0]
        shake = [camera(y=y) for y in (0, 20, -12, 15, 0, 18, -5)]
        each = [self.mesh.hold([c])[0] for c in shake]
        held = self.mesh.hold(shake + [camera()] * 60)
        far = max(each, key=lambda e: e[1])[1], min(each)[0]
        last = max(k for k, e in enumerate(each) if e[1] == far[0])
        for k in range(last, last + 17):
            self.assertEqual(held[k][1], far[0])
        for (a, b, _), (c, d, _) in zip(held[8:], held[9:]):
            self.assertLessEqual(a, c)
            self.assertLessEqual(c, a + 2)
            self.assertLessEqual(d, b)
            self.assertLessEqual(b, d + 2)
        far = [e[1] for e in self.mesh.hold([camera(y=90)] + [camera(y=-50)] * 120)]
        self.assertEqual(far[:7], [far[0]] * 7)
        self.assertLess(far[8], far[0])
        self.assertLessEqual(max(a - b for a, b in zip(far, far[1:])), 2)
        self.assertEqual(far[-1], self.mesh.hold([camera(y=-50)])[0][1])
        self.assertEqual(held[-1][:2], level[:2])
        for cut in (camera(y=20, scale=0.7), camera(rot=0.5), camera(x=400)):
            self.assertEqual(self.mesh.hold([camera(y=30), camera(y=-30), cut])[-1], self.mesh.hold([cut])[0])
        self.assertEqual([h[2] for h in held], [1] + [0] * (len(held) - 1))
        pan = [camera(y=3 * k) for k in range(30)]
        outward = self.mesh.hold(pan), [self.mesh.hold([c])[0] for c in pan]
        side = 1 if outward[1][-1][1] > outward[1][0][1] else 0
        self.assertEqual([e[side] for e in outward[0]], [e[side] for e in outward[1]])

    def test_caps_within_the_band(self):
        # A thin covered band at each edge: the caps show only those lines.
        for band in ((5, 9), (1, 1), (35, 12)):
            native, wide, _ = self.check(camera(0.5), 1.0, (-100, -150, 48, 35, 4, 9),
                                         (5, 13), True, band)
            capped = [t for t in wide if t[1] < -150 or t[3] > 165]
            self.assertTrue(capped)

    def test_rotated_cameras(self):
        rng = random.Random(3)
        reached = 0
        for _ in range(60):
            cam = camera(rng.uniform(-1.5, 1.5), rng.randrange(-80, 80), rng.randrange(-60, 60),
                         rng.uniform(0.7, 1.3))
            layer = (rng.randrange(-300, 100), rng.choice((-300, -150)), rng.choice((32, 48, 64)),
                     rng.choice((30, 60)), rng.randrange(2, 8), 10)
            _, _, inside = self.check(cam, rng.choice((1.0, -1.0)), layer,
                                      (rng.uniform(-300, 300), rng.uniform(-50, 50)))
            reached += bool(inside)
        self.assertGreater(reached, 5)

    def test_paired_and_split_views(self):
        """At 4:3's half-width the bounds are the game's own in every view."""
        rng = random.Random(5)
        for reset in range(4):
            for _ in range(20):
                cam = camera(rng.uniform(-1.5, 1.5), rng.randrange(-80, 80), rng.randrange(-60, 60),
                             rng.uniform(0.7, 1.3))
                native, same, wide = (ct.c_short * 4)(), (ct.c_short * 4)(), (ct.c_short * 4)()
                face = rng.choice((1.0, -1.0))
                self.mesh.lib.mesh_bounds(cam, face, reset, 160, native, same)
                self.mesh.lib.mesh_bounds(cam, face, reset, HALF169, native, wide)
                self.assertEqual(list(native), list(same), reset)
                self.assertLessEqual(wide[0], native[0])
                self.assertGreaterEqual(wide[1], native[1])

    def test_waiting_units(self):
        """Within 4:3's border nothing moves; at 256 a unit is as far from
        16:9's border as from 4:3's, and 8/3 more."""
        for size in (1, 0.8):
            edge = 160 / size
            for x in (0, 96, edge - 1, edge):
                self.assertAlmostEqual(self.mesh.lib.unit_place(1, size, x), x, places=3)
            for side in (1, -1):
                self.assertAlmostEqual(self.mesh.lib.unit_place(1, size, side * 256),
                                       side * (256 + edge / 3 + 8 / 3), places=2)
                self.assertAlmostEqual(self.mesh.lib.unit_place(0, size, side * 256), side * 256, places=3)


if __name__ == "__main__":
    unittest.main()
