"""Small positive and negative controls for the composited edge surveys."""
import json
import unittest

import numpy as np

from bake_wide_pieces import part_ramp
from check_wide_corners import flat_jump, ramp_jump, tips
from check_wide_extensions import detached, slab
from check_wide_masks import gaps
from check_wide_regressions import EXPOSURES, cut_fault, extension_fault
from make_wide_tails import follows_side
from script_assets import DOC
from wide_tracks import ALONGX, MODE, REVERSE, SPRITE


class Borders(unittest.TestCase):
    def test_matte_gap_depends_on_the_scene_behind_it(self):
        dark = np.zeros((224, 80, 3), np.uint8)
        bright = dark.copy()
        for width in range(1, 9):
            bright[32 + width, -width:] = 212
        self.assertEqual(list(gaps(dark, bright)), [(33, 40, 8, 36, 212)])
        self.assertFalse(list(gaps(bright, bright)))  # light painted on the cut-in
        self.assertFalse(list(gaps(bright, dark)))
        bright[:33, -1] = 212
        self.assertFalse(list(gaps(dark, bright)))  # top of an open wipe
        bright[:33] = 0
        bright[33:41, :-1] = 226
        self.assertFalse(list(gaps(dark, bright)))  # full-width hole across the picture

    def test_plates_must_show_a_step_on_the_correct_side(self):
        mask = np.zeros((224, 640), bool)
        mask[9:54, 560:] = True
        image = np.full((*mask.shape, 3), 160, np.uint8)
        image[mask] = 48
        self.assertEqual(slab(image, mask, True), (45, 112))
        self.assertEqual(slab(image[:, ::-1], mask[:, ::-1], False), (45, 112))
        self.assertIsNone(slab(image, mask, False))
        # The same rectangle over the same colour is harmless.
        image.fill(48)
        self.assertIsNone(slab(image, mask, True))
        # A gradient across the boundary is continuous.
        image[...] = np.arange(640, dtype=int)[None, :, None] // 3
        self.assertIsNone(slab(image, mask, True))

    def test_hold_must_reappear_beyond_a_gap_on_the_same_rows(self):
        mask = np.zeros((16, 80), bool)
        mask[:9, :20] = True
        mask[7:11, 61:] = True
        self.assertFalse(detached(mask))
        mask[11, 61:] = True
        self.assertTrue(detached(mask))
        mask[:, 0] = True
        self.assertFalse(detached(mask))

    def test_corner_needs_two_open_ends_and_an_inside(self):
        def paint(x, y):
            return 0, 0, 0, 128 if x + y >= 14 else 0

        self.assertEqual(list(tips(paint, 80, 80)), [(0, 14, 14)])
        self.assertFalse(list(tips(lambda x, y: paint(x, 0), 80, 80)))

    def test_a_diverging_fade_requires_continuity_underneath(self):
        pixels = np.zeros((7, 5, 3), np.int16)
        pixels[:, 2:] = np.arange(7)[:, None, None] * 3
        visible = np.ones(7, bool)
        delta = pixels[:, :, 0].copy()
        self.assertEqual(ramp_jump(pixels, delta, visible), (7, 18, 6))
        self.assertEqual(ramp_jump(pixels[::-1], delta[::-1], visible), (7, 18, 0))
        self.assertIsNone(ramp_jump(pixels, delta * 0, visible))
        visible[3] = False
        self.assertIsNone(ramp_jump(pixels, delta, visible))
        visible[:] = True
        pixels[1:, 2:] = 90
        delta = pixels[:, :, 0]
        self.assertIsNone(ramp_jump(pixels, delta, visible))
        self.assertEqual(flat_jump(pixels, delta, visible), (6, 90, 4))
        visible[3] = False
        self.assertIsNone(flat_jump(pixels, delta, visible))


class Playback(unittest.TestCase):
    def test_only_the_matching_shoulder_seam(self):
        def seam(n, camera, clock, kind="fade", x=601, y=208):
            return cut_fault(n, ((7, camera), clock, 7, camera, clock, 89, 400, 64,
                                 32, 48, kind, 0, 7, 18, x, y))

        self.assertTrue(seam(104, 1, 16))
        self.assertFalse(seam(104, 0, 16))
        self.assertTrue(seam(105, 0, 38))
        self.assertTrue(seam(105, 0, 50))
        self.assertFalse(seam(105, 0, 51))
        self.assertFalse(seam(105, 0, 38, "band"))
        self.assertFalse(seam(105, 0, 38, y=70))

    def test_child_clocks_are_not_camera_clocks(self):
        def hit(sp, seq, local, kind, bank=3):
            return extension_fault("TWP", sp, 206, (bank, seq, local, 0, 12, kind,
                                                     2, 0, 18, 850, 564, 100, 610, 190, 56, 88))

        self.assertTrue(hit(919, 6, 161, "fill"))
        self.assertTrue(hit(919, 6, 162, "fill-step"))
        self.assertFalse(hit(919, 6, 206, "fill"))
        self.assertFalse(hit(919, 5, 161, "fill"))
        self.assertFalse(hit(919, 6, 161, "fill", bank=2))
        self.assertEqual(EXPOSURES["TWP", 919], {((2, j), t) for j in (0, 4, 8) for t in (206, 207)})
        self.assertTrue(hit(312, 4, 107, "repeat"))
        self.assertFalse(hit(312, 4, 107, "fill"))
        self.assertFalse(hit(312, 4, 107, "repeat", bank=2))
        self.assertEqual(EXPOSURES["TWP", 312],
                         {((2, j), t) for j in (2, 3, 7, 8, 12, 13) for t in (107, 108)})

    def test_a_bend_does_not_disqualify_the_whole_track(self):
        for sign in (-1, 1):
            self.assertTrue(follows_side("outer", sign, (sign * 22, -13)))
            self.assertFalse(follows_side("outer", sign, (sign * 2, -24)))
            self.assertFalse(follows_side("outer", sign, (-sign * 22, -13)))
            self.assertTrue(follows_side("bottom", sign, (0, -24)))
        tails = json.loads((DOC / "wide-tails.json").read_text())["TWP312"]
        for seq in (4, 5):
            for track in (23, 26):
                kept = {t for b, j, k, first, last, *_ in tails if (b, j, k) == (3, seq, track)
                        for t in range(first, last + 1)}
                self.assertIn(43 if track == 23 else 6, kept)
                self.assertFalse(kept & {107, 108})


class Shade(unittest.TestCase):
    def test_copy_follows_destination_even_with_reversed_gradient(self):
        whole = (10, 20, 100, 100)
        for axis in (0, ALONGX):
            for direction in (0, REVERSE):
                q = np.zeros(3, SPRITE)
                q["b"] = 0x200 | axis | direction
                q["m"][:, 4:] = 40
                q["color"] = 120
                part_ramp(q, 0, whole, (35, 45, 25, 25))
                self.assertTrue((q["color"][0] == (100 if direction else 80)).all())
                self.assertTrue((q["m"][0, 4:] == (102 if direction else 96)).all())
                part_ramp(q, 1, whole, (110, 120, 20, 20))
                self.assertFalse(int(q["b"][1]) & MODE)
                self.assertTrue((q["color"][1] == (40 if direction else 120)).all())
                with self.assertRaisesRegex(ValueError, "split"):
                    part_ramp(q, 2, whole, (100, 110, 25, 25))
