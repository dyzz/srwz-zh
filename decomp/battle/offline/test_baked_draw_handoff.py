"""A zero for the old actor is insufficient to prove an empty margin."""
import unittest
from io import StringIO

from baked_draw_handoff import handoff, read_owners, replace_once


class OwnershipTest(unittest.TestCase):
    clocks = {10: (6, 2, 42), 11: (6, 2, 43)}
    event = dict(end=10, group=6, camera=2, tag=110, node=220, side="left")
    # One mounted actor, then a native draw under the same root.
    samples = """10,1,110,220,330,500,515
10,0,1,41
10,0,0,14359
10,560,0,14400
11,1,-1,0,330,500,515
11,0,1,59
11,0,0,14341
11,560,0,14400
"""

    def observe(self, text=None, event=None, clocks=None):
        frames = read_owners(StringIO(text or self.samples), [10, 11])
        return handoff(event or self.event, clocks or self.clocks, frames)

    def test_duplicate_submission_can_not_double_count(self):
        result = self.observe("10,1,110,220,330,500,515\n" + self.samples)
        self.assertTrue(result["possible_handoff"] and result["needs_review"])
        before, after = result["boundary"]
        self.assertEqual((before["mount"], after["other_draw"]), (41, 59))

    def test_texture_or_parent_alone_does_not_link(self):
        for patch in ["331,500,515", "330,501,515", "330,500,516", "-1,500,515"]:
            with self.subTest(patch=patch):
                self.assertFalse(self.observe(self.samples.replace(
                    "-1,0,330,500,515", "-1,0," + patch))["possible_handoff"])

    def test_another_instance_is_not_a_sprite_transfer(self):
        for owner in ("110,221", "111,220", "110,220"):
            with self.subTest(owner=owner):
                self.assertFalse(self.observe(self.samples.replace(
                    "11,1,-1,0", "11,1," + owner))["possible_handoff"])

    def test_ignore_other_edge_and_other_node(self):
        for values in [dict(side="right"), dict(node=221), dict(tag=111)]:
            with self.subTest(values=values):
                self.assertFalse(self.observe(event=self.event | values)["possible_handoff"])

    def test_shared_sprites_already_contributing_require_review(self):
        text = self.samples.replace("10,0,0,14359",
                                    "10,2,-1,0,330,500,515\n10,0,2,12\n10,0,0,14347")
        result = self.observe(text)
        self.assertTrue(result["needs_review"])
        self.assertFalse(result["possible_handoff"])
        self.assertEqual(result["boundary"][0]["other_draw"], 12)

    def test_camera_change_or_rewind_is_not_continuous(self):
        for after in [(7, 2, 43), (6, 3, 43), (6, 2, 41)]:
            with self.assertRaises(ValueError):
                self.observe(clocks=self.clocks | {11: after})
        self.assertTrue(self.observe(clocks=self.clocks | {11: (6, 2, 42)})["possible_handoff"])

    def test_missing_ambiguous_or_malformed_coverage_rejected(self):
        for text in [self.samples.split("11,", 1)[0], self.samples.replace("14341", "14000"),
                     self.samples.replace("11,0,1,59", "11,0,2,59"),
                     self.samples + "11,1,-1,0,330,501,515\n",
                     self.samples + "10,0,1,41\n", self.samples + "10,27,1,2\n",
                     self.samples + "12,0,1,1\n", self.samples + "1,2\n"]:
            with self.assertRaises(ValueError):
                self.observe(text)

    def test_source_layout_must_match_exactly_once(self):
        self.assertEqual(replace_once("foo", "foo", "bar"), "bar")
        for text in ["", "foo foo"]:
            with self.assertRaises(ValueError):
                replace_once(text, "foo", "bar")


if __name__ == "__main__":
    unittest.main()
