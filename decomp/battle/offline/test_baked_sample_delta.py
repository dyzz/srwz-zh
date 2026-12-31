"""State changes must never excuse a visible pixel on either replay."""
import unittest

import numpy as np

from baked_sample_delta import compare, hashes, resolve


class DisplayDelta(unittest.TestCase):
    def setUp(self):
        self.small = [np.zeros((112, 320, 4), np.uint8) for _ in range(2)]
        self.full = [np.zeros((448, 640, 4), np.uint8) for _ in range(2)]

    def play(self):
        return resolve(self.small, self.full, list(map(hashes, self.small)))

    def test_state_only_in_middle_of_visible_edge_change(self):
        self.small[1][82:90, 48:62, 3] = 128
        self.full[1][330:361, 97:124, 3] = 128
        self.small[1][0, 39, 1] = 1
        self.full[1][0, 79, 1] = 1
        r = self.play()
        self.assertEqual(r["sampled"]["middle"], dict(rgb=0, rgba=112, state_only=112))
        self.assertEqual(r["full"]["middle"]["state_only"], 837)
        self.assertEqual(r["verdict"], dict(left="visible", middle="state_only", right="identical"))

    def test_one_unsampled_pixel_is_visible(self):
        self.small[1][0, 40, 3] = 128
        self.full[1][0, 80, 2] = 1
        self.full[1][447, 559, 2] = 1
        self.full[1][447, 560, 3] = 1
        r = self.play()
        self.assertEqual(r["verdict"]["middle"], "visible")
        self.assertEqual(r["verdict"]["right"], "state_only")
        self.assertEqual(r["full"]["middle"]["rgb"], 2)

    def test_gallery_rgb_cannot_be_waived(self):
        self.small[1][111, 279] = [1, 0, 0, 128]
        r = self.play()
        self.assertEqual(r["verdict"]["middle"], "visible")
        self.assertEqual(r["sampled"]["middle"]["state_only"], 0)

    def test_mismatched_replay_rejected(self):
        saved = list(map(hashes, self.small))
        self.small[1][0, 280, 3] = 1
        with self.assertRaisesRegex(ValueError, "index"):
            resolve(self.small, self.full, saved)

    def test_require_native_geometry(self):
        with self.assertRaises(ValueError):
            compare(self.full[0], self.small[1])
        with self.assertRaises(ValueError):
            hashes(self.full[0][:, :, :3])
        with self.assertRaises(ValueError):
            hashes(self.full[0].astype(np.float32))
        with self.assertRaises(ValueError):
            resolve(self.small, self.small, list(map(hashes, self.small)))
