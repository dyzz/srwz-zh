"""What paired and split turns need besides, at 0.8, leaves the full screen as
it is. Needs the SP disc; no emulator."""

import unittest
from tempfile import TemporaryDirectory

import numpy as np

from bake_wide_pieces import PLAIN, SMALL, Baker
from wide_player import HALF169, archive, instances, shot

# (TWP, bank, sequence): clocks where a mix-up of the two sizes showed.
SHOTS = {(54, 2, 0): range(184, 204, 6), (110, 2, 2): (135,), (1118, 2, 0): (224, 227)}


class SmallScenes(unittest.TestCase):
    def test_full_screen_stays(self):
        gained = 0
        with TemporaryDirectory() as tmp:
            b = Baker(tmp)
            for (n, *key), clocks in SHOTS.items():
                shots = []
                for small in (False, True):
                    new, _ = b.bake("TWP", n, small)
                    lib = b.library(new, list(archive("TWP").resources(n, new)))
                    shots.append({clock: [shot(b.sc, frame, 1, half).clip(0, 255) for half in (HALF169, HALF169 / SMALL)]
                                  for clock, frame, _ in b.play(lib, tuple(key)) if clock in clocks})
                old, new = shots
                self.assertEqual(sorted(new), sorted(clocks), n)
                for clock in clocks:
                    # A slice cut elsewhere is sampled a little otherwise: along its lines, no more.
                    apart = np.abs(old[clock][0] - new[clock][0]).max(2)
                    self.assertLess((apart > 24).mean(), .015, (n, clock))
                    gained += (np.abs(old[clock][1] - new[clock][1]).max(2) > 24).sum()
        self.assertGreater(gained, 0)

    def test_rays_reach_the_border(self):
        # 466's speed lines at 0.8: they ended 9% short of the right border.
        with TemporaryDirectory() as tmp:
            b = Baker(tmp)
            new, _ = b.bake("TWP", 466, True)
            lib = b.library(new, list(archive("TWP").resources(466, new)))
            frame = next(frame for clock, frame, _ in b.play(lib, (2, 1)) if clock == 64)
            picture = shot(b.sc, frame, 1, HALF169 / SMALL)
        inside, border = (picture[:, x].astype(float).max(1) for x in (-120, -4))
        dark = inside.min()
        lit = inside > dark + 60
        self.assertGreater(lit.sum(), 20)
        self.assertGreater(border[lit].mean() - dark, (inside[lit].mean() - dark) / 2)

    def test_gaps_at_the_border(self):
        # What only 0.8 showed: a thin ray of 1099 that ended 9% early, as its
        # track is out of sight on one other clock; the hull of 878 in the
        # black beside its dark panel; the drawn ends of 528's red strokes.
        spots = {(1099, (2, 12), 176): (slice(150, 162), slice(628, 638)),
                 (878, (2, 1), 380): (slice(185, 215), slice(600, 625)),
                 (528, (2, 3), 45): (slice(0, 224), slice(2, 12))}
        with TemporaryDirectory() as tmp:
            b = Baker(tmp)
            for (n, key, at), spot in spots.items():
                new, _ = b.bake("TWP", n, True)
                lib = b.library(new, list(archive("TWP").resources(n, new)))
                frame = next(frame for clock, frame, _ in b.play(lib, key) if clock == at)
                seen = shot(b.sc, frame, 1, HALF169 / SMALL).clip(0, 255)[spot]
                self.assertGreater((seen[..., 0] - seen[..., 2]).max(), 60, n)

    def test_range_of_the_gs(self):
        # A corner further than 2,047 from the middle comes in again from the
        # other side, and what lay out of sight covers the screen. The last is
        # a part of an enlarged shot; in the one before, the disc's own picture
        # reaches further still, and what stands for it may as well.
        with TemporaryDirectory() as tmp:
            b = Baker(tmp)
            for n, key, clocks in ((466, (2, 7), (155, 159)), (295, (2, 1), (76,)), (942, (2, 1), (143,)), (277, (2, 0), (184,))):
                new, _ = b.bake("TWP", n, True)
                lib = b.library(new, list(archive("TWP").resources(n, new)))
                for clock, frame, view in b.play(lib, key):
                    if clock not in clocks:
                        continue
                    out = np.zeros((4000, 11), "<f4")
                    drawn = out[:b.sc.c.shot_corners(*instances(frame), 1.0, out.ctypes.data, len(out))]
                    added = drawn[drawn[:, 10] == 0, :8]
                    self.assertGreater(len(added), 0, (n, clock))
                    own = np.abs(drawn[drawn[:, 10] == 1, :8]).max() if view == PLAIN else 0
                    self.assertLess(np.abs(added).max(), max(2048, own), (n, clock))

    def test_rays_beside_the_screen(self):
        # A ray that lies wholly beside 4:3 does not go on towards the middle:
        # in these shots 16:9 shows nothing that the script itself has not.
        with TemporaryDirectory() as tmp:
            b = Baker(tmp)
            b.parked = {}  # what is pushed out is another matter
            for n, key, clocks in ((643, (2, 10), (2, 6)), (1159, (2, 0), (100, 112))):
                new, _ = b.bake("TWP", n, True)
                lib = b.library(new, list(archive("TWP").resources(n, new)))
                for clock, frame, _ in b.play(lib, key):
                    for half in (HALF169, HALF169 / SMALL) if clock in clocks else ():
                        stock, wide = (shot(b.sc, frame, on, half).clip(0, 255) for on in (0, 1))
                        self.assertLess((np.abs(stock - wide).max(2) > 24).sum(), 10, (n, clock))


if __name__ == "__main__":
    unittest.main()
