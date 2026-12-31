"""Evidence must account for every queued primitive across both apertures."""
import unittest
from types import SimpleNamespace

from baked_pose_packets import picture_handoff


class RecycledScenePictures(unittest.TestCase):
    def setUp(self):
        self.poses = ["pose,512,900,2,256,8,0,0,0,3,19", "pose,1024,940,2,512,8,0,0,0,3,19",
                      "pose,1536,980,2,512,8,0,0,0,3,19"]
        header = "parent,1024,256,1010,128,0,0,0,129,0,0"
        self.draws = ["draw,7,1424,8,1056,16,64,1024,1010", header,
                      "draw,8,1936,8,1568,64,96,1024,1010",
                      "parent,1536,1024,1060,2,0,0,0,129,0,0", header]
        self.actor = SimpleNamespace(node=1024, tag=1010, kind=128, parts=2, mode=3,
                                     pixels=SimpleNamespace(edges=50, middle=0))
        self.args = dict(clock=(4, 3, 19), following=(4, 4, 0),
                         before={1: (900, 2, 0), 2: (940, 2, 1), 3: (980, 2, 1)},
                         after={2: (1010, 128, 0), 3: (1060, 2, 2)}, actor=self.actor)

    def resolve(self):
        return picture_handoff(self.poses + self.draws, self.poses, **self.args)

    def test_distinct_camera_siblings_under_one_new_header(self):
        result = self.resolve()
        self.assertEqual([p["packet"] for p in result["packets"]], [7, 8])
        self.assertEqual([[k[1] for k in p["path"]] for p in result["packets"]], [[940, 900], [980, 900]])

    def test_only_one_primitive(self):
        self.actor.parts = 1
        self.draws = self.draws[:2]
        self.assertEqual(self.resolve()["packet"], 7)

    def test_partial_packet(self):
        self.draws = self.draws[:2]
        with self.assertRaises(ValueError):
            self.resolve()

    def test_different_current_owner(self):
        self.draws[-1] = self.draws[-1].replace("1010", "1200")
        with self.assertRaises(ValueError):
            self.resolve()

    def test_non_picture_in_source(self):
        self.args["before"][3] = (980, 128, 1)
        with self.assertRaises(ValueError):
            self.resolve()

    def test_missing_pose(self):
        self.poses.pop()
        with self.assertRaises(ValueError):
            self.resolve()

    def test_bad_current_link(self):
        self.draws[3] = self.draws[3].replace(",1024,", ",1000,")
        with self.assertRaises(ValueError):
            self.resolve()

    def test_duplicate_packet(self):
        self.draws[2] = self.draws[2].replace("draw,8", "draw,7")
        with self.assertRaises(ValueError):
            self.resolve()

    def test_middle_or_plain_visible(self):
        self.actor.pixels.middle = 1
        with self.assertRaises(ValueError):
            self.resolve()
        self.actor.pixels.middle = 0
        with self.assertRaises(ValueError):
            picture_handoff(self.poses + self.draws, self.poses + self.draws[:2], **self.args)

    def test_child_ticked(self):
        self.poses.append("child,1536,1060,2,0,0,0,1,2")
        with self.assertRaises(ValueError):
            self.resolve()

    def test_not_a_cut(self):
        self.args["following"] = (4, 3, 20)
        with self.assertRaises(ValueError):
            self.resolve()

    def test_only_child_draws(self):
        self.actor.parts = 1
        self.draws = self.draws[2:]
        self.assertEqual(self.resolve()["packets"][0]["path"][0][1], 980)

    def test_new_header_is_a_ground_track(self):
        self.draws[3] = self.draws[3].replace("1060,2,", "1060,130,")
        with self.assertRaises(ValueError):
            self.resolve()
        self.args["after"][3] = (1060, 130, 2)
        self.assertEqual(self.resolve()["packets"][1]["path"][0][2], 2)

    def test_conflicting_incoming_parent(self):
        self.args["after"][3] = (1060, 2, 1)
        with self.assertRaises(ValueError):
            self.resolve()

    def test_parent_index_distinguishes_shared_bytecode(self):
        self.args["before"][4] = (900, 2, 0)
        proof = self.resolve()
        self.assertEqual([d["path"][-1][3] for d in proof["packets"]], [1, 1])

    def test_shared_leaf_is_not_evidence(self):
        self.args["before"][4] = (940, 2, 1)
        with self.assertRaises(ValueError):
            self.resolve()

    def test_wrong_parent_not_excused_by_shared_bytecode(self):
        self.args["before"][4] = (900, 2, 0)
        self.args["before"][3] = (980, 2, 2)
        with self.assertRaises(ValueError):
            self.resolve()
