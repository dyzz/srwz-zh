"""What bake_wide_backgrounds.py writes into every SP battle background.
Needs the SP disc; no emulator."""

import struct
import unittest

from bake_wide_backgrounds import MOST, START, bake
from check_wide_caps import exposed
from check_wide_ground import moved
from script_assets import Archive
from tbg import EMPTY, Background, background


class BandTests(unittest.TestCase):
    def test_staggered_floor(self):
        # The rear grass strip ends at 84. The last two strips span
        # 98..130 and 76..108. Neither masks the grass at the outer edge.
        for slot in (49, 68, 71):
            with self.subTest(slot=slot):
                new = bake(Archive("TBG").read(slot), slot)
                self.assertEqual(list(exposed(slot, new)), [])

    def test_sky_behind_a_wall(self):
        """The sky of 147 ends at 24, behind a wall: it is left as it is. Drawn on, it moved all that shows of it."""
        new = bake(Archive("TBG").read(147), 147)
        self.assertEqual(set(moved(147, new).values()), {0.0})
        self.assertGreater(min(moved(147, new, {(0, 0): 112}).values()), 0.1)

    def test_transparent_rim(self):
        data = Archive("TBG").read(131)
        new = bake(data, 131)
        wall = background(new, 131).layers[9]
        at = START + wall.table - 4
        self.assertEqual(struct.unpack_from("<HH", new, at), (18, 0))
        for band in (0, 8, 17):
            with self.subTest(band=band):
                old = bytearray(new)
                struct.pack_into("<H", old, at, band)
                self.assertEqual(list(exposed(131, bytes(old))), [(9, 0, "top", 4, 24, band)])
        self.assertEqual(list(exposed(131, new)), [])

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
            for i, m in enumerate(background(new, slot).layers):
                at, depth = START + m.table - 4, m.h * m.ny
                bands = struct.unpack_from("<2H", new, at)
                back[at : at + 4] = bytes(4)
                for band, top in zip(bands, (1, 0)):
                    if not band:
                        continue
                    sides += 1
                    most = min(depth, MOST[top])
                    short += band < most
                    self.assertTrue(m.blend == 0x44 and m.rgba[3] >= 128 and band <= most, slot)
                    line = [old.line_clear(m, d if top else depth - 1 - d) < 0.25
                            for d in range(min(band + 1, most))]
                    if (slot, i, top) == (131, 9, 1):
                        self.assertEqual((band, line), (18, [False] * 4 + [True] * 15))
                        continue
                    self.assertEqual(line, [True] * band + [False] * (band < most), slot)
                    # Other lines come to the edge while the layer drifts: none of them clear.
                    self.assertTrue(not m.dy or all(old.line_clear(m, d) < 0.25 for d in range(depth)), slot)
            self.assertEqual(bytes(back), data, slot)
        self.assertEqual((sides, short), (318, 99))


if __name__ == "__main__":
    unittest.main()
