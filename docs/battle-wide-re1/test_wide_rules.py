"""Pins for the rules of what goes on in 16:9 (decomp/sp/wide/rules). Needs
clang and the SP disc; no emulator."""

import ctypes as ct
from dataclasses import replace
import random
import shutil
import statistics
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

import numpy as np

from bake_wide_pieces import ASKED, DRAW, HOLD, MIRROR, PLAIN, WANT, Baker, beyond, scanner
from script_assets import DOC, JP
from wide_cases import CASES
from wide_player import HALF169, Timeline, archive, frame_at, instances, library, media, shot
import wide_strips
from wide_textures import Textures
from wide_tracks import SPRITE


# (TWP, sequence, clock), the layer's texture page and place in it, and how its
# sides go on: (how, lines from the edge).
CONTINUED = (
    ((735, 13348, 142), 0x4001, (72, 120), {}),  # a burst just touches both sides
    ((671, 344, 74), 0x6105, (0, 96), {"left": (MIRROR, 1)}),  # an arc of lightning is cut
    ((945, 207952, 36), 0x5015, (0, 128), {"right": (HOLD, 0)}),  # a jet's core, half as wide as its picture
    ((252, 4276, 114), 0x020C, (472, 0), {"bottom": (HOLD, 0)}),  # black: a beam's stencil
    ((495, 219360, 18), 0x0911, (256, 0), {"left": (MIRROR, 0), "right": (HOLD, 0)}),  # a white flash drawn as a picture
    ((1187, 248156, 42), 0x1905, (112, 56), {"right": (HOLD, 0)}),  # a beam's end goes on, its long sides do not
    ((588, 209312, 42), 0x021C, (128, 0), {}),  # a ring inside a clear border
    ((743, 60972, 72), 0x0308, (344, 0), {"top": (MIRROR, 0), "bottom": (MIRROR, 3)}),  # a cut three lines inside the picture
    ((116, 300, 114), 0x0208, (272, 0), {"top": (MIRROR, 7), "bottom": (MIRROR, 0)}),  # from seven lines in
)


@unittest.skipUnless(shutil.which("clang") and JP.exists(), "local data")
class WideRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.sc = scanner(cls.tmp.name, "wide_probe")

    def test_texel_lookup(self):
        from srwz.psmt4 import unswizzle_psmt4
        from srwz.tim2_writeback import unswizzle_psmt8

        d, _ = media("TWP", 110)
        tex = Textures(d)
        rng = random.Random(1)
        for kind in (5, 4):
            data, pics, _ = tex.packs[kind]
            p = pics[1]
            raw = data[p.offset + p.header_size : p.offset + p.header_size + p.image_size]
            full = (
                unswizzle_psmt8(raw, p.width, p.height)
                if kind == 5
                else unswizzle_psmt4(raw, p.width, p.height, row_major_pages=True)
            )
            for _ in range(2000):
                x, y = rng.randrange(p.width), rng.randrange(p.height)
                self.assertEqual(full[y * p.width + x], tex.index(kind, 1, x, y))

    @staticmethod
    def texel(s, k, x):
        """Column (k 0) or row (k 1) emit_sprite samples at local x + 0.5."""
        pos, size = map(int, ((s.cx, s.u), (s.cy, s.v))[k])
        first = int((s.du, s.dv)[k]) & 511
        at = x - pos
        if s.b >> (21 - k) & 1:
            at = size - 1 - at
        low, high = first, first + size - 1
        if s.b >> 8 & 3 == 1:
            low, high = first + int(s.m[4 + 2 * k]), first + size - int(s.m[5 + 2 * k])
        return min(max(first + at, low), high)

    def test_mirror_folds_the_texture(self):
        # Beyond a mirrored edge the picture folds back at the edge, copy by
        # copy, each fold's texel shown once, and every added unit is drawn once.
        rng = random.Random(3)
        got = np.zeros(64, SPRITE).view(np.recarray)
        for _ in range(500):
            s = np.zeros(1, SPRITE).view(np.recarray)[0]
            mode = rng.choice((0, 1))
            s.b = mode << 8 | rng.randrange(4) << 20
            s.u, s.v = rng.randrange(8, 256), rng.randrange(8, 256)
            s.du, s.dv = rng.randrange(200), rng.randrange(200)
            s.cx, s.cy = rng.randrange(-200, 0), rng.randrange(-200, 0)
            if mode:
                s.m[:] = [0x44, 0x80, 0, 0, 0, 1, 0, 1]
            axis, side, reach = rng.randrange(2), rng.randrange(2), rng.randrange(1, 300)
            out = [-1, -1]
            out[axis] = side
            n = self.sc.c.wide_mirror(s.tobytes(), (ct.c_int * 2)(*out), reach, ct.c_void_p(got.ctypes.data), 64)
            pos, size = map(int, ((s.cx, s.u), (s.cy, s.v))[axis])
            seen = {}
            for q in got[:n]:
                a, b = map(int, ((q.cx, q.u), (q.cy, q.v))[axis])
                for x in range(a, a + b):
                    self.assertNotIn(x, seen)
                    seen[x] = self.texel(q, axis, x)
                other = 1 - axis
                a, b = map(int, ((s.cx, s.u), (s.cy, s.v))[other])
                for x in (a, a + b // 2, a + b - 1):
                    self.assertEqual(self.texel(q, other, x), self.texel(s, other, x))
            self.assertEqual(len(seen), reach)
            for d in range(reach):
                fold = (d + 1) % (2 * size - 2)
                fold = fold if fold < size else 2 * size - 2 - fold
                x, inside = (pos + size + d, pos + size - 1 - fold) if side else (pos - 1 - d, pos + fold)
                self.assertEqual(seen[x], self.texel(s, axis, inside), (axis, side, d))

    def test_palette_bank_4bit(self):
        # emit_sprite uploads palettes[m2 & 7] for 4-bit textures too; the
        # Python reader and read_edge's reader agree on a bank-1 texture
        # (TWP 197, picture 2, palette 0x19).
        d, blocks = media("TWP", 197)
        library(self.sc, d, blocks)
        tex = Textures(d)
        out = (ct.c_int * 4)()
        cols = tex.colours(4, 0x19)
        for y in range(0, 176, 5):
            for x in range(40, 304, 11):
                self.assertGreaterEqual(self.sc.c.wide_texel(0, 0x19, 0x09, x, y, out), 0)
                self.assertEqual(tuple(out), cols[tex.index(4, 2, x, y)], (x, y))

    def test_known_lines(self):
        # read_edge against the texels themselves, and with more lines asked
        # for than it keeps: a kept line is the one a fresh read gives.
        d, blocks = media("TWP", 197)
        library(self.sc, d, blocks)
        tex, rng = Textures(d), random.Random(5)
        got, new = (ct.c_float * 37)(), (ct.c_float * 37)()
        lines = []
        while len(lines) < 400:
            m0, m2 = rng.choice((0x44, 0x48, 0x42)), rng.choice((0x19, 0x09))
            line = rng.randrange(2), rng.randrange(170), rng.randrange(40)
            lines.append((m0, m2, *line, line[2] + rng.randrange(8, 120)))

        def ask(q, forget, out):
            return self.sc.c.edge_numbers(0, (ct.c_ubyte * 4)(q[0], 0x80, q[1], 0x09), *q[2:], forget, out)

        for _ in range(2000):
            q = rng.choice(lines[:rng.choice((20, 150, 400))])
            self.assertEqual(ask(q, 0, got), 1)
            q, k = (q, tuple(got))
            if rng.random() < 0.1:
                kept = [rng.choice(lines[:150]) for _ in range(8)]
                before = [(ask(p, 0, got), tuple(got)) for p in kept]
                for p, b in zip(kept, before):
                    ask(p, 1, new)
                    self.assertEqual(b[1], tuple(new), p)
            m0, m2, axis, at, lo, hi = q
            step = (hi - lo + 63) // 64
            cols = tex.colours(4, m2)
            texels = [cols[tex.index(4, 2, *((i, at) if axis else (at, i)))] for i in range(lo, hi, step)]
            out = [255 * t[3] / 128 if m0 == 0x44 else max(t[:3]) * t[3] / 128 for t in texels]
            shown = [[t[i] * t[3] / 128 for t in texels] for i in range(3)] + [out]
            self.assertAlmostEqual(k[0], max(map(statistics.pstdev, shown)), delta=0.05)
            # both are kept in sixteenths
            self.assertAlmostEqual(k[1], max(out), delta=1 / 16)
            self.assertAlmostEqual(k[2], sum(sum(c) for c in shown[:3]) / len(out), delta=1 / 16)
            for i, v in enumerate(out[::2][:30]):
                self.assertEqual(k[5 + i], min(255, int(v)))

    def aim(self, case):
        """What the rules say of a whole frame, TWP:sequence:clock."""
        self.sc.c.figure_frame.argtypes = [ct.c_void_p, ct.c_int, ct.c_float]
        found = self.sc.c.figure_frame(*instances(self.frame(*map(int, case.split(":")))), 1.0)
        return bool(found), Aim.in_dll(self.sc.c, "play_aim")

    def test_figures(self):
        # A listed face or machine is found in the frame it was judged on;
        # the gradient of 110:332 is not one.
        rows = (q.split() for q in (DOC / "shots.txt").read_text().splitlines())
        listed = dict.fromkeys(q[-1] for q in rows if q[1:2] == ["figure"] and q[0] != "#")
        self.assertGreater(len(listed), 100)
        for case in list(listed)[::20]:
            self.assertTrue(self.aim(case)[0], case)
        self.assertFalse(self.aim("110:332:62")[0])

    def test_shots(self):
        # A radar's frame is stretched, a cut portrait moves to the side, from
        # the first field it fades in on. Neither shot is enlarged.
        for case, layer in (("476:32804:8", -1), ("477:424:17", 1), ("477:424:48", 1), ("477:424:5", 0)):
            aim = self.aim(case)[1]
            self.assertEqual((aim.layer > 0) - (aim.layer < 0), layer, case)
            if layer:
                self.assertEqual(aim.zoom, 1)

    def test_enlarged_from_a_corner(self):
        # The ship's guns of 878 end at the right: the shot grows from 16:9's
        # left border and 4:3's first row, bit by bit, and is there before
        # the ship fades in, whose end would show else.
        with TemporaryDirectory() as tmp:
            b = Baker(tmp)
            b.start("TWP", 878)
            views = {clock: view for clock, _, view in b.play(b.library(*media("TWP", 878)), (2, 1))}
        self.assertEqual(views[300], PLAIN)
        for a, z in zip(range(300, 326), range(301, 327)):
            self.assertLess(views[a][0], views[z][0])
        for clock in (326, 331, 430):
            for got, want in zip(views[clock], (1.2, 0.2 * HALF169, 0.2 * 112)):
                self.assertAlmostEqual(got, want, 3)

    @unittest.skipUnless(wide_strips.ART.is_dir(), "the drawings stay out of the repository")
    def test_drawn_shots_are_not_enlarged(self):
        # 886: the pilot whose shoulder is drawn fills 16:9 as it is; the ship
        # of another shot, which has no drawing, stays enlarged.
        with TemporaryDirectory() as tmp:
            b = Baker(tmp)
            b.start("TWP", 886)
            lib = b.library(*media("TWP", 886))
            for key, enlarged in (((2, 6), False), ((2, 0), True)):
                self.assertEqual(any(view != PLAIN for _, _, view in b.play(lib, key)), enlarged, key)

    def test_out_of_range(self):
        # Light so large that a corner of it leaves the GS's coordinates: what
        # comes in again beside the screen is lost in 4:3 and so in 16:9, and
        # what only the enlargement pushes out is cut to what shows in every frame.
        s = np.zeros(1, SPRITE)
        s["cx"], s["cy"], s["u"], s["v"] = -92, -84, 184, 168
        recs = np.zeros(1, ASKED)
        recs["view"] = 1.2, 0.2 * HALF169, 0.2 * 112
        for x, scale, want in ((-600, 16, "lost"), (-426, 17, "cut"), (0, 8, None)):
            recs["m"] = scale, 0, 0, 10, x, 0
            got = beyond(s, recs)
            if want is None:
                self.assertEqual(got, {})
            elif want == "lost":
                self.assertEqual(got, {0: (184, 0, 0, 0)})
            else:
                left, right, top, bottom = got[0]
                self.assertTrue(0 < left and 0 < right and left + right < 184 and top + bottom < 168)
                both = np.concatenate([recs, recs])  # and once as in 4:3
                both["view"][1] = PLAIN
                self.assertEqual(beyond(s, both), {0: (0, 0, 0, 0)})
        # From -368 so far to the right that it comes in again at the left.
        s["cx"], s["u"] = 0, 420
        recs["m"], recs["view"] = (5.92, 0, 0, 1.6, -368, 0), PLAIN
        self.assertEqual(beyond(s, recs), {})
        self.assertEqual(beyond(s, recs, True), {0: (420, 0, 0, 0)})

    def test_strips(self):
        # 161's ground comes in two halves (rule 1), 176's row of tiles spans
        # 4:3 (rule 2): only its last tile on each side, top and bottom, goes
        # on; 252 lays a slanted row, several layers deep. 486 lays one gradient
        # twice, ramps opposed (rule 4). A robot's parts (110:332) and a whip's
        # links (640) are neither.
        self.sc.c.strip_frame.argtypes = [ct.c_void_p, ct.c_int, ct.c_float, ct.c_void_p, ct.c_int]
        got = (ct.c_int * 800)()
        for n, seq, clock, want in ((161, 329764, 48, [1, 1]), (176, 256, 132, [2] * 4), (486, 109880, 72, [4]),
                                    (252, 4276, 114, [2] * 22), (110, 332, 62, []), (640, 94308, 38, [])):
            frame = self.frame(n, seq, clock)
            count = self.sc.c.strip_frame(*instances(frame), 1.0, got, 100)
            self.assertEqual([got[8 * i + 1] for i in range(count)], want, n)

    def test_named_edges(self):
        # Ends and WRAPS of wide_cases: no straight edge from top to bottom is
        # left beside the 4:3 border. Fold: 52's rays go on past their light.
        def rows(picture):
            sides = [*range(54), *range(371, 424)]  # two scene units a column
            return max(int((np.abs(picture[:, x + 2] - picture[:, x]).max(1) > 14).sum()) for x in sides)

        with TemporaryDirectory() as tmp:
            b = Baker(tmp)
            for n, seq, clock in ((110, (2, 3), 0), (226, (2, 8), 136), (246, (2, 2), 88), (481, (2, 5), 40),
                                  (663, (2, 1), 88), (679, (2, 1), 80), (52, (2, 0), 256)):
                seen = []
                for d in media("TWP", n)[0], b.bake("TWP", n)[0]:
                    b.start("TWP", n)
                    b.look()
                    lib = b.library(d, list(archive("TWP").resources(n, d)))
                    frame = next(f for at, f in Timeline(lib).play(lib.seq(*seq)) if at == clock)
                    seen.append(shot(b.sc, frame, True, width=427, height=112)[:76])
                if n == 52:
                    self.assertGreater(seen[1][:, 380:].mean(), seen[0][:, 380:].mean() + 5)
                else:
                    self.assertGreater(rows(seen[0]), 70, n)
                    self.assertLess(rows(seen[1]), 50, n)

    def test_trim(self):
        # The last line of 663's streaks is dark, and they are half clear: no
        # thin upright line is left at either end of what the disc has.
        def thin(picture):
            a = picture.mean(2)
            return max(np.minimum(a[:, x - 4] - a[:, x], a[:, x + 4] - a[:, x]).mean() for x in range(371, 423))

        with TemporaryDirectory() as tmp:
            b = Baker(tmp)
            for trim, least, most in (True, -99, 3), (False, 9, 99):
                with mock.patch.dict(CASES, {("TWP", 663): replace(CASES["TWP", 663], trim=trim)}):
                    d = b.bake("TWP", 663)[0]
                b.look()
                lib = b.library(d, list(archive("TWP").resources(663, d)))
                frame = next(f for at, f in Timeline(lib).play(lib.seq(2, 2)) if at == 44)
                found = thin(shot(b.sc, frame, True, width=427, height=112)[:76].astype(float))
                self.assertTrue(least < found < most, (trim, found))

    def test_continued_or_not(self):
        # How the sides (left, right, top, bottom) of a layer (texture page, x
        # and y in it) go on in one frame.
        self.sc.c.bake_frame.argtypes = [ct.c_void_p, ct.c_int, ct.c_float, ct.c_void_p]
        found, s = np.zeros(4096, DRAW), np.zeros(4096, SPRITE)
        for where, page, at, want in CONTINUED:
            count = self.sc.c.bake_frame(*instances(self.frame(*where)), 1.0, found.ctypes.data)
            got = []
            for d in found[:count]:
                self.sc.c.bake_samples(int(d["handle"]), int(d["track"]), int(d["time"]) + 1, s.ctypes.data)
                q = s[d["time"]]
                if (int(q["m"][2]) << 8 | int(q["m"][3]), (int(q["du"]) & 511, int(q["dv"]) & 511)) == (page, at):
                    got.append({k: (int(side["kind"]), int(side["inset"]))
                                for k, side in zip(("left", "right", "top", "bottom"), d["side"]) if side["state"] == WANT})
            self.assertIn(want, got, where)
            self.assertEqual(max(map(len, got)), len(want), where)

    def frame(self, n, seq, clock):
        return frame_at(library(self.sc, *media("TWP", n)), seq, clock)


class Aim(ct.Structure):
    _fields_ = [("figure", ct.c_int), ("focus", ct.c_int), ("top", ct.c_float),
                ("zoom", ct.c_float), ("layer", ct.c_int)]


if __name__ == "__main__":
    unittest.main()
