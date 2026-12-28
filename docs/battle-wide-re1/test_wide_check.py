"""The checker sees what is broken and is quiet about what is mended."""
import copy
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import bake_wide_pieces
from bake_wide_pieces import Baker
import check_wide_picture
from check_wide_picture import Checker, listed, verdict
from find_wide_gaps import Gaps, holes
from check_wide_parked import GROUND, H, W, torn
from probe_wide_check import probe
from wide_cases import CASES, Case
from wide_player import BG, HALF169, archive, shot, tops


class Check(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.checker, cls.baker = Checker(cls.tmp.name), Baker(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def found(self, n, case=None, drawn=True):
        """{(kind, bank, sequence, margin): x} in TWP n, baked as listed or by
        this case, or without what is drawn by hand."""
        with patch.dict(CASES, {("TWP", n): case} if case else {}), patch.object(
                self.baker, "drawn", self.baker.drawn if drawn else {}):
            data = self.baker.bake("TWP", n)[0]
        return {(r[0], r[1], r[2], r[5]): r[-1] for r in self.checker.check("TWP", n, data)}

    def test_cut(self):
        cut = ("end", 2, 0, "right")
        self.assertIn(cut, self.found(464, Case()))
        self.assertNotIn(cut, self.found(464))

    def test_short_of_the_border(self):
        """A picture of 16:9's own that goes no further than 4:3 does."""
        cut = ("border", 2, 0, "left")
        self.assertIn(cut, self.found(116, Case(trim=True)))
        self.assertNotIn(cut, self.found(116))

    def test_piece_of_a_line(self):
        """An arm that stops at the border, 40 rows of the 176 that the line has."""
        found = self.found(581, drawn=False)
        self.assertIn(("part", 2, 0, "right"), found)
        self.assertNotIn(("part", 2, 0, "left"), found)

    def test_made(self):
        """A picture on its side that stops in the middle; one that ends at the border with nothing past it."""
        with patch.object(check_wide_picture, "checker", self.checker, create=True):
            for n, seed in ((116, 21), (1084, 5)):
                with self.subTest(n=n):
                    self.assertTrue(probe("TWP", n, seed, self.baker.bake("TWP", n)[0])[-1])

    def test_lids(self):
        """A pilot's close-up opens between two clear lids that keep the dark
        ground out by their depth. In 16:9 none is left waiting at its left."""
        def bare(data, clock, x, y, n=157):
            """Is only the ground there, x and y from the middle of 16:9?"""
            self.checker.start("TCI")
            lib = self.checker.library(data, list(archive("TCI").resources(n, data)))
            key = tops(lib, True)[0]
            frame = next(f for at, f in self.checker.timeline(lib).play(lib.seq(*key)) if at == clock)
            picture = shot(self.checker.sc, frame, 1)
            return tuple(picture[int(y) + 112, int((x + HALF169) * 640 / (2 * HALF169))]) == BG

        baked = self.baker.bake("TCI", 157)[0]
        self.assertTrue(bare(baked, 8, -200, 0) and not bare(baked, 18, 0, -80))
        self.assertFalse(bare(baked, 30, -400, 0))
        # Nor does one come in again from the other side, over the face.
        self.assertFalse(bare(self.baker.bake("TCI", 155)[0], 20, 0, 60, 155))
        # One that moves to the right: the two gape past the 4:3 border.
        self.assertTrue(bare(self.baker.bake("TCI", 156)[0], 16, -400, -70, 156))
        # Clear pictures at depths of their own part two faces: no eye, no third.
        self.assertFalse(bare(self.baker.bake("TCI", 2)[0], 20, 0, 60, 2))
        with patch.object(bake_wide_pieces, "third_lid", lambda *_: None):
            self.assertFalse(bare(self.baker.bake("TCI", 156)[0], 16, -400, -70, 156))
        with patch.object(bake_wide_pieces, "lid", lambda *_: {}):
            self.assertTrue(bare(self.baker.bake("TCI", 157)[0], 30, -400, 0))

    def test_list(self):
        self.assertLessEqual({v for rows in listed().values() for *_, v in rows}, {"art", "fault"})

    def test_place(self):
        """What was looked at passes at its place, its clock and its size, and nothing else beside it."""
        known = {("TWP", 1, "end", 2, 0, "left"): [(-350, 40, 50, "art")]}

        def told(clock, size, x):
            return verdict(known, "TWP", 1, ("end", 2, 0, 5, "left", "left", 2, 0, clock, 10, size, 99, x))
        self.assertEqual(told(44, 55, -345), "art")
        self.assertEqual({told(44, 55, -390), told(80, 55, -350), told(44, 90, -350)}, {"new"})

    def test_waits(self):
        """What is parked past the 4:3 border, but for the table of what is pushed out."""
        for n, where in ((226, ("waits", 2, 1, "left")), (843, ("waits", 2, 7, "left"))):
            with self.subTest(n=n):
                self.assertNotIn(where, self.found(n))
                with patch.object(self.baker, "parked", {}):
                    found = self.found(n)
                self.assertIn(where[:3], {k[:3] for k in found})

    def test_small_waits(self):
        """A scrap with nothing of its drawing inside 4:3 is told after a few clocks, and however small if it stays."""
        for n, where in ((1006, ("waits", 2, 11, "right")), (964, ("waits", 2, 2, "left"))):
            with self.subTest(n=n):
                self.assertNotIn(where, self.found(n))
                with patch.object(self.baker, "parked", {}):
                    self.assertIn(where, self.found(n))

    def test_pushed_waits(self):
        """What is pushed on other clocks only is told on the rest, what pops up for eight, and what stands for three where it is pushed from elsewhere, each by its number on the disc."""
        for n, bank, index, track, clocks in ((518, 2, 3, 23, range(275, 283)), (518, 2, 3, 23, range(301, 306)), (833, 2, 0, 14, range(33, 45)), (407, 2, 8, 42, range(64))):
            with self.subTest(n=n):
                self.assertNotIn(("waits", bank, index, "right"), self.found(n))
                left = copy.deepcopy(self.baker.parked["TWP", n])
                for t in clocks:
                    left[bank, index][track].pop(t, None)
                with patch.dict(self.baker.parked, {("TWP", n): left}):
                    data = self.baker.bake("TWP", n)[0]
                self.assertIn(("waits", bank, index, track), {r[:4] for r in self.checker.check("TWP", n, data)})

    def test_torn(self):
        """A drawing that goes on inside 4:3 may not lose its outer part; one that is out there whole may."""
        disc = np.broadcast_to(np.array(GROUND[:], "<i2"), (H, W, 3)).copy()
        disc[4:12, W * 3 // 4:] = 200  # it comes out of 4:3's border
        disc[20:26, -8:] = 200         # it lies out there
        self.assertEqual(torn(disc, disc), 0)
        whole, half = disc.copy(), disc.copy()
        whole[20:26, -8:] = GROUND[:]
        half[4:12, -8:] = GROUND[:]
        self.assertEqual(torn(disc, whole), 0)
        self.assertEqual(torn(disc, half), 8 * 8)

    def test_gap(self):
        """Clouds that shake: their corner peeps into 4:3 on some clocks, and 16:9 has a bare one there."""
        self.assertEqual(holes(Gaps(self.tmp.name), "TWP", 187), [])
        with patch.dict(CASES, {("TWP", 187): Case()}):
            self.assertIn((2, 5), {r[2:4] for r in holes(Gaps(self.tmp.name), "TWP", 187)})

    def test_chain(self):
        """Chains, feelers and cords that stop past the 4:3 border, a few units across, at either end."""
        for n, cut in ((1039, {("slim", 3, 0, "left"), ("slim", 2, 10, "right")}),
                       (205, {("slim", 2, 0, "left"), ("slim", 2, 11, "right")})):
            with self.subTest(n=n):
                self.assertLessEqual(cut, set(self.found(n, Case())))
                self.assertFalse(cut & set(self.found(n)))


if __name__ == "__main__":
    unittest.main()
