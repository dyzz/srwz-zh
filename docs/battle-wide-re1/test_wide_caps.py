"""What bake_wide_backgrounds.py writes into every SP battle background.
Needs the SP disc; no emulator."""

import struct
import unittest

from bake_wide_backgrounds import START, bake
from script_assets import Archive
from tbg import EMPTY, Background, background


class BandTests(unittest.TestCase):
    def test_bands(self):
        sides = short = 0
        tbg = Archive("TBG")
        for slot in range(155):
            data = tbg.read(slot)
            if slot in EMPTY:
                self.assertEqual(bake(data, slot), data)
                continue
            old = Background(slot, data)
            new = bake(data, slot, old)
            self.assertEqual(len(new), len(data), slot)
            back = bytearray(new)
            for m in background(new, slot).layers:
                at, depth = START + m.table - 4, m.h * m.ny
                bands = struct.unpack_from("<2H", new, at)
                back[at : at + 4] = bytes(4)
                for band, top in zip(bands, (1, 0)):
                    if not band:
                        continue
                    sides += 1
                    short += band < depth
                    self.assertTrue(m.blend == 0x44 and m.rgba[3] >= 128 and band <= depth, slot)
                    line = [old.line_clear(m, d if top else depth - 1 - d) < 0.25
                            for d in range(min(band + 1, depth))]
                    self.assertEqual(line, [True] * band + [False] * (band < depth), slot)
                    # Its lines stay the same ones while the layer drifts.
                    self.assertTrue(not m.dy or band == depth, slot)
            self.assertEqual(bytes(back), data, slot)
        self.assertEqual((sides, short), (319, 114))


if __name__ == "__main__":
    unittest.main()
