"""Prove that a wide-only wait and a moving entry stay distinct."""
from dataclasses import replace
import unittest

from baked_detached import Pixels
from baked_entrance import for_review
from baked_opponent_review import timeline, wide_only
from baked_reentry import Presence


class OpponentReviewTests(unittest.TestCase):
    def test_timeline_preserves_shot_and_repeated_fields(self):
        a, b = (13, 12, 85), (14, 12, 85)
        self.assertEqual(timeline({1: a, 2: a}), timeline({2: a, 1: a}))
        for other in ({1: a}, {1: a, 3: a}, {1: a, 2: b}, {1: a, 2: (13, 12, 86)}):
            self.assertNotEqual(timeline({1: a, 2: a}), timeline(other))

    def sample(self, mask, *, paused=False, both=False, speed=0):
        clocks, wide, plain = {}, {}, {}
        for f, state in enumerate("." + mask + "C"):
            clocks[f] = 13, 12, 85 if paused else 85 + (f - 1) // 2
            p = Presence(f, 9, 1, 128, 1, 0, 0, 470 - speed * f, 133, 1, 3,
                         Pixels(4 if both else 0, 130, 0, 210))
            inside = replace(p, mode=2, pixels=Pixels(0, 0, 10, 70))
            empty = replace(p, mode=0, pixels=Pixels(0, 0, 0, 0))
            index = f, p.identity()
            wide[index] = empty if not f else inside if f > len(mask) else p
            if state != "-":
                plain[index] = {"C": inside, ".": empty, "?": replace(empty, mode=1)}[state]
        event, = for_review(wide, clocks)
        return {s["side"]: list(wide_only(event, s, wide, clocks, plain)) for s in event["sides"]}

    def test_keep_the_wait_before_original_visibility(self):
        span, = self.sample("." * 118 + "CC")["right"]
        self.assertEqual((span["first"], span["last"], span["fields"]), (85, 143, 118))
        self.assertEqual((span["stopped"], span["frozen"], span["review"]), (118, 2, "hold"))
        self.assertFalse(self.sample("CC")["right"])

    def test_missing_unresolved_and_visible_fields_break_a_wait(self):
        for gap in ("-", "?", "C"):
            visits = self.sample("...." + gap + "....")["right"]
            self.assertEqual([(r["fields"], r["review"]) for r in visits], [(4, ""), (4, "")])

    def test_two_margins_do_not_share_a_peak(self):
        both = self.sample("......", both=True, paused=True)
        self.assertEqual([both[k][0]["area"] for k in ("left", "right")], [4, 130])
        self.assertEqual(both["right"][0]["review"], "dialogue")

    def test_moving_entry_stays_unflagged(self):
        movement, = self.sample("." * 48, speed=8)["right"]
        self.assertEqual((movement["stopped"], movement["review"]), (1, ""))
