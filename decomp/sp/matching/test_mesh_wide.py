"""Host checks of emit_mesh_wide (decomp/sp/wide) against the matched
emit_mesh, on synthetic background layers. No ROM is needed."""

import ctypes as ct
import random
import shutil
import subprocess
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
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
        path = Path(folder) / "mesh_wide.so"
        subprocess.run(
            ["clang", "-std=c11", "-O2", "-I.", "-Ibattle", "-I../wide", "-shared", "-fPIC",
             "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter", "-Wno-sign-compare",
             "-Wno-int-to-pointer-cast", "-ffp-contract=off", "-fno-strict-aliasing",
             "tests/mesh_wide.c", "-o", str(path)],
            cwd=HERE, check=True,
        )
        self.lib = ct.CDLL(str(path))
        f = ct.c_float
        self.lib.mesh_blend.argtypes = [ct.c_int]
        self.lib.mesh_probe.argtypes = [ct.POINTER(Sprite), f] + [ct.c_int] * 6 + [
            f, f, f, ct.POINTER(f), ct.c_int, ct.POINTER(ct.c_short)]
        self.lib.mesh_clips.argtypes = [ct.POINTER(ct.c_int), ct.c_int]
        self.lib.mesh_bounds.argtypes = [ct.POINTER(Sprite), f, ct.c_int, f] + [ct.POINTER(ct.c_short)] * 2
        self.lib.unit_place.argtypes, self.lib.unit_place.restype = [ct.c_int, f, f], f

    def run(self, camera, face, layer, shift, half):
        """Tiles, bounds, and the SCISSOR_1 columns each tile was drawn with."""
        out = (ct.c_float * (8 * 4096))()
        bounds = (ct.c_short * 4)()
        n = self.lib.mesh_probe(ct.byref(camera), face, *layer, *shift, half, out, 4096, bounds)
        assert n >= 0, n
        tiles = [tuple(out[8 * i : 8 * i + 8]) for i in range(n)]
        clips = (ct.c_int * (2 * 4096))()
        assert self.lib.mesh_clips(clips, 4096) == n
        return tiles, tuple(bounds), [tuple(clips[2 * i : 2 * i + 2]) for i in range(n)]


FULL = (0, 639)


def mirrored_line(d, depth, top, band=None):
    """Footprint line (from the top, unscrolled) shown d lines past the top
    or bottom edge in a mirrored repeat of the band lines at the edge."""
    band = band or depth
    p, r = divmod(d, band)
    e = r if p % 2 == 0 else band - 1 - r  # lines in from the edge
    return e if top else depth - 1 - e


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
        native, nb, nclips = self.mesh.run(cam, face, layer, shift, 0)
        drawn, wb, clips = self.mesh.run(cam, face, layer, shift, HALF169)
        self.assertEqual(set(nclips), {FULL} if native else set())
        # Nothing narrows SCISSOR_1: every 16:9 tile, caps included, is drawn
        # in the pass's own rectangle.
        self.assertEqual(set(clips), {FULL})
        # The wider window contains the 4:3 one.
        self.assertLessEqual(wb[0], nb[0])
        self.assertGreaterEqual(wb[1], nb[1])
        # Every tile the 4:3 path draws is drawn identically.
        self.assertLessEqual(set(native), set(drawn))
        # A cap on a side whenever 16:9 reaches past that edge, drawn once
        # across the whole output, into the 4:3 window too where 4:3 itself
        # sees past the edge ("inside": cap tiles within the 4:3 bounds).
        cap_top, cap_bottom = opaque and wb[2] < y, opaque and wb[3] > y + depth
        self.assertEqual(len(set(drawn)), len(drawn))
        inside = [t for t in drawn if (t[3] <= y or t[1] >= y + depth)
                  and t[1] < nb[3] and t[3] > nb[2] and t[0] < nb[1] and t[2] > nb[0]]
        wide = drawn
        rows = defaultdict(list)
        for x0, y0, x1, y1, u0, v0, u1, v1 in wide:
            # Identity pose: one source texel per unit, and the UV phase
            # follows the scroll on both sides of the footprint.
            self.assertEqual(x1 - x0, u1 - u0)
            s = (int(round(x0)) - x + int(shift[0])) % period
            self.assertEqual(u0, 64 * (s // width) + s % width, (x0, u0, shift))
            if y0 < y or y1 > y + depth:
                # A cap: a mirrored repeat of the layer past its edge. On
                # even passes the UV rows are swapped (upside down).
                self.assertTrue(y1 <= y or y0 >= y + depth, (y0, y1))
                top = y1 <= y
                self.assertTrue(cap_top if top else cap_bottom)
                k = int(round(y - y1 if top else y0 - y - depth))
                b = (band or (0, 0))[0 if top else 1] or depth
                mirrored = not (k // b) % 2
                self.assertAlmostEqual(v0 - v1 if mirrored else v1 - v0, y1 - y0, places=3)
                # The line next to the edge, as the reference names it.
                t = (mirrored_line(k, depth, top, b) + int(shift[1])) % depth
                near = (v1 if mirrored else v1 - 1) if top else (v0 - 1 if mirrored else v0)
                self.assertEqual(near, 64 * (t // height) + t % height, (y0, y1, shift))
            else:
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
        # The rows join without a gap and reach the 16:9 top and bottom on
        # a capped side; an overlay stops at its own edges.
        for (a0, a1), (b0, b1) in zip(bands, bands[1:]):
            self.assertAlmostEqual(a1, b0, places=3)
        if cap_top:
            self.assertLessEqual(bands[0][0], wb[2])
        else:
            self.assertGreaterEqual(bands[0][0], y)
        if cap_bottom:
            self.assertGreaterEqual(bands[-1][1], wb[3])
        else:
            self.assertLessEqual(bands[-1][1], y + depth)
        return native, wide, inside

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
                capped = [t for t in wide if t[3] <= -175 or t[1] >= 175]
                self.assertEqual(bool(capped), opaque)
                self.assertFalse(inside)
        # 4:3 already sees past a short layer: its caps reach into the 4:3
        # window and fill what native 4:3 leaves empty there.
        native, wide, inside = self.check(camera(0.4), 1.0, (-100, -60, 48, 40, 4, 3),
                                          (5, 13), True)
        self.assertTrue(inside)

    def test_cap_piece_is_a_mirrored_repeat(self):
        f = self.mesh.lib.mesh_cap_piece
        f.argtypes = [ct.c_int] * 6 + [ct.c_void_p]
        out = (ct.c_int * 2)()
        for height, h in ((32, 1), (40, 3), (16, 5)):
            depth = height * h
            for band in sorted({depth, depth - 1, 27, 7, 1} - {0}):
                if band > depth:
                    continue
                for scroll in (0, 7, -13, 3 * depth + 5):
                    for top in (1, 0):
                        k = 0
                        while k < 5 * depth:
                            row = f(k, band, depth, height, scroll, top, out)
                            v, part = out
                            self.assertGreater(part, 0)
                            self.assertLessEqual(v + part, height)
                            mirrored = not (k // band) % 2
                            # Line i of the piece (texture order) is shown
                            # past the edge at the distance the reference gives.
                            for i in range(part):
                                src = row * height + v + i
                                d = k + (i if mirrored == bool(top) else part - 1 - i)
                                ref = (mirrored_line(d, depth, top, band) + scroll) % depth
                                self.assertEqual(src, ref, (height, h, band, scroll, top, k, i))
                            self.assertEqual((k + part - 1) // band, k // band)
                            k += part

    def test_caps_mirror_within_the_band(self):
        # A thin covered band at each edge: the caps repeat only those lines.
        for band in ((5, 9), (1, 1), (35, 12)):
            native, wide, _ = self.check(camera(0.5), 1.0, (-100, -150, 48, 35, 4, 9),
                                         (5, 13), True, band)
            capped = [t for t in wide if t[3] <= -150 or t[1] >= 165]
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
