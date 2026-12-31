import unittest
from baked_camera_scope import require_scope


class CameraScope(unittest.TestCase):
    def test_first_scene_rewritten_by_fallback(self):
        expected = {(2, j) for j in range(5, 9)}
        before = {(2, j): j for j in range(9)}
        after = {k: (v + 10 if k in expected else v) for k, v in before.items()}
        self.assertEqual(require_scope(before, after, expected), sorted(expected))
        after[2, 0] = 12
        with self.assertRaisesRegex(ValueError, "unexpected.*2, 0"):
            require_scope(before, after, expected)

    def test_track_omission_is_not_silenced(self):
        with self.assertRaisesRegex(ValueError, "missing.*2, 7"):
            require_scope({(2, 7): 3}, {(2, 7): 3}, [(2, 7)])
        with self.assertRaises(ValueError):
            require_scope({(2, 7): 3}, {(3, 7): 3}, [(2, 7)])
        with self.assertRaises(ValueError):
            require_scope({}, {}, [])
