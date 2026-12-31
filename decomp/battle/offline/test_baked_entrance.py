import gzip
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from baked_detached import Pixels
from baked_entrance import cached, describe, for_review
from baked_entrance_review import control, review_events, select
from baked_reentry import Presence, intervals
from baked_review import digest


class EntranceTests(unittest.TestCase):
    def trace(self, states, *, pause=False, cut=-1, jump=-1, tag=-1):
        points, clocks = {}, {}
        for i, value in enumerate(states):
            f = i + 1 + int(0 <= jump <= i)
            mode, pixels = {
                ".": (0, Pixels(0, 0, 0, 0)),
                "?": (1, Pixels(0, 0, 0, 0)),
                "C": (2, Pixels(0, 0, 10, 48)),
                "E": (3, Pixels(0, 400, 0, 56)),
                "L": (3, Pixels(120, 0, 0, 22)),
                "o": (3, Pixels(0, 0, 0, 0)),
            }[value]
            p = Presence(f, 8000 + int(0 <= tag <= i), 9, 128, 0, 0, 0,
                         480 if pause else 480 - 10 * i, 0, 1, mode, pixels)
            points[f, p.identity()] = p
            clocks[f] = 1, 2 + int(0 <= cut <= i), 5 if pause else i // 2
        return points, clocks

    def test_first_cut_wait_and_entry(self):
        data = self.trace("E" * 121 + "C", pause=True)
        self.assertFalse(list(intervals(*data)))
        event, = describe(*data)
        self.assertEqual((event["event"], event["before"], event["after"]), ("entry", "start", "inside"))
        self.assertEqual((event["frozen"], event["stopped"], event["fields"]), (121, 121, 121))

    def test_only_one_field_before_vanishing(self):
        event, = describe(*self.trace("EoC"))
        self.assertEqual((event["event"], event["fields"]), ("vanish", 1))

    def test_nonzero_center_and_later_exit(self):
        entry, exit_ = describe(*self.trace(".LLCEE."))
        self.assertEqual((entry["event"], entry["side"], entry["stopped"]), ("entry", "left", 1))
        self.assertEqual((exit_["event"], exit_["side"]), ("exit", "right"))

    def test_flash_and_peak(self):
        event, = describe(*self.trace(".LEEo"))
        self.assertEqual((event["start"], event["peak"], event["stop"]), (2, 3, 4))
        self.assertEqual(event["event"], "flash")

    def test_76_two_pixels_on_the_left_do_not_hide_the_right(self):
        points, clocks = self.trace("E", cut=1)
        key, = points
        points[key] = replace(points[key], pixels=Pixels(2, 2778, 0, 158))
        event, = describe(points, clocks)
        self.assertEqual((event["side"], event["area"]), ("right", 2780))
        self.assertEqual((event["left"], event["right"]), (2, 2778))
        self.assertEqual([(m["side"], m["area"]) for m in event["sides"]],
                         [("left", 2), ("right", 2778)])

    def test_side_disappears_and_returns_while_other_side_stays(self):
        points, clocks = self.trace("EEE", pause=True)
        for k in points:
            if k[0] != 2:
                points[k] = replace(points[k], pixels=Pixels(80, 400, 0, 56))
        event, = describe(points, clocks)
        self.assertEqual([(m["side"], m["start"], m["stop"]) for m in event["sides"]],
                         [("left", 1, 1), ("left", 3, 3), ("right", 1, 3)])
        self.assertEqual((event["fields"], event["frozen"]), (3, 3))
        plain, _ = self.trace(".?C")
        self.assertEqual([control(event | m, plain)["added"] for m in event["sides"]], [1, 0, 1])
        self.assertEqual(control(event, plain), {"added": 1, "present": 1, "unknown": 1})

    def test_different_side_peaks_survive_a_continuous_event(self):
        event, = describe(*self.trace("LLEE"))
        self.assertEqual(event["side"], "right")
        self.assertEqual([(m["first"], m["last"], m["peak"], m["fields"]) for m in event["sides"]],
                         [(0, 0, 1, 2), (1, 1, 3, 2)])

    def test_balanced_cut_keeps_two_sides_and_two_clock_ranges(self):
        points, clocks = self.trace("EEE", cut=2)
        for k in points:
            points[k] = replace(points[k], pixels=Pixels(2, 2, 0, 100))
        a, b = describe(points, clocks)
        self.assertEqual(a["side"], "left")
        self.assertEqual([m["fields"] for m in a["sides"]], [2, 2])
        self.assertEqual([m["fields"] for m in b["sides"]], [1, 1])

    def test_dim_opening_fragment_still_goes_to_review(self):
        points, clocks = self.trace("L.")
        key = next(iter(points))
        points[key] = replace(points[key], pixels=Pixels(1, 0, 0, 1))
        event, = for_review(points, clocks)
        self.assertEqual(event["review"], "opening_fragment")

    def test_fragment_at_cut_keeps_its_own_clock(self):
        e, = for_review(*self.trace("CLE.", cut=1))
        self.assertEqual((e["before"], e["review"], len(e["sides"])),
                         ("cut", "opening_fragment", 2))
        e, = for_review(*self.trace("?L."))
        self.assertEqual(e["review"], "")

    def test_wipe_881_visible_immediately_or_after_blank_864(self):
        sp, = review_events(*self.trace("LLLLLL."))
        self.assertEqual((sp["fields"], sp["review"]), (6, "opening_fragment"))
        for side in ("L", "E"):
            points, clocks = self.trace("." + side * 4 + ".")
            clocks = {i: (g, s, i // 2) for i, (g, s, _) in clocks.items()}
            hit, = review_events(points, clocks)
            self.assertEqual((hit["fields"], hit["first"], hit["last"], hit["review"]),
                             (4, 1, 2, "opening_after_blank"))

    def test_blank_requires_continuous_same_actor_from_clock_zero(self):
        for seq in ("C..L.", "?..L.", ".........L."):
            hit, = review_events(*self.trace(seq))
            self.assertEqual(hit["review"], "")
        for gap in ("jump", "tag", "cut"):
            hit, = review_events(*self.trace("...E.", **{gap: 2}))
            self.assertEqual(hit["review"], "")

    def test_prior_visit_and_normal_entrance_are_not_opening_flashes(self):
        first, second = review_events(*self.trace(".L.E."))
        self.assertEqual((first["review"], second["review"]), ("opening_after_blank", ""))
        moving, = review_events(*self.trace("..EEC"))
        self.assertEqual((moving["event"], moving["review"]), ("entry", ""))

    def test_review_filter_preserves_unfiltered_events_and_later_entry(self):
        hits = list(review_events(*self.trace(".LL..LCC")))
        first, later = select(hits)
        self.assertEqual(select(hits, reviews=["opening_after_blank"]), [first])
        self.assertEqual(select(hits, reviews=["return_after_flash"]), [later])
        self.assertEqual(select(hits, reviews=["opening_after_blank", "return_after_flash"]), hits)
        self.assertEqual(select(hits, reviews=["opening_fragment"]), [])
        self.assertEqual(select(hits, reviews=["opening_after_blank"], kinds=["entry"]), [])
        self.assertEqual(select(hits, kinds=["entry"]), [later])

    def test_opening_filter_keeps_a_single_dim_pixel_and_avoids_normal_entries(self):
        points, clocks = self.trace("L.")
        key = next(iter(points))
        points[key] = replace(points[key], pixels=Pixels(1, 0, 0, 1))
        hits = list(review_events(points, clocks))
        opening = ["opening_fragment", "opening_after_blank"]
        self.assertEqual(len(select(hits, reviews=opening)), 1)
        self.assertEqual(select(hits, reviews=opening, min_fields=2), [])
        self.assertEqual(select(hits, reviews=opening, min_pixels=2), [])
        self.assertEqual(select(review_events(*self.trace("..EEC")), reviews=opening), [])

    def test_fast_return_after_isolated_visit(self):
        a, b = for_review(*self.trace(".LL..LCC"))
        self.assertEqual((a["event"], b["event"], b["review"]),
                         ("flash", "entry", "return_after_flash"))
        a, b = for_review(*self.trace("LE..EEC"))
        self.assertEqual((a["review"], b["review"]), ("opening_fragment", "return_after_flash"))

    def test_unknown_or_other_wing_does_not_join_an_entrance(self):
        for s in (".L.?.LC", ".L.C.LC", ".L..EC", ".L" + "." * 13 + "LC"):
            a, b = for_review(*self.trace(s))
            self.assertEqual(b["review"], "")

    def test_return_cannot_cross_a_cut_missing_field_or_reused_node(self):
        for k in ("cut", "jump", "tag"):
            a, b = for_review(*self.trace(".LL..LC", **{k: 4}))
            self.assertEqual(b["review"], "")
        pts, clocks = self.trace(".LL..LC")
        clocks[5] = (1, 2, 0)
        a, b = for_review(pts, clocks)
        self.assertEqual(b["review"], "")

    def test_unknown_is_neither_presence_nor_absence(self):
        event, = describe(*self.trace("?E?"))
        self.assertEqual((event["before"], event["after"], event["event"]), ("unknown", "unknown", "margin"))

    def test_no_witness_across_cut_gap_or_reused_tag(self):
        for kw in ("cut", "jump", "tag"):
            a, b = describe(*self.trace("oEEEo", **{kw: 2}))
            self.assertNotIn("flash", (a["event"], b["event"]))
            self.assertEqual((a["fields"], b["fields"]), (1, 2))

    def test_restarted_clock_breaks_run(self):
        points, clocks = self.trace("EEEE")
        clocks[4] = (1, 2, 0)
        a, b = describe(points, clocks)
        self.assertEqual((a["after"], b["before"]), ("cut", "cut"))

    def test_control_does_not_count_a_missing_instance_as_an_absence(self):
        event, = describe(*self.trace("EEEEEE"))
        points, _ = self.trace(".oC?EE", tag=5)
        self.assertEqual(control(event, points), {"added": 2, "present": 2, "unknown": 2})

    def test_exit_and_reentry_do_not_share_a_control(self):
        first, second = describe(*self.trace("CE..EE."))
        points, _ = self.trace("CE...?.")
        self.assertEqual(control(first, points), {"added": 0, "present": 1, "unknown": 0})
        self.assertEqual(control(second, points), {"added": 1, "present": 0, "unknown": 1})

    def test_seals_both_traces_and_frame_count(self):
        with TemporaryDirectory() as d:
            source = Path(d)
            row = dict(end=1, frames=2, artifacts={}, inputs=dict(format=23, edge_cache=True, ground=True))
            for key, text in [("roots", b"2,1,2,3,4,5,6,7,8\n"),
                              ("bodies", b"2,120,9,128,0,0,0,430,8,1,3,120,0,0,22\nend,2,1\n")]:
                raw = gzip.compress(text)
                name = key + ".csv.gz"
                (source / name).write_bytes(raw)
                row["artifacts"][name] = digest(raw)
            event, = describe(*cached(source, row))
            self.assertEqual(event["fields"], 1)
            with self.assertRaisesRegex(ValueError, "incomplete presence"):
                cached(source, dict(row, frames=3))
            for key in row["artifacts"]:
                bad = dict(row["artifacts"])
                bad[key] = "0" * 64
                with self.assertRaisesRegex(ValueError, "changed"):
                    cached(source, dict(row, artifacts=bad))
