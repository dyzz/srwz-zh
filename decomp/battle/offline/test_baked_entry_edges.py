"""Synthetic geometries for interrupted entrances with a flash before the last jump."""
from dataclasses import asdict, replace
from types import SimpleNamespace
import unittest

from baked_detached import Pixels
from baked_entry_edges import abrupt, transfers
from baked_entry_plan import Sample
from baked_entry_solve import planned_changes
from baked_entry_trial import apply, certify, edits
from baked_interrupted_entry import turns
from baked_reentry import Presence


def interrupted(side=-1):
    series = []
    for t in range(13):
        for i in (0, 1):
            flash = t == 4 and i == 1
            centre = t == 12
            x = 25 if centre else side*(530-6*t)
            wide = 18000 if centre else 2400 if 6 <= t <= 11 else int(flash)
            plain = 24000 if centre else 380 if 8 <= t <= 11 else 0
            series.append(Sample(1+2*t+i, t, x, wide, plain, wide if side < 0 and not centre else 0,
                                 wide if side > 0 and not centre else 0, 150 if wide else 0))
    return series


def visits(series, **kwargs):
    points = [Presence(s.field, 40, 1001, 128, 1, 0, 4, s.x, 90, 8, 3 if s.wide else 0,
                       Pixels(s.left, s.right, s.wide-s.left-s.right, s.power)) for s in series]
    clocks = {s.field: (1, 7, s.clock) for s in series}
    return list(transfers(points, clocks, **kwargs)), list(turns(points, clocks, **kwargs))


class BriefEntryTests(unittest.TestCase):
    def test_one_field_flash_is_part_of_the_wait(self):
        for side in (-1, 1):
            seq = interrupted(side)
            extra, old = visits(seq)
            self.assertEqual(old, [])
            self.assertEqual(len(extra), 1)
            self.assertEqual((extra[0]["reason"], extra[0]["empty_before"]), ("gap", 2))
            w = abrupt(seq, 6, 11)
            self.assertEqual((w.side, w.first, w.last, w.release), (side, 4, 11, 12))
            self.assertEqual((w.visible, w.strong, w.episodes), (13, 12, ((4, 4), (6, 11))))

    def test_original_search_is_a_control(self):
        seq = interrupted()
        seq[9] = replace(seq[9], wide=0, left=0, power=0)
        extra, old = visits(seq)
        self.assertEqual(len(extra), 1)
        self.assertEqual(extra[0].pop("reason"), "known")
        self.assertEqual(extra, old)
        self.assertIsNone(abrupt(seq, 6, 11))

    def test_protect_first_shot_and_brief_handoff(self):
        seq = interrupted()[12:]
        self.assertEqual(visits(seq)[0][0]["reason"], "start")
        self.assertIsNone(abrupt(seq, 6, 11))
        self.assertEqual(visits(interrupted()[:8]+interrupted()[22:])[0][0]["reason"], "start")
        seq = interrupted()
        self.assertEqual(visits(seq[20:22]+[replace(s, wide=0, left=0, power=0)
                                               for s in seq[22:23]]+seq[23:])[0][0]["reason"], "brief")

    def test_no_inferred_pause_at_a_truncation(self):
        self.assertIsNone(abrupt(interrupted()[4:], 6, 11))

    def test_opposite_sides_are_not_one_episode(self):
        seq = interrupted()
        seq[9] = replace(seq[9], right=1, left=0)
        self.assertIsNone(abrupt(seq, 6, 11))

    def test_never_erase_a_recognizable_original(self):
        seq = interrupted()
        seq[15] = replace(seq[15], plain=1400)
        self.assertIsNone(abrupt(seq, 6, 11))

    def test_do_not_join_a_small_pan(self):
        seq = interrupted()
        seq[-2:] = [replace(s, x=-260) for s in seq[-2:]]
        self.assertIsNone(abrupt(seq, 6, 11))

    def test_require_observed_entry_in_both_formats(self):
        for field in ("wide", "plain"):
            seq = interrupted()
            seq[-2:] = [replace(s, **{field: 0}) for s in seq[-2:]]
            self.assertIsNone(abrupt(seq, 6, 11))

    def test_reject_missing_or_unmeasured_end(self):
        with self.assertRaises(ValueError):
            abrupt(interrupted()[:-2], 6, 11)
        with self.assertRaises(ValueError):
            abrupt(interrupted(), 6, 11, bridge=0)
        with self.assertRaises(ValueError):
            visits(interrupted(), minimum=0)


class FlashTrialTests(unittest.TestCase):
    def proposal(self):
        seq = interrupted()
        win = abrupt(seq, 6, 11)
        note = dict(window=asdict(win), actor=15, shadow=3, camera=7, role=1, member=0,
                    depth={4: 1, **{t: 121 for t in range(6, 12)}},
                    samples=[asdict(p) for p in seq])
        return dict(edition="best", n=60, key="input", owner="sp", number=70,
                    source="source", baked="old", report=[note])

    def test_trial_keeps_the_prior_ground_motion(self):
        record = self.proposal()
        plan = planned_changes([record], edge_visits=True)
        item, = plan
        self.assertIsNone(item["shadow"])
        self.assertEqual(item["verify_shadow"], 3)
        self.assertEqual(record["report"][0]["shadow"], 3)
        change, = edits(plan)
        self.assertEqual(set(change["add"]), {"unit-pushes-moving.csv"})
        for row in change["add"]["unit-pushes-moving.csv"]:
            self.assertEqual(row[:6], ["sp", 70, 7, 15, 1, 0])
        old = (15, 3, 5, 10, -60, -60)
        ground = {("TWP", 60): {(2, 7): [old]}}
        baker = SimpleNamespace(motion=ground, returning={}, pushes={})
        apply(baker, plan)
        self.assertEqual(baker.motion["TWP", 60][2, 7], [old])
        self.assertTrue(baker.returning["TWP", 60][2, 7])
        with self.assertRaisesRegex(ValueError, "actor overlap"):
            apply(baker, plan)

    def test_normal_trial_still_checks_prior_shadow_overlap(self):
        plan = planned_changes([self.proposal()])
        self.assertEqual(plan[0]["shadow"], 3)
        self.assertNotIn("verify_shadow", plan[0])
        ground = {("TWP", 60): {(2, 7): [(15, 3, 5, 10, -60, -60)]}}
        baker = SimpleNamespace(motion=ground, returning={}, pushes={})
        with self.assertRaisesRegex(ValueError, "shadow overlap"):
            apply(baker, plan)

    def test_detached_shadow_invalidates_body_only_trial(self):
        note, = self.proposal()["report"]
        cleared = [replace(p, wide=0, left=0, power=0) if 4 <= p.clock <= 11 else p
                   for p in interrupted()]
        self.assertEqual(certify(note, cleared, [])["visible"], 13)
        report = certify(note, cleared, [(17, 8, 1, "orphan")])
        self.assertEqual(report["orphan"], [(8, 17, 1, "orphan")])


if __name__ == "__main__":
    unittest.main()
