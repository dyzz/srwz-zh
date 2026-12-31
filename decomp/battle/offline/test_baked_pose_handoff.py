"""The queued sprite and the incoming actor can share an address."""
from types import SimpleNamespace
import unittest

from baked_pose_handoff import picture_handoff


class QueuedPicture(unittest.TestCase):
    def setUp(self):
        self.poses = ["pose,512,900,2,256,8,0,0,0,3,19", "pose,1024,940,2,512,8,0,0,0,3,19"]
        self.draw = ["draw,7,1424,8,1056,16,64,1024,1010", "parent,1024,256,1010,128,0,0,0,129,0,0"]
        self.args = dict(clock=(4, 3, 19), following=(4, 4, 0),
                         before={1: (900, 2, 0), 2: (940, 2, 1)}, after={2: (1010, 128, 0)},
                         actor=SimpleNamespace(kind=128, mode=3, parts=1, node=1024, tag=1010,
                                               pixels=SimpleNamespace(edges=101, middle=0)))

    def run_case(self, **kw):
        return picture_handoff(self.poses + self.draw, self.poses, **(self.args | kw))

    def test_reused_node_keeps_queue_time_picture(self):
        record = self.run_case()
        self.assertEqual([x[1] for x in record["path"]], [940, 900])
        self.assertEqual(record["incoming_tag"], 1010)

    def test_live_actor_is_never_reclassified(self):
        self.poses.append("child,1024,1010,128,0,0,0,19,1")
        with self.assertRaisesRegex(ValueError, "ticked"):
            self.run_case()

    def test_same_scene_or_late_clock(self):
        for following in [(4, 3, 20), (5, 4, 0), (4, 4, 1)]:
            with self.assertRaises(ValueError):
                self.run_case(following=following)

    def test_cannot_assume_new_owner_without_script(self):
        with self.assertRaises(ValueError):
            self.run_case(after={})

    def test_shared_actor_header(self):
        self.args["before"][3] = (1010, 128, 0)
        with self.assertRaisesRegex(ValueError, "shared"):
            self.run_case()

    def test_an_actor_parent_is_an_unresolved_case(self):
        self.poses[0] = self.poses[0].replace(",900,2,", ",900,128,")
        with self.assertRaisesRegex(ValueError, "picture pose"):
            self.run_case()

    def test_matching_pose_is_required_in_both_formats(self):
        with self.assertRaisesRegex(ValueError, "different poses"):
            picture_handoff(self.poses + self.draw, self.poses[:-1], **self.args)

    def test_ambiguous_node_does_not_pass(self):
        self.poses.append(self.poses[-1])
        with self.assertRaises(ValueError):
            self.run_case()

    def test_other_draw_or_unmeasured_field(self):
        self.draw[0] = self.draw[0].replace("1424,8,", "1424,2,")
        with self.assertRaises(ValueError):
            self.run_case()
        self.args["actor"].mode = 2
        with self.assertRaisesRegex(ValueError, "measured"):
            self.run_case()

    def test_bad_parent_link_or_truncated_data(self):
        self.args["before"][2] = (940, 2, 2)
        with self.assertRaises(ValueError):
            self.run_case()
        self.draw[1] = "parent,1024"
        with self.assertRaisesRegex(ValueError, "unexpected"):
            self.run_case()


if __name__ == "__main__":
    unittest.main()
