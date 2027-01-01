"""Map-effect captions are centred by the width the game really draws."""

import unittest

from tools.event_subtitles import caption
from tools.srwz.proportional_metrics import CJK_NATIVE
from tools.srwz.proportional_scene_dispatch import SCENES


class CaptionTests(unittest.TestCase):
    def test_cells_are_scenes_with_narrow_latin(self):
        for edition, name in caption.SCENE.items():
            self.assertIn(name, SCENES[edition])
            self.assertEqual(CJK_NATIVE[name], caption.CELL[edition])

    def test_latin_is_measured_narrow(self):
        codes = {c: 0x889F for c in "Pilder On!出击"}
        for edition, (w, h) in caption.CELL.items():
            latin = caption.width("Pilder On!", edition)
            self.assertLess(latin, 10 * w // 2)
            self.assertEqual(caption.width("出击", edition), 2 * w)
            data, x = caption.line("Pilder On!", codes, edition)
            self.assertEqual(data[:6], bytes([0x32, w, 0x33, h, 0x34, w]))
            self.assertEqual(x, -(latin // 2))

    def test_line_wider_than_the_screen_is_rejected(self):
        with self.assertRaises(ValueError):
            caption.line("出" * 27, {"出": 0x889F}, "original")


if __name__ == "__main__":
    unittest.main()
