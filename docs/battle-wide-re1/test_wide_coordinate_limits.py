"""The GS wraps each vertex independently even for a fully offscreen shadow."""
import unittest

from push_wide_shadows import free_shadow_push


class ShadowLimits(unittest.TestCase):
    def test_unchanged_near_crossing(self):
        for side in (-1, 1):
            self.assertEqual(free_shadow_push(side * 340, 1, 2, 6), side * 60)
            self.assertEqual(free_shadow_push(side * 319, 1, 2, 6), 0)
            self.assertEqual(free_shadow_push(side * 1000, 1, 2, 0), 0)

    def test_accelerated_mark_cannot_wrap(self):
        # TWP 23 and 469 each have a run that leaves a whole shadow
        # across the image if accelerated throughout the camera move.
        for x, scale, zoom in [(630, 2, 1), (1056, 2, 1), (752, .52, 2), (1074, 1, 2)]:
            for side in (-1, 1):
                move = free_shadow_push(side * x, scale, zoom, 6)
                self.assertGreater(move * side, 0)
                middle = x + abs(move) * zoom
                self.assertLessEqual(middle + 125 * scale * zoom, 2016)
                self.assertGreater(middle - 125 * scale * zoom, 1280 / 3)

    def test_original_outside_the_range(self):
        self.assertEqual(free_shadow_push(-2000, 1, 2, 6), 0)
        self.assertEqual(free_shadow_push(900, -4, 3, 6), 0)
        self.assertEqual(free_shadow_push(800, -1, 2, 4), free_shadow_push(800, 1, 2, 4))
