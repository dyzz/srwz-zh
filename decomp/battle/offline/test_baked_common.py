"""TRICMN 2 has different raw and baked track ordinals, plus long voice waits."""
import unittest

from baked_actors import result
from baked_common import fields, locate, stage
from baked_mounts import Pose
from wide_mount_holds import COMMON_HOLDS


class CommonWait(unittest.TestCase):
    def setUp(self):
        self.hold = next(h for h in COMMON_HOLDS if h.sequence == 12)
        self.original = [(4, 47948, 129), (5, 48172, 129), (6, 48480, 129)]
        self.baked = [(6, 54272, 129), (7, 54628, 129), (8, 55452, 129)]
        self.tags = [3028448 + p for _, p, _ in self.baked]
        self.poses = {(15, 12, i + 10, tag, 129): [] for i, tag in enumerate(self.tags)}
        self.key = next(iter(self.poses))
        times = [154] * 191 + [155, 156, 157]
        self.poses[self.key] = [Pose(f, t, 536, -50, 1.07) for f, t in enumerate(times, 623)]
        self.roots = b"".join(f"{f},15,12,{t},-1,-1,0,0,0\n".encode() for f, t in enumerate(times, 623))

    def test_select_stage_from_disc_request(self):
        self.assertIsNone(stage(b"offline estimated loads v5\n"))
        self.assertEqual(stage(b"triple 128 488928\n"), 488928)
        with self.assertRaises(ValueError):
            stage(b"triple 128 488928\ntriple 180 559904\n")

    def test_shifted_baked_headers_do_not_change_actor(self):
        item = locate(self.hold, self.original, self.baked, self.poses)
        self.assertEqual((item.track, item.tag), (4, self.tags[0]))
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            locate(self.hold, self.original, [*self.baked[:2], (8, 55456, 129)], self.poses)
        with self.assertRaisesRegex(ValueError, "missing"):
            locate(self.hold, self.original, self.baked, {self.key: []})

    def test_a_single_spark_during_speech_is_a_failure(self):
        item = locate(self.hold, self.original, self.baked, self.poses)
        requested = fields(item, self.roots, self.poses)
        self.assertEqual(len(requested), 194)
        obs = {(f, n, item.tag, item.kind): dict(tested=True, left=0, right=int(f == 813))
               for f, n, _ in requested}
        score = result(item, requested, obs)
        self.assertEqual((score["visible"], score["field"], score["pixels"]), (1, 813, 1))
        del obs[813, 10, item.tag, item.kind]
        self.assertEqual(result(item, requested, obs)["missing"], 1)

    def test_no_credit_for_omitted_or_multiply_assigned_fields(self):
        item = locate(self.hold, self.original, self.baked, self.poses)
        with self.assertRaisesRegex(ValueError, "unreached"):
            fields(item, self.roots[:-len(self.roots.splitlines()[-1])-1], self.poses)
        p = self.poses[self.key].pop()
        with self.assertRaisesRegex(ValueError, "unmeasured"):
            fields(item, self.roots, self.poses)
        self.poses[self.key].extend([p, p])
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            fields(item, self.roots, self.poses)


if __name__ == "__main__":
    unittest.main()
