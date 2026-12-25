"""What paired and split turns need besides, at 0.8, leaves the full screen as
it is. Needs the SP disc; no emulator."""

import unittest
from tempfile import TemporaryDirectory

import numpy as np

from bake_wide_pieces import SMALL, Baker
from wide_player import HALF169, archive, shot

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
                    self.assertLessEqual(np.abs(old[clock][0] - new[clock][0]).max(), 2, (n, clock))
                    gained += (np.abs(old[clock][1] - new[clock][1]).max(2) > 24).sum()
        self.assertGreater(gained, 0)


if __name__ == "__main__":
    unittest.main()
