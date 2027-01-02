"""The checker sees what is broken and is quiet about what is mended."""
import copy
import csv
from dataclasses import replace
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import json
import unittest
from unittest.mock import Mock, patch

import numpy as np

import bake_wide_pieces
from bake_wide_pieces import Baker
import check_wide_picture
import check_wide_pulses as pulses
import check_wide_reference as reference
import review_wide_pulses
import wide_rays
import check_wide_mounts
from scan_wide_leaps import exposed_tip, rim_step
import scan_wide_units
import scan_wide_waits
import script_assets
from script_assets import EDITION, JP, Archive, sp_numbers
from check_wide_picture import KNOWN, Checker, listed, verdict
from find_wide_gaps import Gaps, holes
from check_wide_parked import GROUND, H, W, torn
from scan_wide_waits import repeats
from probe_wide_check import probe
from wide_cases import CASES, LEAVE, SURE, VIEWS, Again, Case, Longer, each
from wide_player import BG, HALF169, archive, instances, shot, tops


class ShortEdges(unittest.TestCase):
    def test_reference_compares_both_wide_margins_without_track_ids(self):
        def quad(x, y=2, track=9, original=0):
            return [x, y, x + 16, y, x, y + 8, x + 16, y + 8, 1, track, original]

        rows = np.asarray([quad(320), quad(-368), quad(-368, track=2),
                           quad(-448), quad(432), quad(4), quad(338, y=112), quad(390, original=1)], "<f4")
        found = reference.outlines(rows)
        self.assertEqual(found, reference.outlines(rows[::-1]))
        self.assertEqual(sum(found.values()), 3)
        self.assertEqual(found[(560, 114, 572, 114, 560, 122, 572, 122)], 1)
        self.assertEqual(found[(44, 114, 56, 114, 44, 122, 56, 122)], 2)
        self.assertFalse(reference.outlines(rows[:0]))
        rows[0, 4] += 1
        self.assertNotEqual(found, reference.outlines(rows))

    def test_reviewed_triplets_include_camera_position_and_each_visit(self):
        cols = "camera previous clock next side x0 x1 y0 y1 pixels contrast background pose status example"
        values = "100/4/2 35 35 35 left 0 1 20 21 4 125 flat 42 changed 00000000000000000001"
        a = dict(zip(cols.split(), values.split()), archive="TWP", member="8")
        b = dict(a, pose="43")
        pulse = review_wide_pulses
        with patch.object(pulse, "sp_number", return_value=17):
            (_, _, count, digest), = pulse.changes([a, b])
            self.assertEqual(count, 2)
            known = {("TWP", 17, count, digest): "lightning"}
            self.assertFalse(list(pulse.unreviewed([b, a, dict(a, status="same", example="")], known)))
            for change in (dict(pose="42"), dict(camera="100/4/1"), dict(side="right"), dict(clock="36"),
                           dict(y0="19"), dict(example="00000000000000000002"), dict(status="background")):
                self.assertTrue(list(pulse.unreviewed([a, dict(b, **change)], known)), change)
            self.assertTrue(list(pulse.unreviewed([a, b, b], known)))
            self.assertTrue(list(pulse.unreviewed([a, b], {})))

    def test_invalid_triplet_review(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "reviews.csv"
            fields = "archive,sp,poses,digest,why\n"
            line = "TCI,122,1," + "a" * 64 + ",moving lines\n"
            path.write_text(fields + line)
            self.assertEqual(len(review_wide_pulses.reviews(path)), 1)
            for rows in (line + line, line.replace("moving lines", " "), line.replace("aa", "xx")):
                path.write_text(fields + rows)
                with self.assertRaises(ValueError):
                    review_wide_pulses.reviews(path)

    def test_pulse_recheck_on_each_side(self):
        # Distinguish a new flash from a change under all three poses.
        for side, x in (("left", 0), ("right", 638)):
            rgb = np.full((3, 224, 640, 3), 130, "u1")
            rgb[1, 20:22, x:x + 2] = 5
            current = list(map(review_wide_pulses.bands, rgb))
            row, = pulses.scan(((100, 4, 2), 35, p) for p in current)
            self.assertEqual(row[:5], ("100/4/2", 35, 35, 35, side))
            def status(before):
                return review_wide_pulses.compare(list(map(review_wide_pulses.bands, before)), current, row)[0]
            self.assertEqual(status(rgb), "same")
            self.assertEqual(status(rgb + 5), "background")
            rgb[1, 20:22, x:x + 2] = 130
            self.assertEqual(status(rgb), "changed")

    def test_raster_pulse_on_a_repeated_clock(self):
        blank = np.full((2, 224, 80, 3), 95, "u1")
        exposed = blank.copy()
        exposed[1, 152:154, :2] = 20
        camera = (2, 9)
        def survey(last, key=camera):
            return list(pulses.scan([(camera, 40, blank), (camera, 40, exposed), (key, 41, last)]))
        self.assertEqual(survey(blank), [("2/9", 40, 40, 41, "right", 638, 639, 152, 153, 4, 75, "flat")])
        self.assertFalse(survey(exposed))  # remains in the following pose
        self.assertFalse(survey(blank, (2, 10)))  # no comparisons across a cut
        exposed[1, 152:154, 2:62] = 20
        self.assertFalse(survey(blank))  # continues into a larger drawing
        exposed[:] = blank
        exposed[0, 2:5, :7] = 180
        self.assertEqual(survey(blank)[0][4:10], ("left", 0, 6, 2, 4, 21))

    def test_reference_compares_all_three_regions(self):
        a = np.zeros((224, 640, 3), dtype=np.uint8)
        b = a.copy()
        b[7, [79, 80, 559, 560], 0] = 250
        for old, new in ((a, b), (b, a)):
            self.assertEqual(reference.difference(old, new, 24), (4, 79, 560, 7, 7, 1, 2, 1))
            self.assertIsNone(reference.difference(old, new, 250))

    def test_reference_replays_unmodified_camera(self):
        players = [Mock(), Mock()]
        for player in players:
            player.frames.return_value = [((2, 9), 41, "frame")]
        image = np.zeros((224, 640, 3), dtype=np.uint8)
        with patch.object(reference, "shot", return_value=image) as draw:
            result = list(reference.samples(players, [Mock(), Mock()], 535, 0, standard=True))
        self.assertEqual(result, [((2, 9), 41, None)])
        self.assertEqual([call.args[1:] for call in draw.call_args_list], [("frame", 0, 320, 640)] * 2)

    def test_reference_separates_single_pulses_and_repeated_clocks(self):
        a, b = (2, 9), (2, 10)
        rows = [(a, 40, None), (a, 41, (10,)), (a, 42, None), (a, 43, (8,)),
                (a, 43, (11,)), (a, 45, (9,)), (b, 45, (4,))]
        self.assertEqual(list(reference.spans(rows)), [
            (a, 41, 41, 1, 41, 10), (a, 43, 43, 2, 43, 11),
            (a, 45, 45, 1, 45, 9), (b, 45, 45, 1, 45, 4)])

    def test_one_clock_rim(self):
        def path(*positions):
            return rim_step(*((x, 0, 40, abs(x)) for x in positions))

        self.assertTrue(path(444, 444, 417, 299))
        self.assertTrue(path(-444, -444, -417, -299))
        self.assertFalse(path(498, 444, 417, 299))  # already in flight
        self.assertFalse(path(444, 444, 417, 406))  # remains at the edge
        self.assertFalse(path(537, 537, 419, 131))  # fast streak across the margin
        blank = np.zeros((224, 640, 3), dtype=float)
        for left in (True, False):
            frame = blank.copy()
            edge = frame if left else frame[:, ::-1]
            edge[152:154, :2] = 128
            self.assertEqual(exposed_tip(frame, blank, blank, left), 4)
            frame.fill(0)
            edge[180:185, :2] = 128
            self.assertEqual(exposed_tip(frame, blank, blank, left), 10)
            self.assertFalse(exposed_tip(frame, frame, blank, left))
            self.assertFalse(exposed_tip(frame, blank, frame, left))
            rest = frame.copy()
            edge[180:185, 2:60] = 128
            self.assertFalse(exposed_tip(frame, frame - rest, blank, left))

    def test_pose_change_after_entry(self):
        scan = scan_wide_units

        def moving(first, second, *other):
            def frame(r):
                handle, t, x = r
                return [(handle, t, x)]
            with patch.object(scan, "units", return_value=[0]), patch.object(scan, "who", return_value=42), \
                    patch.object(scan, "node", side_effect=lambda f, _: [0] * 4 + [f[0][2], 0]):
                return scan.walks(frame(first), frame(second), [frame(a) for a in other], 42)

        # A pose switch one clock after entering. TWP 838 against TRB 331.
        run = (1, 0, 748), (1, 0, 715), (2, 0, 680), (2, 1, 637)
        self.assertTrue(moving(*run))
        self.assertFalse(moving(*run[:3]))
        self.assertFalse(moving(*run[:3], (2, 1, 680)))
        self.assertFalse(moving((0, 0, 748), *run[1:]))
        self.assertFalse(moving((1, 0, 715), *run[1:]))

    def test_parent_clock_can_repeat(self):
        rows = [(top, t, None, 0) for top, t in [(1, 4), (1, 4), (1, 4), (1, 5), (2, 5)]]
        self.assertEqual([at for at, _, _ in check_wide_picture.visits(rows)],
                         [(1, 4, 0), (1, 4, 1), (1, 4, 2), (1, 5, 0), (2, 5, 0)])

    def test_detail_at_the_edge(self):
        check = check_wide_picture
        source = np.zeros((23, 107, 3), "u1")
        source[7:11, :4] = np.array([30, 90, 165, 210])[:, None, None]
        held = source.copy()
        source[7:11, :3] = 255 - source[7:11, :3]
        self.assertEqual([x[0] for x in check.flattened(held, source)], ["left"])
        self.assertEqual([x[0] for x in check.flattened(held[:, ::-1], source[:, ::-1])], ["right"])
        self.assertFalse(list(check.flattened(source, source)))
        self.assertFalse(list(check.flattened(np.zeros_like(held), source)))
        self.assertEqual(check.portrait_span(VIEWS["centre"]), check.MIDDLE)
        self.assertLess(check.portrait_span(VIEWS["left"]).start, check.MIDDLE.start)
        self.assertGreater(check.portrait_span(VIEWS["right"]).stop, check.MIDDLE.stop)

    def test_held_columns(self):
        # A single recurring horizontal stretch should not give hundreds of warnings.
        hits = {((7, 0), "left"): [(3, 5, 75, -408), (5, 7, 77, -408), (8, 8, 105, -408)],
                ((7, 0), "right"): [(3, 5, 95, 408)]}
        self.assertEqual([(q[5], q[8:11]) for q in check_wide_picture.held_columns(hits)],
                         [("left", (5, 2, 7)), ("left", (8, 1, 8)), ("right", (3, 1, 5))])

    def test_edge_pulse(self):
        blank = np.zeros((23, 107, 3), "u1")
        before = check_wide_picture.margins(blank)
        block = blank.copy()
        block[:16, -9:, 0] = 202
        after = check_wide_picture.margins(block)
        different = check_wide_picture.pulses
        self.assertEqual(list(different((before, before), (after, before))), [("right", 144, 202, 392)])
        self.assertFalse(list(different((before, before), (after, after))))
        self.assertFalse(list(different((after, before), (after, before))))
        # A correctly widened red flash has a matching change in 4:3.
        inner = blank.copy()
        inner[:16, -16:-13, 0] = 202
        source = check_wide_picture.margins(inner)
        self.assertFalse(list(different((before, before), (after + source, source))))
        blue = source[:, :, :, ::-1]
        self.assertTrue(list(different((before, before), (after + blue, blue))))
        narrow = after.copy()
        narrow[:, 6:] = 0
        self.assertFalse(list(different((before, before), (narrow, before))))

    def test_persistent_exit(self):
        def stops(positions):
            return list(check_wide_mounts.parked([(4 * t, x) for t, x in enumerate(positions)]))

        self.assertEqual(len(stops([0] + [-576, -577] * 4 + [0])), 1)
        self.assertFalse(stops([0] + [-576] * 7 + [0]))
        self.assertFalse(stops([-576] * 12 + [0]))
        self.assertFalse(stops([0] + [480 + t * 30 for t in range(10)] + [0]))

    def test_cut_in_pieces(self):
        boxes = [(23, (0, 10, 17, 35)), (24, (0, 11, 31, 41)), (25, (0, 12, 0, 5))]
        self.assertEqual(list(check_wide_picture.remnants(boxes)), [23, 24])
        self.assertEqual(list(check_wide_picture.remnants(boxes[:1])), [])

    def test_moving_beam_does_not_leave_a_held_tip(self):
        q = np.zeros(8, check_wide_picture.SLIM)
        q["beam"] = 1
        q["x"] = np.arange(320, 416, 12)
        clocks = list(range(8))
        self.assertFalse(check_wide_picture.held_tip([(2 * t, q[t]) for t in clocks]))
        q["x"][1:6] = 382
        self.assertGreaterEqual(len(check_wide_picture.held_tip([(2 * t, q[t]) for t in clocks])), 5)

    def test_pulsing_beam_needs_a_cluster(self):
        q = np.zeros(4, check_wide_picture.SLIM)
        q["x"], q["beam"] = 354, 1
        clocks = [16, 18, 22, 26]
        self.assertEqual(len(check_wide_picture.held_tip(list(zip(clocks, q)))), 4)
        self.assertFalse(check_wide_picture.held_tip(list(zip([16, 20, 24, 28], q))))
        q["y"] = [0, 15, 30, 45]
        self.assertFalse(check_wide_picture.held_tip(list(zip(clocks, q))))
        q["beam"], q["links"] = 0, 1
        self.assertFalse(check_wide_picture.held_tip(list(zip(clocks, q))))

    def test_stencil_corner(self):
        edge = np.zeros(5, check_wide_picture.BREAK)
        edge["oblique"], edge["steps"], edge["both"] = -1, 15, 15
        edge["x"], edge["y"], edge["much"] = 345, -87, 138
        edge["y"][1] = 0
        edge["oblique"][2] = 0
        edge["other"][3] = 15
        edge["both"][4] = 4
        self.assertEqual(len(check_wide_picture.flash_edges(edge)), 1)

    def test_streak_geometry(self):
        starts = scan_wide_waits.streak_starts
        held = [(t, (-482, -325 + t % 4, 84, 110)) for t in range(7)]
        moved = (-415, -158, 84, 110)
        self.assertEqual(list(starts(held + [(7, moved)])), [(0, 6, "left", -482, -323)])
        down = [(t, (374, 451, 2 * t, 2 * t + 14)) for t in range(17)]
        self.assertEqual(list(starts(down + [(17, (180, 335, 32, 46))])), [(0, 16, "right", 374, 451)])
        self.assertFalse(list(starts(held[:-1] + [(6, moved)])))
        self.assertFalse(list(starts(held + [(8, moved)])))
        self.assertFalse(list(starts(held + [(7, (-515, -408, 84, 110))])))
        self.assertFalse(list(starts(held + [(7, moved)], -100)))
        self.assertFalse(list(starts([(t, (324 - 4 * t, 465, -84, -68)) for t in range(9)]
                                     + [(9, (122, 445, -84, -68))])))

    def test_short_arrival(self):
        arrival = check_wide_picture.short_arrival
        for box in [(141, 160, 18, 28), (0, 19, 0, 10)]:
            self.assertTrue(arrival((6, 144), box, "pops", "goes"))
            self.assertFalse(arrival((6, 144), box, "cut", "goes"))
            self.assertFalse(arrival((6, 144), box, "goes", "goes"))
            self.assertFalse(arrival((3, 144), box, "pops", "goes"))
            self.assertFalse(arrival((8, 144), box, "pops", "goes"))
        for box in [(143, 160, 9, 12), (146, 154, 6, 24), (139, 160, 15, 22)]:
            self.assertFalse(arrival((6, 144), box, "pops", "goes"))

    def test_repeating_effect(self):
        rows = {i: (0, 0, 0, 0, 0, 0, 1) for i in range(16)}

        def loop(times):
            frames = [(i, [(1, i), (2, t)]) for i, t in enumerate(times)]
            return repeats(frames, rows, 0, len(frames) - 1)

        self.assertTrue(loop(list(range(4)) * 4))
        self.assertFalse(loop(list(range(4)) * 2))
        self.assertFalse(loop([0] * 16))
        self.assertFalse(loop(list(range(8)) * 2))

    def test_chain_must_stay_visible(self):
        q = np.zeros(6, check_wide_picture.SLIM)
        q["links"] = 1
        q["x"] = [410, 364, 348, 356, 375, 412]
        seen = list(zip(range(18, 30, 2), q))
        visible = check_wide_picture.held_tip(seen)
        self.assertEqual([t for t, _ in visible], [20, 22, 24, 26])
        self.assertFalse(check_wide_picture.held_tip(seen[:3] + seen[4:]))
        q["links"] = 0
        self.assertFalse(check_wide_picture.held_tip(seen))

    def test_prefilter_does_not_consume_an_even_clock(self):
        # Same pose on an odd clock, then on a normal sample. Keep one
        # flash report either way and always record the regular edge.
        for screen, first in [(False, 1), (True, 2)]:
            with self.subTest(screen=screen), patch.object(check_wide_picture, "instances", return_value=()), \
                    patch.object(check_wide_picture, "flash_edges", side_effect=lambda rows: rows.copy()):
                player = Mock()
                player.c.frame_key.return_value = 7
                player.c.may_flash.return_value = False
                player.c.check_frame.return_value = 1
                player.frames.return_value = [((2, 0), t, (), check_wide_picture.ALL) for t in (1, 2, 3, 4)]
                flashes = []
                edges = Checker.breaks(player, None, flashes, screen=screen)
                self.assertEqual([t for _, t, _ in flashes], [first])
                self.assertEqual([t for group in edges.values() for _, t, _ in group], [2])

    def test_isolated_border(self):
        # A single 48-row high-contrast step can be visible for just two
        # video fields. A parallel step or an ordinary gradient is not enough.
        r = np.zeros(3, check_wide_picture.BREAK)
        r["up"], r["side"], r["right"] = 1, 4, 1
        r["rows"], r["steps"], r["both"], r["x"] = 176, 48, 48, 320
        r["other"], r["much"] = [20, 24, 0], [221, 221, 31]
        visible = check_wide_picture.flash_edges(r)
        self.assertEqual(len(visible), 1)
        row, = check_wide_picture.flash_reports([((2, 8), 259, visible[0])])
        self.assertEqual(row[5:], ("right", 2, 8, 259, 1, 48, 221, 320))

    def test_two_ends_belong_to_one_drawing(self):
        r = np.zeros(2, check_wide_picture.BREAK)
        r["part"], r["side"], r["right"] = 1, [0, 1], [0, 1]
        r["thin"], r["steps"], r["bulk"] = 1, [62, 72], 245
        r["score"], r["beside"] = 2200, 200
        r["track"] = [11, 12]
        self.assertEqual(len(check_wide_picture.flash_edges(r)), 0)
        r["track"] = 11
        self.assertEqual(len(check_wide_picture.flash_edges(r)), 2)


class Check(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.checker, cls.baker = Checker(cls.tmp.name), Baker(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def found(self, n, case=None, drawn=True):
        """{(kind, bank, sequence, margin): x} in TWP n, baked as listed or by
        this case, or without what is drawn by hand."""
        with patch.dict(CASES, {("TWP", n): case} if case else {}), patch.object(
                self.baker, "drawn", self.baker.drawn if drawn else {}):
            data = self.baker.bake("TWP", n)[0]
        return {(r[0], r[1], r[2], r[5]): r[-1] for r in self.checker.check("TWP", n, data)}

    def test_sliding_guns(self):
        # It stopped at the 4:3 border. Now its rear end is drawn: what ends
        # there is a plate of it, far out.
        for n in (713, 717):
            with self.subTest(n=n):
                with self.undrawn("TWP", n):
                    self.assertLess(self.found(n, Case(each(SURE, 2, 4, 67) | each(SURE, 2, 8, 69)))["end", 2, 8, "right"], 345)
                self.assertGreater(self.found(n)["end", 2, 8, "right"], 375)

    def test_unit_footprint_before_wrap(self):
        scan = scan_wide_units
        scan.start(scan.attackers(), self.tmp.name)
        lib = scan.library(83, 331)
        frame = next(f for t, f, _ in scan.B.play(lib, (2, 4)) if t == 72)
        root, parts = next((r, q) for r, q in scan.units(frame).items() if scan.who(frame, r)[:2] == (1, 6))
        real = scan.paint(frame, parts, scan.H)
        # A corner folds through the drawing range. The moving object
        # itself is well outside either border.
        self.assertGreater(np.count_nonzero(np.abs(real - BG) > 24), 100)
        self.assertEqual(scan.boxes(frame, {}, [1])[scan.who(frame, root)][2], 0)
        np.testing.assert_array_equal(scan.paint(frame, parts, scan.H), real)

    def test_diagonal_speed_lines(self):
        # A close-up at the right edge, then alternating diagonal layers.
        # The ground is uncovered even on clocks whose slope continues
        # through the 4:3 border. Test both scales on the complete shot.
        c = self.checker
        buf = np.zeros(1024, check_wide_picture.BREAK)
        missing = set(range(8, 18)) | {50, 52, 54, 56, 58}

        def inspect(case):
            with patch.dict(CASES, {("TWP", 82): case}):
                data, stats = self.baker.bake("TWP", 82)
            self.assertEqual(stats["too large"], 0)
            c.start("TWP")
            c.c.check_start()
            lib = c.library(data, list(archive("TWP").resources(82, data)))
            gaps, cuts, pictures = set(), set(), {}
            bare = {1: set(), 0.8: set()}
            for clock, frame, _ in c.play(lib, (2, 2)):
                count = c.c.check_frame(*instances(frame), check_wide_picture.ALL, check_wide_picture.LEAST,
                                        buf.ctypes.data, len(buf))
                rows = buf[:count]
                seen = rows[check_wide_picture.judge(rows) & (rows["right"] == 1)]
                if (seen["side"] == 7).any():
                    gaps.add(clock)
                if ((seen["side"] == 1) & (seen["part"] == 0) & (seen["x"] > 395)).any():
                    cuts.add(clock)
                pictures[clock, 0] = shot(c.sc, frame, 0, width=320, height=112)
                for scale in bare:
                    v = shot(c.sc, frame, 1, half=HALF169 / scale)
                    if (v[-48:, -116:] == BG).all(2).any():
                        bare[scale].add(clock)
                    if scale == 1:
                        pictures[clock, 1] = v
            return gaps, cuts, bare, pictures

        self.assertEqual(CASES["TWP", 82], CASES["TWP", 100])
        self.assertEqual(CASES["TWP", 82], CASES["TWP", 118])
        gaps, cuts, bare, before = inspect(Case())
        self.assertEqual(gaps, missing)
        self.assertTrue({4, 6} <= cuts)
        self.assertEqual(bare, {1: missing, 0.8: missing})
        gaps, cuts, bare, after = inspect(CASES["TWP", 82])
        self.assertFalse(gaps | cuts)
        self.assertEqual(bare, {1: set(), 0.8: set()})
        self.assertEqual({k for k in before if not np.array_equal(before[k], after[k])},
                         {(t, 1) for t in missing | set(range(8))})

    def test_translucent_trails(self):
        # The diagonal contour alone also matches missile trails and smoke.
        # The ground behind them must be allowed to show through.
        c = self.checker
        buf = np.zeros(1024, check_wide_picture.BREAK)
        for n, shots in ((267, [(1, 80), (9, 52)]), (703, [(10, 232)]), (953, [(4, 40)])):
            data, _ = self.baker.bake("TWP", n)
            c.start("TWP")
            c.c.check_start()
            lib = c.library(data, list(archive("TWP").resources(n, data)))
            for seq, clock in shots:
                with self.subTest(n=n, seq=seq, clock=clock):
                    frame = next(f for t, f, _ in c.play(lib, (2, seq)) if t == clock)
                    count = c.c.check_frame(*instances(frame), check_wide_picture.ALL, check_wide_picture.LEAST,
                                            buf.ctypes.data, len(buf))
                    self.assertFalse((buf["side"][:count] == 7).any())

    def test_lone_pictures_use_full_grid(self):
        """Full 160 by 56 raster reference. Margins alternate and the layer count shrinks."""
        import ctypes as ct
        from scan_wide_waits import LONE

        b = self.checker
        b.start("TWP")
        b.c.check_start()
        lib = b.library(*check_wide_picture.media("TWP", 513))
        p, i = ct.c_void_p, ct.c_int
        self.addCleanup(setattr, b.c.lone_pictures, "argtypes", b.c.lone_pictures.argtypes)
        b.c.lone_pictures.argtypes = [p, i, i, p, i]
        buf = np.empty(256, LONE)
        right = [(9, 0, 32, 154, 156, 5, 46), (10, 0, 63, 154, 157, 0, 46)]
        both = right + [(93, 36, 0, 12, 15, 0, 27), (98, 83, 0, 12, 16, 0, 28)]
        expected = {129: [], 130: right, 131: both, 211: []}
        frames = {t: f for t, f in b.timeline(lib).play(lib.seq(2, 1)) if t in expected}
        for t in (129, 130, 131, 130, 211, 131, 129):
            count = b.c.lone_pictures(*instances(frames[t]), 2, buf.ctypes.data, len(buf))
            self.assertEqual([(x[1], *x[4:10]) for x in buf[:count].tolist()], expected[t])

    def test_margin_sampling_uses_full_canvas_grid(self):
        checker = self.checker
        checker.start("TWP")
        checker.c.check_start()
        lib = checker.library(*check_wide_picture.media("TWP", 513))
        seen = []
        for t, frame in checker.timeline(lib).play(lib.seq(2, 1)):
            if t in (129, 130, 131, 211):
                view, all_cells = checker.cells(frame)
                for at in (None, view):
                    clipped, wings = checker.cells(frame, at, middle=False)
                    np.testing.assert_array_equal(clipped, view)
                    np.testing.assert_array_equal(check_wide_picture.margins(wings),
                                                  check_wide_picture.margins(all_cells))
                seen.append(t)
        self.assertEqual(seen, [129, 130, 131, 211])

    def test_lightning_column(self):
        def flashes(case):
            with patch.dict(CASES, {("TWP", 513): case}):
                data, stats = self.baker.bake("TWP", 513)
            self.assertEqual(stats["too large"], 0)
            c = self.checker
            c.start("TWP")
            c.c.check_start()
            lib = c.library(data, list(archive("TWP").resources(513, data)))
            sudden = []
            list(c.inside("TWP", 513, lib, sudden))
            return {(r[2], r[5], r[8]) for r in sudden}

        fixed = CASES["TWP", 513]
        previous = Case({k: v for k, v in fixed.tracks.items() if v == LEAVE})
        expected = {(i, "right", 130) for i in range(1, 7)}
        expected.update((i, "right", 211) for i in range(4, 7))
        self.assertEqual(flashes(previous), expected)
        self.assertFalse(flashes(fixed))

    def test_wipe_cameras(self):
        # 160 goes from the incoming fist straight to the white flash.
        # Advancing the fist alone would expose a spurious dark corner.
        c = self.checker
        c.start("TWP")
        lib = c.library(*check_wide_picture.media("TWP", 160))
        before = {(2, 13), (2, 14)}
        self.assertTrue(before.issubset(tops(lib)))
        ends = set(check_wide_picture.outgoing_cameras(lib))
        self.assertTrue(before.isdisjoint(ends))
        self.assertTrue({(2, 15), (2, 16)}.issubset(ends))

    def test_sky_during_wipe(self):
        def edges(n, case):
            with patch.dict(CASES, {("TWP", n): case}):
                data, stats = self.baker.bake("TWP", n)
            self.assertEqual(stats["too large"], 0)
            b = self.checker
            b.start("TWP")
            b.member, b.numbers, b.places = n, {}, {}
            b.c.check_start()
            lib = b.library(data, list(archive("TWP").resources(n, data)))
            return {(r[1], r[2], r[5], r[7]) for r in b.outgoing(lib)}

        for n, expected in ((953, {(3, 0, "left", 0), (3, 0, "right", 0)}),
                            (595, {(3, 14, "left", 0), (3, 14, "left", 9)})):
            with self.subTest(n=n):
                self.assertEqual(edges(n, Case()), expected)
                self.assertFalse(edges(n, CASES["TWP", n]))

    def test_cut(self):
        cut = ("end", 2, 0, "right")
        self.assertIn(cut, self.found(464, Case()))
        self.assertNotIn(cut, self.found(464))

    def test_original_read_once(self):
        """Original bytes belong to one member and one pass, even when its number repeats."""
        checker = self.checker
        with patch.object(check_wide_picture, "base") as source:
            source.return_value.read.side_effect = [b"weapon", b"portrait", b"new"]
            checker.start("TWP")
            self.assertEqual(checker.original_data("TWP", 5), b"weapon")
            self.assertEqual(checker.original_data("TWP", 5), b"weapon")
            source.return_value.read.assert_called_once_with(5, own=True)
            self.assertEqual(checker.original_data("TCI", 5), b"portrait")
            checker.start("TCI")
            self.assertEqual(checker.original_data("TCI", 5), b"new")

    def test_zoomed_portrait_reference(self):
        """A zoom alone must not bring a distant light back across the image."""
        b = self.checker
        for n, t in ((137, 55), (150, 91)):
            with self.subTest(n=n):
                b.start("TCI")
                b.c.check_start()
                lib = b.library(*check_wide_picture.media("TCI", n))
                frame = next(f for clock, f, _ in b.play(lib, (7, 0)) if clock == t)
                view = np.array(VIEWS["zoom"], "<f4")
                _, source = b.cells(frame, view)
                wrapped = np.empty_like(source)
                b.c.sample_cells(*instances(frame), 1, view.ctypes.data, wrapped.ctypes.data, 0)
                delta = np.abs(wrapped.astype(int) - source).max(2)
                self.assertGreater(int((delta > 24).sum()), 1000)
                with patch.dict(self.baker.views, {("TCI", n): VIEWS["zoom"]}):
                    data = self.baker.bake("TCI", n)[0]
                lib = b.library(data, list(archive("TCI").resources(n, data)))
                frame = next(f for clock, f, _ in b.play(lib, (7, 0)) if clock == t)
                _, wide = b.cells(frame)
                self.assertLess(int((np.abs(wide.astype(int) - source).max(2) > 24).sum()), 80)

    def test_ladder_and_drill(self):
        """Keep the rungs during the pullback and the width of a fast moving white ray."""
        for n, problem, t in ((23, "flat", 16), (78, "inside", 237)):
            with self.subTest(n=n):
                key = "TCI", n
                with patch.dict(CASES, {key: Case()}):
                    old = self.baker.bake(*key)[0]
                new = self.baker.bake(*key)[0]

                def hits(data):
                    return [(r[0], r[8]) for r in self.checker.check(*key, data)]

                self.assertIn((problem, t), hits(old))
                self.assertNotIn((problem, t), hits(new))

    def test_visor(self):
        key = "TCI", 86

        def defects(data):
            return {(r[0], r[5], r[8]) for r in self.checker.check(*key, data)}

        with patch.dict(CASES, {key: Case()}), patch.dict(self.baker.views, {key: VIEWS["centre"]}):
            before = defects(self.baker.bake(*key)[0])
        self.assertIn(("flat", "left", 3), before)
        self.assertIn(("inside", "", 4), before)
        self.assertFalse(defects(self.baker.bake(*key)[0]))

    def test_speed_streaks(self):
        """After shifting the sleeve, two long holds and two slower drifts show up."""
        key = "TCI", 126

        def defects():
            data = self.baker.bake(*key)[0]
            return {(r[0], r[3], r[5]) for r in self.checker.check(*key, data) if r[0] in ("lower", "waits", "streak")}

        with patch.dict(self.baker.parked, {key: {}}), patch.dict(self.checker.parked, {key: {}}):
            with patch.dict(self.baker.views, {key: VIEWS["centre"]}):
                self.assertIn(("lower", -1, "left"), defects())
            self.assertEqual(defects(), {("waits", 5, "right"), ("waits", 93, "right")} |
                             {("streak", k, "right") for k in (4, 5, 7, 93)})
        self.assertFalse(defects())

    def test_end_of_text_and_shoulder_badges(self):
        """The end of the lettering and the badge must retain their outline."""
        for n, clock in ((4, 42), (113, 22), (115, 22)):
            with self.subTest(n=n):
                key = "TCI", n
                with patch.dict(CASES, {key: Case()}), patch.dict(self.baker.views, {key: VIEWS["centre"]}):
                    old = self.baker.bake(*key)[0]
                new = self.baker.bake(*key)[0]

                def held(data):
                    return [(r[5], r[8]) for r in self.checker.check(*key, data) if r[0] == "flat"]

                self.assertIn(("right", clock), held(old))
                self.assertFalse(held(new))

    def test_punch_background(self):
        """In the middle the diagonal field lacks a little at every side. In
        pieces the file has no room for it; drawn a little larger it meets
        the dialogue in the third shot, too."""
        key = "TCI", 2
        now = CASES[key]

        def openings():
            data, stats = self.baker.bake(*key)
            self.assertEqual(stats["too large"], 0)
            return {(r[2], r[5]) for r in self.checker.check(*key, data) if r[0] in ("gap", "end")}

        with patch.dict(CASES, {key: Case()}):
            self.assertGreater(self.baker.bake(*key)[1]["too large"], 0)
        with patch.dict(CASES, {key: replace(now, tracks=now.tracks | {(7, 2, 3): LEAVE})}):
            self.assertIn((2, "right"), openings())
        self.assertFalse({at for at in openings() if at[0] != 1})  # there a spark ends

    def test_cockpit_corner(self):
        """Both views shake high enough to uncover the lower left."""
        key = "TCI", 117

        def gaps():
            data = self.baker.bake(*key)[0]
            return {(r[2], r[5]) for r in self.checker.check(*key, data) if r[0] == "gap"}

        with patch.dict(CASES, {key: Case()}):
            self.assertEqual(gaps(), {(0, "left"), (1, "left")})
        # Merely covering the bottom edge hides the fully transparent
        # pixels, but the sloping opening above still transmits the scene.
        short = Again((0, 0, 400, 200), [((0, 0, 68, 120), (8, 256, 68, 120)),
                                         ((352, 0, 48, 200), (400, 0, 48, 200))])
        with patch.dict(CASES, {key: Case({(7, s, 5): short for s in (0, 1)})}):
            self.assertEqual(gaps(), {(0, "left"), (1, "left")})
        self.assertFalse(gaps())

    def test_mask_and_streaks(self):
        """A one-clock wedge and lines already visible before their fast entries."""
        for n, track, side in ((30, 11, "left"), (66, 11, "left"), (69, 6, "right"), (122, 14, "left"),
                               (127, 6, "left"), (129, 24, "left")):
            with self.subTest(n=n), self.undrawn("TCI", n):
                key = "TCI", n

                def found():
                    data = self.baker.bake(*key)[0]
                    return {(r[0], r[3], r[5], r[8]) for r in self.checker.check(*key, data)}

                with patch.dict(CASES, {key: Case()} if n == 127 else {}), patch.dict(
                        self.baker.parked, {key: {}}), patch.dict(self.checker.parked, {key: {}}):
                    old = found()
                new = found()
                if n == 127:
                    self.assertIn(("inside", -1, "", 5), old)
                    self.assertNotIn(("inside", -1, "", 5), new)
                self.assertIn(("streak", track, side), {r[:3] for r in old})
                self.assertFalse({r for r in new if r[0] in ("streak", "waits") and r[1] == track})

    def test_arms_at_the_rim(self):
        """The sleeve and the dark jacket have a vertical cut under the dialogue box."""
        same = {}
        for n, side in ((44, "left"), (46, "left"), (58, "right")):
            with self.subTest(n=n), self.undrawn("TCI", n):
                key = "TCI", n
                with patch.dict(self.baker.views, {key: VIEWS["centre"]}):
                    old = self.baker.bake(*key)[0]
                after = self.baker.bake(*key)[0]
                if n == 46:
                    self.assertEqual(same[44], (old, after))
                    continue
                same[n] = old, after
                def ends(data):
                    return {r[5] for r in self.checker.check(*key, data) if r[0] == "lower"}
                self.assertIn(side, ends(old))
                self.assertFalse(ends(after))

    def test_shoulder_below_dialogue(self):
        def sample(data):
            c = self.checker
            found = [row for row in c.check("TCI", 169, data) if row[0] == "lower"]
            c.start("TCI")
            lib = c.library(data, list(archive("TCI").resources(169, data)))
            narrow = {t: shot(c.sc, f, 0) for t, f, _ in c.play(lib, (7, 0)) if t in (18, 28, 49, 50)}
            return found, narrow

        with patch.dict(self.baker.views, {("TCI", 169): VIEWS["centre"]}):
            before, reference = sample(self.baker.bake("TCI", 169)[0])
        self.assertTrue(any(row[5] == "right" and 18 <= row[8] <= 49 for row in before))
        baked = self.baker.bake("TCI", 169)[0]
        after, narrow = sample(baked)
        self.assertFalse(after)
        self.assertEqual(set(narrow), {18, 28, 49, 50})
        for t in narrow:
            np.testing.assert_array_equal(narrow[t], reference[t])

        # The dark extension moves from right to left. It accounts for
        # the entire "inside" report, including the peak on clock 9.
        # Do not let it hide even a single changed interior cell.
        c = self.checker
        c.start("TCI")
        lib = c.library(baked, list(archive("TCI").resources(169, baked)))
        cells = {t: c.cells(f) for t, f, _ in c.play(lib, (7, 0))}
        c.start("TCI")
        lib = c.library(*check_wide_picture.media("TCI", 169))
        seen = set()
        for t, f, _ in c.play(lib, (7, 0)):
            view, wide = cells[t]
            _, regular = c.cells(f, view)
            x = (np.arange(wide.shape[1]) - wide.shape[1] // 2) * 8
            field = np.abs(x - view[1]) <= 320 * view[0] - 8
            diff = np.abs(wide.astype(int) - regular).max(2)
            self.assertFalse((diff[:, field] > check_wide_picture.UNLIKE).any(), t)
            seen.add(t)
        self.assertEqual(seen, set(range(60)))

    def test_cut_in_exit(self):
        # Seen where it showed: with the portrait at the side of 16:9. It is in
        # the middle now, where the officer on the other side shows too.
        for n, side, place in ((35, "left", "right"), (37, "right", "left")):
            def inspect(view, *kinds):
                with patch.dict(self.baker.views, {("TCI", n): VIEWS[view]}):
                    data, stats = self.baker.bake("TCI", n)
                self.assertEqual(stats["too large"], 0)
                return [r[5] for r in self.checker.check("TCI", n, data) if r[0] in kinds and r[8] > 20]

            with patch.object(self.baker, "parked", {}):
                self.assertEqual(inspect(place, "remnant"), [side] * 3)
                self.assertIn(place, inspect("centre", "waits"))
            self.assertEqual(inspect("centre", "remnant", "waits"), [])

    def test_large_target(self):
        key = "TWP", 1198
        with patch.dict(CASES, {key: Case()}):
            old = self.baker.bake(*key)[0]
        new, stats = self.baker.bake(*key)
        self.assertEqual(stats["too large"], 0)
        scan_wide_units.start(scan_wide_units.attackers(), self.tmp.name)
        found = list(check_wide_mounts.find(key[1], old))
        self.assertEqual({row[2] for row in found}, set(range(3, 12)))
        self.assertTrue(all(row[-1] > 0 for row in found))  # even 4:3 sees the tip
        self.assertFalse(list(check_wide_mounts.find(key[1], new)))

        def render(data):
            lib = scan_wide_units.library(key[1], scan_wide_units.TARGETS[1], data)
            player = scan_wide_units.B
            frame = next(f for t, f, _ in player.play(lib, (2, 3)) if t == 80)
            # Reuse the same instances. The pose cache must distinguish
            # a mount's unmodified position from its wide displacement.
            narrow = shot(player.sc, frame, 0, half=320.)
            wide = shot(player.sc, frame, 1)
            np.testing.assert_array_equal(shot(player.sc, frame, 0, half=320.), narrow)
            np.testing.assert_array_equal(shot(player.sc, frame, 1), wide)
            return narrow, wide

        a, b = render(old)
        c, d = render(new)
        np.testing.assert_array_equal(a, c)
        self.assertGreater(np.abs(b - d).max(), 24)

    def test_slivers_on_large_targets(self):
        # The old grid passed an insufficient push that left a two-line
        # red point at the left. Measure the actual raster with the whole
        # mount removed, keeping its parent, the opponent and all effects.
        scan_wide_units.start(scan_wide_units.attackers(), self.tmp.name)

        def pixels(n, j, clock):
            data, stats = self.baker.bake("TWP", n)
            self.assertFalse(stats["too large"])
            lib = scan_wide_units.library(n, scan_wide_units.TARGETS[1], data)
            for t, frame, view in scan_wide_units.B.play(lib, (2, j)):
                if t == clock:
                    scan_wide_units.B.look(view)
                    root, = (i for i in scan_wide_units.units(frame)
                             if frame[i][5]["bank"] == 1 and frame[i][2] == 0)
                    return check_wide_mounts.contribution(frame, root)
            self.fail("the camera did not reach the hold")

        short = Case(unit_slides={(2, 2, 7): {15: 0, 16: -94, 48: -94, 53: 0}})
        with patch.dict(CASES, {("TWP", 756): short}):
            edge, centre = pixels(756, 2, 32)
            self.assertGreaterEqual(edge, 12)
            self.assertEqual(centre, 0)
        self.assertEqual(pixels(756, 2, 32), (0, 0))

        key = "TWP", 1027
        moves = copy.deepcopy(self.baker.pushes[key])
        del moves[2, 1][6]
        with patch.dict(self.baker.pushes, {key: moves}):
            self.assertGreater(pixels(1027, 1, 34)[0], 0)
        self.assertEqual(pixels(1027, 1, 34), (0, 0))

    def test_last_link(self):
        n = 1099
        fixed = CASES["TWP", n]
        before = copy.deepcopy(fixed)
        del before.tracks[3, 3, 2]

        def inspect(case):
            with patch.dict(CASES, {("TWP", n): case}):
                data, stats = self.baker.bake("TWP", n)
            self.assertEqual(stats["too large"], 0)
            c = self.checker
            c.start("TWP")
            c.c.check_start()
            lib = c.library(data, list(archive("TWP").resources(n, data)))
            child = lib.seq(3, 3)["handle"]
            return {top for (top, h, track, side), rows in c.slim(lib).items()
                    if (h, track, side) == (child, 2, "right") and check_wide_picture.held_tip(rows)}

        self.assertIn((2, 5), inspect(before))
        self.assertFalse(inspect(fixed))

    def test_additive_ray(self):
        key = ("TWP", 356)

        def inspect(case):
            with patch.dict(CASES, {key: case}):
                data, stats = self.baker.bake(*key)
            self.assertEqual(stats["too large"], 0)
            c = self.checker
            c.start("TWP")
            c.c.check_start()
            lib = c.library(data, list(archive("TWP").resources(356, data)))
            return {top for (top, _, _, side), seen in c.slim(lib).items()
                    if side == "right" and any(q["beam"] for _, q in check_wide_picture.held_tip(seen))}

        self.assertEqual(inspect(Case()), {(2, i) for i in (1, 2, 5, 6, 9, 10)})
        self.assertFalse(inspect(CASES[key]))

    def test_beam_fan(self):
        # Each of the three rays has several additive layers. Test the
        # composite core, including the farther border at 0.8.
        key = ("TWP", 703)
        c = self.checker

        def inspect(case):
            with patch.dict(CASES, {key: case}):
                data, stats = self.baker.bake(*key)
            self.assertEqual(stats["too large"], 0)
            c.start("TWP")
            c.c.check_start()
            lib = c.library(data, list(archive("TWP").resources(703, data)))
            clipped = {top for (top, _, _, side), seen in c.slim(lib).items()
                       if side == "right" and check_wide_picture.held_tip([(t, q) for t, q in seen if q["beam"] == 2])}
            ordinary, edge = [], {1: [], 0.8: []}
            for t, frame, _ in c.play(lib, (2, 1)):
                if t < 12:
                    continue
                if t > 74:
                    break
                ordinary.append(shot(c.sc, frame, 0, width=320, height=112))
                if 15 <= t <= 60:
                    for scale in edge:
                        rgb = shot(c.sc, frame, 1, half=HALF169 / scale, width=320, height=112)
                        bright = (rgb[:92, -8:, :2] > 178).all(2).sum(0)
                        edge[scale].append((bright[-1], bright.max() - bright[-1]))
            return clipped, ordinary, edge

        old, normal, before = inspect(Case())
        self.assertEqual(old, {(2, i) for i in (1, 2, 3, 9, 10, 11, 12, 13, 14)})
        new, control, after = inspect(CASES[key])
        self.assertFalse(new)
        np.testing.assert_array_equal(normal, control)
        for scale in after:
            self.assertEqual(len(after[scale]), 46)
            self.assertEqual(min(a for a, b in before[scale]), 0)
            self.assertGreater(min(a for a, b in after[scale]), 24)
            self.assertLessEqual(max(b for a, b in after[scale]), 6)

    def test_repeating_thrusters(self):
        key = ("loop", 3, 4, "left")
        self.assertIn(key, self.found(937, Case()))
        fixed = self.found(937)
        self.assertNotIn(key, fixed)
        self.assertNotIn(("waits", 3, 4, "left"), fixed)

    def test_tri_displacement_ends_at_the_new_attack(self):
        # The actor vanishes at 32 or 89. Its weapon reuses that mount
        # later in the shot. The former rows ended at 9998 and displaced
        # the emitter all the way through the next attack.
        for stage, pairs, stop, first, push in (
                (2, ((8, 4), (12, 5)), 32, 54, -144),
                (3, ((0, 6), (4, 6)), 89, 174, 163)):
            key = "TRICMN", stage
            old = copy.deepcopy(self.baker.pushes[key])
            for scene, track in pairs:
                at = (2, scene)
                old[at][track][1:] = [(stop, 9998, "all", push)]
                row = (*key, *at, track, *old[at][track][1])
                generated = scan_wide_units.stop_at_launch(row)
                legs = self.baker.pushes[key][at][track]
                self.assertEqual([r[5:] for r in generated], legs[1:])
                self.assertEqual(scan_wide_units.push_at(legs, first), push)
                self.assertEqual(scan_wide_units.push_at(legs, first + 8), 0)
            with patch.dict(self.baker.pushes, {key: old}):
                # Reproduce the pre-fix attack, which also predates the
                # escort shadow. Its unbounded leg must still be rejected
                # by the current data checks.
                if stage == 3:
                    with self.assertRaisesRegex(ValueError, "TRI ground escort departure"):
                        self.baker.bake(*key)
                with patch.object(bake_wide_pieces, "triple_ground_pushes", lambda kinds, moves: moves):
                    before, _ = self.baker.bake(*key)
            after, _ = self.baker.bake(*key)
            detect = check_wide_mounts.shifted_attacks
            self.assertEqual({r[1] for r in detect(self.baker, stage, before)}, {i for i, _ in pairs})
            self.assertEqual(list(detect(self.baker, stage, after)), [])
            if stage == 2:
                # The old TRI camera put a new stripe through the middle
                # of 50. In 26 the same streak already crosses 4:3.
                def probe_pose(n, member, scene, clock, data):
                    c = self.checker
                    c.c.check_start()
                    c.start("TWP")
                    with patch.object(c, "stages", [data, *c.stages[1:]]):
                        weapon, _ = self.baker.bake("TWP", n)
                        lib = c.library(weapon, list(archive("TWP").resources(n, weapon)))
                    seq = c.timeline(lib)
                    seq.member = member
                    frame = next(f for t, f in seq.play(lib.seq(100, scene)) if t == clock)
                    mask = sum(1 << j for j, r in enumerate(frame) if r[5]["data"] is lib.data)
                    self.assertTrue(mask)
                    buf = np.zeros(1024, check_wide_picture.BREAK)
                    count = c.c.check_frame(*instances(frame), mask, check_wide_picture.LEAST,
                                            buf.ctypes.data, len(buf))
                    hits = check_wide_picture.flash_edges(buf[:count])
                    return (hits["oblique"] == -2).sum(), shot(c.sc, frame, 0).copy()

                old_hits, plain = probe_pose(50, 0, 12, 178, before)
                new_hits, same = probe_pose(50, 0, 12, 178, after)
                self.assertGreater(old_hits, 0)
                self.assertEqual(new_hits, 0)
                np.testing.assert_array_equal(plain, same)
                self.assertEqual(probe_pose(26, 1, 1, 41, after)[0], 0)

    def test_tri_beam_offscreen(self):
        # The inherited beam crosses the GS limit only at launch when
        # assigned to a wing. Later in the sweep its extension is needed.
        def sample(case):
            c = self.checker
            with patch.dict(CASES, {("TWP", 701): case}):
                data, _ = self.baker.bake("TWP", 701)
            c.start("TWP")
            c.c.check_start()
            lib = c.library(data, list(archive("TWP").resources(701, data)))
            buf = np.zeros(1024, check_wide_picture.BREAK)
            hits, frames = set(), {}
            for member in (1, 2):
                seq = c.timeline(lib)
                seq.member = member
                start = 29 if member == 1 else 34
                for clock, frame in seq.play(lib.seq(100, 1)):
                    if clock > start + 8:
                        break
                    if clock < start - 1:
                        continue
                    mask = sum(1 << j for j, r in enumerate(frame) if r[5]["data"] is lib.data)
                    count = c.c.check_frame(*instances(frame), mask, check_wide_picture.LEAST,
                                            buf.ctypes.data, len(buf))
                    if (buf["oblique"][:count] == -2).any():
                        hits.add((member, clock))
                    for wide in (0, 1):
                        frames[member, clock - start, wide] = shot(c.sc, frame, wide).copy()
            return hits, frames

        before, base = sample(Case())
        after, fixed = sample(CASES["TWP", 701])
        self.assertEqual(before - after, {(1, 29), (2, 34)})
        self.assertFalse(after - before)
        for key, frame in fixed.items():
            if key[1:] == (0, 1):
                self.assertGreater(abs(frame - base[key]).max(), 100)
            else:
                np.testing.assert_array_equal(frame, base[key])

    def test_short_flashes(self):
        # These clocks were also seen on the release disc in software
        # rendering. Re-bake with and without the fixes, keeping the
        # surroundings and the ordinary 4:3 path as controls.
        checker = self.checker
        buf = np.zeros(1024, check_wide_picture.BREAK)

        def inspect(n, seq, times, case):
            with patch.dict(CASES, {("TWP", n): case}):
                data, _ = self.baker.bake("TWP", n)
            checker.start("TWP")
            c = checker.c
            c.check_start()
            lib = checker.library(data, list(archive("TWP").resources(n, data)))
            hits, pictures = set(), {}
            for clock, frame, _ in checker.play(lib, (2, seq)):
                if clock > times[-1]:
                    break
                if clock not in times:
                    continue
                at = instances(frame)
                possible = c.may_flash(*at, check_wide_picture.ALL)
                rows = c.check_frame(*at, check_wide_picture.ALL, check_wide_picture.LEAST, buf.ctypes.data, len(buf))
                for q in check_wide_picture.flash_edges(buf[:rows]):
                    self.assertTrue(possible, (n, seq, clock))
                    hits.add((clock, int(q["right"])))
                for wide in (0, 1):
                    pictures[clock, wide] = shot(checker.sc, frame, wide, width=320, height=112).copy()
            return hits, pictures

        for n, seq, times, expected in (
            (348, 3, range(32, 37), {(34, 1), (35, 1)}),
            (469, 8, range(258, 262), {(259, 0), (259, 1), (260, 1)}),
            (476, 3, (43, 44, 45, 56, 57, 58), {(44, 1), (45, 1), (56, 0), (57, 0)}),
            (493, 2, (43, 44, 45, 56, 57, 58), {(44, 1), (45, 1), (56, 0), (57, 0)}),
            (940, 4, range(163, 166), {(164, 1)}),
        ):
            fixed = CASES["TWP", n]
            old = Case()
            if n == 940:
                old = copy.deepcopy(fixed)
                del old.tracks[2, 4, 58]  # leave the two stencil layers as they were
            bad, before = inspect(n, seq, times, old)
            good, after = inspect(n, seq, times, fixed)
            self.assertTrue(expected <= bad, (n, bad))
            self.assertFalse(good, (n, good))
            for t in times:
                np.testing.assert_array_equal(before[t, 0], after[t, 0])
                if t in (times[0], times[-1]):
                    np.testing.assert_array_equal(before[t, 1], after[t, 1])
                else:
                    self.assertGreater(np.abs(before[t, 1] - after[t, 1]).max(), 12)

    def test_short_of_the_border(self):
        """A picture of 16:9's own that goes no further than 4:3 does."""
        cut = ("border", 2, 0, "left")
        self.assertIn(cut, self.found(116, Case(trim=True)))
        self.assertNotIn(cut, self.found(116))

    def test_piece_of_a_line(self):
        """An arm that stops at the border, 40 rows of the 176 that the line has."""
        found = self.found(581, drawn=False)
        self.assertIn(("part", 2, 0, "right"), found)
        self.assertNotIn(("part", 2, 0, "left"), found)

    def test_made(self):
        """A picture on its side that stops in the middle; one that ends at the border with nothing past it."""
        with patch.object(check_wide_picture, "checker", self.checker, create=True):
            for n, seed in ((116, 21), (1084, 5)):
                with self.subTest(n=n):
                    self.assertTrue(probe("TWP", n, seed, self.baker.bake("TWP", n)[0])[-1])

    def test_lids(self):
        """A pilot's close-up opens between two clear lids that keep the dark
        ground out by their depth. In 16:9 none is left waiting at its left."""
        def bare(data, clock, x, y, n=157):
            """Is only the ground there, x and y from the middle of 16:9?"""
            self.checker.start("TCI")
            lib = self.checker.library(data, list(archive("TCI").resources(n, data)))
            key = tops(lib, True)[0]
            frame = next(f for at, f in self.checker.timeline(lib).play(lib.seq(*key)) if at == clock)
            picture = shot(self.checker.sc, frame, 1)
            return tuple(picture[int(y) + 112, int((x + HALF169) * 640 / (2 * HALF169))]) == BG

        baked = self.baker.bake("TCI", 157)[0]
        self.assertTrue(bare(baked, 8, -200, 0) and not bare(baked, 18, 0, -80))
        self.assertFalse(bare(baked, 30, -400, 0))
        # Nor does one come in again from the other side, over the face.
        self.assertFalse(bare(self.baker.bake("TCI", 155)[0], 20, 0, 60, 155))
        # One that moves to the right: the two gape past the 4:3 border.
        self.assertTrue(bare(self.baker.bake("TCI", 156)[0], 16, -400, -70, 156))
        # Clear pictures at depths of their own part two faces: no eye, no third.
        self.assertFalse(bare(self.baker.bake("TCI", 2)[0], 20, 0, 60, 2))
        with patch.object(bake_wide_pieces, "third_lid", lambda *_: None):
            self.assertFalse(bare(self.baker.bake("TCI", 156)[0], 16, -400, -70, 156))
        with patch.object(bake_wide_pieces, "lid", lambda *_: {}):
            self.assertTrue(bare(self.baker.bake("TCI", 157)[0], 30, -400, 0))

    def test_list(self):
        self.assertLessEqual({v for rows in listed().values() for *_, v in rows}, {"art", "fault"})

    def test_reasons(self):
        """Nothing at a picture's edge passes without a word on why: a drawn-up sleeve (TCI 67) once did."""
        kinds = {"end", "front", "part", "border", "raw", "seam", "flat", "slim", "bar", "gap"}
        with KNOWN.open() as f:
            self.assertFalse([r for r in csv.DictReader(f) if r["kind"] in kinds and r["verdict"] == "art" and not r["why"].strip()])

    def test_place(self):
        """What was looked at passes at its place, its clock and its size, and nothing else beside it."""
        known = {("TWP", 1, "end", 2, 0, "left"): [(-350, 40, 50, "art")]}

        def told(clock, size, x):
            return verdict(known, "TWP", 1, ("end", 2, 0, 5, "left", "left", 2, 0, clock, 10, size, 99, x))
        self.assertEqual(told(44, 55, -345), "art")
        self.assertEqual({told(44, 55, -390), told(80, 55, -350), told(44, 90, -350)}, {"new"})

    def undrawn(self, name, n):
        """As if its border had not been drawn by hand: what the rule was made on."""
        return patch.dict(self.baker.drawn, {(name, n): []})

    def test_waits(self):
        """What is parked past the 4:3 border, but for the table of what is pushed out."""
        for n, where in ((226, ("waits", 2, 1, "left")), (843, ("waits", 2, 7, "left"))):
            with self.subTest(n=n):
                self.assertNotIn(where, self.found(n))
                with patch.object(self.baker, "parked", {}):
                    found = self.found(n)
                self.assertIn(where[:3], {k[:3] for k in found})

    def rule(self, n, kind, **without):
        """{(bank, sequence, track)} that a rule of one picture each names in a file baked afresh."""
        with patch.multiple(self.baker, **without) if without else patch.dict({}):
            data = self.baker.bake("TWP", n)[0]
            c = self.checker
            c.start("TWP")
            c.member, c.numbers, c.places = n, {}, {}
            c.c.check_start()
            lib = c.library(data, list(archive("TWP").resources(n, data)))
            with patch.object(c, "parked", self.baker.parked):
                return {r[1:4] for r in c.check_waits(lib) if r[0] == kind}

    def test_leap(self):
        """For a clock or two a tip shows in the margin, and then the camera leaps to it."""
        for n, where in ((72, (3, 4)), (664, None), (833, None)):
            with self.subTest(n=n):
                before = self.rule(n, "leap", parked={})
                self.assertTrue(before)
                self.assertFalse({w for w in self.rule(n, "leap") if w in before and w in
                                  {(*s, t) for s, part in self.baker.parked["TWP", n].items() for t in part}})

    def test_stump(self):
        """A chain that ends past the 4:3 border, where the disc never shows it."""
        for n in (75, 327, 1036):
            with self.subTest(n=n):
                before = self.rule(n, "stump", tails={})
                self.assertTrue(before)
                self.assertFalse(self.rule(n, "stump") & before - {(2, 5, 13), (2, 5, 16), (2, 7, 12), (2, 7, 15)})

    def test_stump_of_an_arm(self):
        """The arm of a rocket punch, whole plates to its very end: no cut, and no end of a texture."""
        with patch.dict(CASES, {("TWP", 11): Case()}):
            self.assertIn((2, 2, 124), self.rule(11, "stump"))
        self.assertNotIn((2, 2, 124), self.rule(11, "stump"))

    def test_stump_of_a_limb(self):
        """A limb of several pictures that stops in the margin, and its lower end that hangs from a corner."""
        bare = self.rule(570, "stump", tails={}, parked={})
        self.assertTrue(bare)
        self.assertFalse(self.rule(570, "stump"))

    def test_end_that_only_blinks_in_43(self):
        """An arm that turns, its bare end a corner over the top, and a light cut off upright: 4:3 has them for a blink."""
        for n, bare, where in ((572, dict(tails={}), {(2, s, t) for s, t in ((1, 168), (2, 168), (3, 168), (4, 167), (5, 155))}),
                               (575, dict(tails={}), {(2, 1, 168)})):
            with self.subTest(n=n):
                self.assertLessEqual(where, self.rule(n, "stump", **bare))
                self.assertFalse(where & self.rule(n, "stump"))
        with patch.dict(CASES, {("TWP", 512): Case({(2, 0, track): Longer(1.3, (22,), 0) for track in (9, 19)})}):
            self.assertIn((2, 0, 9), self.rule(512, "stump"))
        self.assertNotIn((2, 0, 9), self.rule(512, "stump"))

    def test_plate_before_its_arm(self):
        """What carries an arm on does not show in 4:3 while the arm is still out of the picture."""
        case, seen = CASES["TWP", 158], []
        for how in replace(case, tracks=case.tracks | {(2, 0, 58): case.tracks[2, 0, 58]._replace(clocks=range(1 << 15))}), case:
            with patch.dict(CASES, {("TWP", 158): how}):
                data = self.baker.bake("TWP", 158)[0]
            seen.append(any(r[:3] == ("inside", 2, 0) and r[8] < 98 for r in self.checker.check("TWP", 158, data)))
        self.assertEqual(seen, [True, False])

    def test_chain_let_go(self):
        """The hand that holds a taut chain stands in the margin: pushed out, it takes no chain along."""
        for n, chain in ((59, 8), (64, 5)):
            with self.subTest(n=n):
                made = self.baker.tails["TWP", n]
                rest = {k: v for k, v in made.items() if k[:3] not in ((3, 8, chain), (3, 9, 2))}
                self.assertLess(len(rest), len(made))
                told = {("loose", 3, 8, "right"), ("slim", 3, 9, "right")}
                with patch.dict(self.baker.tails, {("TWP", n): rest}):
                    self.assertLessEqual(told, set(self.found(n)))
                self.assertFalse(told & set(self.found(n)))

    def test_cut_pictures(self):
        """A wrist, a back and the corners of two turning bands that were cut off past the 4:3 border, but for their cases."""
        for n, *places in ((252, (2, 6, "right")), (720, (2, 0, "right")),
                           (72, (3, 5, "left"), (2, 12, "left")), (663, *((2, seq, "left") for seq in (5, 6)))):
            with self.subTest(n=n):
                wanted = {(kind, *where) for kind in ("end", "part") for where in places}
                self.assertFalse(wanted & set(self.found(n)))
                with patch.dict(CASES, {("TWP", n): Case()}):
                    found = set(self.found(n))
                for where in places:
                    self.assertTrue({("end", *where), ("part", *where)} & found, where)
        # The same back in two more shots: one that is ruled does not hide the others.
        rule = CASES["TWP", 720].tracks[2, 0, 82]
        found = self.found(720, Case({(2, 0, 82): rule}))
        self.assertTrue({(kind, 2, seq, "right") for kind in ("end", "part") for seq in (4, 8)} & set(found))

    def test_collar_of_a_cockpit(self):
        """The collar below the eyes, cut upright at its left end, and in one of the two at its right as well."""
        def cut(n):
            data = self.baker.bake("TCI", n)[0]
            return {r[5] for r in self.checker.check("TCI", n, data) if r[0] in ("end", "part", "raw") and r[2] == 0 and r[10] > 60}
        for n in 100, 101:
            with self.subTest(n=n):
                self.assertFalse(cut(n))
                with patch.dict(CASES, {("TCI", n): Case()}):
                    self.assertIn("left", cut(n))

    def test_stray_and_idle(self):
        """An emblem beside a figure on its sheet, and a machine that stands by with a corner in 4:3, but for their cases."""
        for n, where in ((82, ("stray", 2, 4, "right")), (659, ("idle", 3, 0, "left"))):
            with self.subTest(n=n):
                self.assertNotIn(where, set(self.found(n)))
                # Removing the pan in 659 changes the number of visible
                # ray strips. Its join coordinates belong to the panned view.
                key = ("TWP", n)
                with patch.dict(CASES, {key: Case()}), patch.dict(wide_rays.table(), {key: {}}):
                    self.assertIn(where, set(self.found(n)))

    def test_cut_askew(self):
        """A shoulder that lies askew, its paint a few lines short of the texture's end."""
        where = "cut", 2, 9, "left"
        self.assertIn(where, self.found(80, drawn=False))
        self.assertNotIn(where, self.found(80))

    def test_shoulder_in_the_light(self):
        """What is drawn on to his shoulder shows red: down to the corner: the dark rim beside it is out of the picture."""
        def red():
            data = self.baker.bake("TWP", 943)[0]
            c = self.checker
            c.start("TWP")
            c.member, c.numbers, c.places = 943, {}, {}
            c.c.check_start()
            lib = c.library(data, list(archive("TWP").resources(943, data)))
            key = next(k for k in tops(lib, c.place) if k[:2] == (2, 10))
            frame = next(f for clock, f, _ in c.play(lib, key) if clock == 226)
            return shot(c.sc, frame, 1, width=640)[170:182, 590:610, 0].mean()  # by the 16:9 border
        now, parked = red(), self.baker.parked["TWP", 943]
        for x in 0, 107:  # where the disc has it, and at the 16:9 border
            rim = {clock: (x, 0) for clock in parked[2, 10][102]}
            with patch.dict(self.baker.parked, {("TWP", 943): {**parked, (2, 10): {**parked[2, 10], 102: rim}}}):
                self.assertLess(red(), 60)
        self.assertGreater(now, 120)

    def test_flame_that_stays(self):
        """Once the machine is gone its flame stays at the rim: 541 and the two that share its flight, 1224."""
        for n in (541, 544, 547):
            self.assertIn(180, CASES["TWP", n].offstage[3, 7][None])
        self.assertFalse([w for w in self.rule(1224, "waits") if w[:2] in ((2, 6), (2, 7))])

    def test_tail_of_what_is_moved_on(self):
        """A whip with a tail is still moved out once it has left: laying the one must not drop the other."""
        kinds = "waits", "remnant", "sliver"
        self.assertFalse({(k, *w) for k in kinds for w in self.rule(1036, k) if w[:2] in ((2, 1), (2, 2), (2, 3))})
        self.assertIn((2, 1, 12), self.baker.tails["TWP", 1036])
        self.assertIn(12, self.baker.parked["TWP", 1036][2, 1])

    def test_tails_of_the_original(self):
        """Its own file has an arm that SP's does not; SP never takes that row."""
        from wide_cases import tails
        self.assertNotIn((2, 13, 27), tails()["TWP", 570])
        with patch("wide_cases.EDITION", "original"), patch("wide_cases.sp_number", lambda _, n: n + 10):
            self.assertIn((2, 13, 27), tails()["TWP", 570])

    def test_tail_of_a_thick_rope(self):
        """Cut off upright, its corner is no middle: the next length lies on the line of the rope, either way."""
        from make_wide_tails import beside
        rope = np.zeros((40, 60), "u1")
        for x in range(60):
            rope[10 + x // 4:20 + x // 4, x] = 255
        self.assertEqual(beside(rope, False), (44, 21, 16, 13, 16, 3))
        self.assertEqual(beside(rope, True), (0, 10, 16, 13, -16, -3))
        for n, way in ((229, (3, 4, 2)), (276, (3, 5, 4)), (151, (2, 6, 16))):
            self.assertIn(way, self.baker.tails["TWP", n])

    def test_tail_only_where_nothing_goes_on(self):
        """Another length of the same chain already lies there: one more on top of it shows as two."""
        rows = json.loads(Path(__file__).with_name("wide-tails.json").read_text())["TWP327"]
        self.assertFalse({tuple(r[:3]) for r in rows} & {(3, 4, 3), (3, 5, 3), (3, 3, 4)})
        self.assertFalse([r for r in rows if r[:3] == [3, 5, 4] and r[3] < 55])

    def test_missiles_on_approach(self):
        """Six cameras see an early entry. In the others the same missile is already in 4:3."""
        key = "TWP", 1133
        c = self.checker

        def entries(data):
            c.start("TWP")
            c.member, c.numbers, c.places = 1133, {}, {}
            c.c.check_start()
            lib = c.library(data, list(archive("TWP").resources(1133, data)))
            rows = c.check_waits(lib)
            return {(r[2], r[3], r[7], r[8], r[9]) for r in rows if r[0] == "arrival"}

        with patch.dict(CASES, {key: Case()}), patch.dict(self.baker.parked, {key: {}}):
            before = entries(self.baker.bake(*key)[0])
        self.assertEqual(before, {(0, 141, seq, 57, 6) for seq in (4, 7, 8, 11, 12, 15)})
        self.assertFalse(entries(self.baker.bake(*key)[0]))
        # The new child has its own pushes, but its track numbers come from the original.
        self.assertIn(141, c.places[3, 2])

    def camera_waits(self, n, shots, *, unpushed=(), plain=False):
        """Look for a hold in specific cameras, retaining the script's original track numbers."""
        key = "TWP", n
        edits = self.baker.parked.get(key, {})
        kept = {where: {tr: rows for tr, rows in part.items() if (*where, tr) not in unpushed}
                for where, part in edits.items()}
        with patch.dict(CASES, {key: Case()} if plain else {}), patch.dict(self.baker.parked, {key: kept}):
            data, stats = self.baker.bake(*key)
            self.assertFalse(stats["too large"])
            c = self.checker
            c.start("TWP")
            c.member, c.numbers, c.places = n, {}, {}
            c.c.check_start()
            lib = c.library(data, list(archive("TWP").resources(n, data)))
            with patch.dict(c.parked, {key: kept}), patch.object(scan_wide_waits, "tops", return_value=[(2, j) for j in shots]):
                number = sp_numbers()["TWP", n][0]
                return {(r[0], *r[1:4], r[7], r[8], r[9]) for r in c.check_waits(lib)
                        if r[0] not in ("leap", "stump") or verdict(listed(), "TWP", number, r) != "art"}  # looked at

    def test_one_clock_tips(self):
        for n, tracks in ((535, [(9, 22, 41), (9, 28, 41), (10, 34, 41), (10, 40, 41),
                                 (11, 130, 41), (11, 136, 41)]),
                          (943, [(13, 130, 280)])):
            with self.subTest(n=n):
                key = "TWP", n
                old = copy.deepcopy(self.baker.parked[key])
                shots = sorted({seq for seq, _, _ in tracks})
                for seq, tr, t in tracks:
                    old[2, seq][tr].pop(t)
                expected = {("leap", 2, seq, tr, seq, t, 1) for seq, tr, t in tracks}
                with patch.dict(self.baker.parked, {key: old}):
                    self.assertFalse(expected - self.camera_waits(n, shots))
                self.assertFalse({r for r in self.camera_waits(n, shots) if r[0] == "leap" and r[-1] == 1})

    def test_green_layer_alone_after_the_blue_tip_was_fixed(self):
        key = "TWP", 535
        old = copy.deepcopy(self.baker.parked[key])
        for j, track in ((9, 28), (11, 136)):
            old[2, j][track].pop(41)
        with patch.dict(self.baker.parked, {key: old}):
            found = self.camera_waits(535, [9, 10, 11])
        self.assertEqual({r for r in found if r[0] == "leap" and r[-1] == 1},
                         {("leap", 2, 9, 28, 9, 41, 1), ("leap", 2, 11, 136, 11, 41, 1)})

    def test_tips_before_a_leap(self):
        # Grendizer's Double Harken: the spacer's nose waits at the rim for
        # nine clocks, two cells of it, and later a blade for seven.
        moves = self.baker.parked["TWP", 943]
        before = self.camera_waits(943, [1, 13], unpushed={(*where, track) for where, part in moves.items() for track in part})
        for bank, seq, track, clock, span in ((2, 1, 25, 118, 9), (2, 1, 26, 118, 9), (2, 13, 130, 277, 7)):
            self.assertIn(("peek", bank, seq, track, seq, clock, span), before)
        self.assertFalse({r for r in self.camera_waits(943, [1, 13]) if r[0] in ("peek", "waits")})
        # One script tick (two fields) is below the peek threshold.
        blade = moves[2, 13][130]
        for t in range(274, 281):
            np.testing.assert_array_equal(blade[t], (-46, 1))
        self.assertNotIn(281, blade)
        # It comes in another size than it waited in: there is no movement
        # to go on with, and it stays out until then.
        tail = moves[2, 1][20]
        self.assertEqual({round(tail[t][0]) for t in range(172, 184)}, {-109})
        # It had grown smaller one clock into the picture, not at the border:
        # it came back to the rim for the last three.
        self.assertEqual({round(moves[2, 1][25][t][0]) for t in range(114, 123)}, {84})
        early = {k: dict(v) for k, v in moves.items()}
        early[2, 1] = {track: {t: by for t, by in part.items() if t not in (120, 121, 122)} for track, part in early[2, 1].items()}
        with patch.dict(self.baker.parked, {("TWP", 943): early}):
            self.assertIn(("peek", 2, 1, 25, 1, 121, 3), self.camera_waits(943, [1]))

    def test_alone_at_rim(self):
        picture = np.zeros((224, 426, 3))
        picture[100:110, :12] = 200
        self.assertEqual(check_wide_picture.alone_at_rim(picture, "left").sum(), 120)
        self.assertFalse(check_wide_picture.alone_at_rim(picture, "right").any())
        self.assertTrue(check_wide_picture.peeks([picture, picture], "left"))
        self.assertFalse(check_wide_picture.peeks([picture, np.roll(picture, 30, 0)], "left"))
        picture[104, 12:80] = 200  # what it hangs on goes on inside 4:3
        self.assertFalse(check_wide_picture.peeks([picture, picture], "left"))

    def test_foot_gun_close_up(self):
        # Four views leave the preceding full-body pose in the right
        # wing. The fall and impact shake interrupt stationary waits.
        cameras = range(9, 13)
        expected = {("carry", 2, j, 16, j, 96, 12) for j in cameras}
        for n in (1007, 1082):
            with self.subTest(n=n):
                before = self.camera_waits(n, cameras, plain=True)
                self.assertEqual({row for row in before if row[0] == "carry"}, expected)
                after = self.camera_waits(n, cameras)
                self.assertFalse({row for row in after if row[0] in ("carry", "waits")})
        # A full-height strip on a rotating backdrop can switch sides.
        self.assertFalse({row for row in self.camera_waits(306, [20]) if row[0] == "carry"})

    def test_flying_tips(self):
        # The second line is not another launch. A flash temporarily
        # covers a stationary streak for thirteen clocks.
        tracks = {(2, 1, 144)}
        expected = {("remnant", 2, 1, 144, 1, 223, 51), ("remnant", 2, 1, 144, 1, 316, 110)}
        self.assertEqual(self.camera_waits(728, [1], unpushed=tracks), expected)
        self.assertFalse(self.camera_waits(728, [1]))
        # The wing of the second projectile is covered by passing
        # exhaust. Check the actual moving part, not the whole group.
        tracks = {(2, 10, t) for t in (12, 13, 19, 20, 22, 26, 27, 28, 33)}
        expected = {("remnant", 2, 10, 19, 10, 96, 78), ("remnant", 2, 10, 28, 10, 101, 68)}
        self.assertTrue(expected <= self.camera_waits(676, [10], unpushed=tracks))
        self.assertFalse(self.camera_waits(676, [10]))

    def test_secondary_fins(self):
        # Removing just the two main arcs passed the cell test, but left
        # two more dark-blue tips in the final right-hand column.
        partial = self.camera_waits(1039, [1], unpushed={(2, 1, 14), (2, 1, 15)})
        self.assertTrue(any(k == "sliver" and j == 1 for k, _, j, *_ in partial), partial)
        self.assertFalse(self.camera_waits(1039, [1, 3, 11, 13, 15]))

    def test_two_tips_in_late_camera(self):
        # One engine hides part of its neighbour. Either can hold a sliver
        # alone. With both present the checker cannot name a unique track.
        for tracks, culprit in (((17, 19), -1), ((17,), 17), ((19,), 19)):
            with self.subTest(removed=tracks):
                missing = {(2, 20, t) for t in tracks}
                before = self.camera_waits(980, [20], unpushed=missing)
                self.assertIn(("sliver", 2, 20, culprit, 20, 124, 13), before)
        self.assertFalse(self.camera_waits(980, [20]))

    def test_blade_stays_with_the_hilt(self):
        # Displacing the light at 114 leaves the hilt behind in the middle
        # of the image for three ticks. The other views clear it sooner.
        for n in (840, 845):
            with self.subTest(n=n):
                key = "TWP", n
                early = copy.deepcopy(self.baker.parked[key])
                for j in (3, 7, 11):
                    tip = early[2, j][92]
                    self.assertEqual(min(tip), 117)
                    tip.update({t: tip[117] for t in range(114, 117)})
                def mismatches():
                    return {j for kind, b, j, _ in self.found(n) if kind == "inside" and b == 2}
                with patch.dict(self.baker.parked, {key: early}):
                    self.assertEqual(mismatches(), {3, 7, 11})
                self.assertFalse(mismatches())

    def test_last_column_of_blue_exhaust(self):
        # A companion glow is still visible after the main light has left.
        # The reports name the original track, before the extra baked layers.
        missing = {(2, j, 86) for j in (4, 5)}
        alerts = self.camera_waits(694, [4, 5], unpushed=missing)
        self.assertEqual({r for r in alerts if r[0] == "sliver"},
                         {("sliver", 2, j, 86, j, 185, 13) for j in (4, 5)})
        self.assertFalse(self.camera_waits(694, [4, 5]))

    def test_mainline_miss_trail(self):
        # Archive numbering, actors and shared data are bound at import time.
        # The two mainline discs have a different camera from SP's TWP 500.
        if EDITION == "sp":
            for edition in ("original", "best"):
                env = dict(os.environ, SRWZ_EDITION=edition)
                env.pop("SRWZ_DISC", None)
                env.pop("SRWZ_BAKED", None)
                with self.subTest(edition=edition):
                    subprocess.run([sys.executable, "-m", "unittest", "-q",
                                    "test_wide_check.Check.test_mainline_miss_trail"],
                                   cwd=Path(__file__).parent, env=env, check=True)
            return
        # The main projectile (track 29) has already left. The separate
        # red trail still shows for clocks 36..84, including the last hold.
        partial = self.camera_waits(490, [8], unpushed={(2, 8, 15)})
        self.assertIn(("sliver", 2, 8, 15, 8, 78, 13), partial)
        self.assertFalse(self.camera_waits(490, [5, 8, 11, 14]))

    def test_loop_entry(self):
        # The same eight-clock effect starts and stops again in the
        # middle view. The other two must wait for the craft to arrive.
        old = self.camera_waits(976, [9, 10, 11], plain=True)
        self.assertEqual({r for r in old if r[0] == "arrival"},
                         {("arrival", 3, 6, 12, j, 8, 17) for j in (9, 11)})
        self.assertEqual(self.camera_waits(976, [9, 10, 11]), {r for r in old if r[0] != "arrival"})

    def test_exhaust_on_moving_camera(self):
        # The first camera holds still, but 9 pans up during the same
        # wait. Hiding just the hull exposes two phases of the jet.
        cameras = [1, 9]
        parts = {(2, j, t) for j in cameras for t in self.baker.parked["TWP", 437][2, j]}
        old = self.camera_waits(437, cameras, plain=True, unpushed=parts)
        self.assertIn(("arrival", 2, 1, 45, 1, 5, 11), old)
        self.assertIn(("arrival", 2, 9, 46, 9, 4, 10), old)
        exposed = self.camera_waits(437, cameras, plain=True)
        self.assertIn(("arrival", 3, 1, 5, 1, 2, 6), exposed)
        self.assertIn(("arrival", 3, 1, 3, 1, 3, 6), exposed)
        self.assertFalse(self.camera_waits(437, [1, 2, 3, 5, 6, 7, 9, 10, 11]))

    def test_waiting_before_a_charge(self):
        # A blade, a hull on a child, a held cel that jumps to the
        # centre, and the barely visible tip of a shot.
        for n, bank, part, tr, scene, mid, span in (
                (73, 2, 4, 69, 4, 4, 10), (79, 2, 3, 34, 3, 5, 12),
                (127, 2, 0, 53, 0, 5, 11), (212, 2, 11, 54, 11, 5, 11),
                (525, 3, 2, 4, 3, 5, 11), (535, 2, 1, 17, 1, 4, 10),
                (538, 2, 3, 64, 3, 5, 11), (944, 2, 4, 27, 4, 9, 20),
                (954, 2, 11, 73, 11, 13, 28), (968, 2, 1, 14, 1, 14, 30),
                (1121, 2, 1, 34, 1, 5, 11)):
            with self.subTest(n=n):
                early = {(bank, part, tr) for tr, delays in self.baker.parked["TWP", n][bank, part].items()
                         if min(delays) < span}
                old = self.camera_waits(n, [scene], unpushed=early)
                self.assertIn(("arrival", bank, part, tr, scene, mid, span), old)
                self.assertFalse(any(r[0] == "arrival" for r in self.camera_waits(n, [scene])))

    def test_squad_approach(self):
        views = [1, 2, 3, 5, 6, 7, 9, 10, 11, 12]
        before = self.camera_waits(541, views, plain=True)
        self.assertEqual({r for r in before if r[0] == "arrival"},
                         {("arrival", 3, 9 if j == 11 else 7, tr, j, 5, 11)
                          for j in (9, 10, 11) for tr in (2, 3, 7)})
        # The flame of an engine that stays on the way back (to v0.5.3).
        self.assertEqual(len({r for r in before if r[5] > 10}), 8)
        self.assertFalse(self.camera_waits(541, views))

    def test_early_jet(self):
        before = self.camera_waits(937, range(12), plain=True)
        self.assertEqual({r for r in before if r[0] == "arrival"},
                         {("arrival", 2, j, tr, j, 5, 11)
                          for j, tr in ((1, 79), (2, 105), (3, 80), (6, 103), (8, 77), (10, 78))})
        self.assertFalse(self.camera_waits(937, range(12)))

    def test_rocket_sparks(self):
        before = {r for r in self.camera_waits(1221, range(3), plain=True) if r[0] != "peek"}
        self.assertEqual(len(before), 7)
        self.assertEqual({r[4] for r in before}, {0, 1, 2})
        self.assertFalse(self.camera_waits(1221, range(3)))

    def test_away_on_cut(self):
        tracks = {(2, 8, tr) for tr in (86, 87)}
        before = self.camera_waits(469, [8], unpushed=tracks)
        self.assertEqual(before, {("waits", 2, 8, tr, 8, 331, 28) for tr in (86, 87)})
        self.assertFalse(self.camera_waits(469, [8]))

    def test_squad_assembly(self):
        old = self.camera_waits(416, [1, 4], plain=True)
        self.assertIn(("arrival", 4, 6, 28, 1, 6, 12), old)
        self.assertIn(("remnant", 4, 1, 28, 4, 149, 37), old)
        self.assertFalse(self.camera_waits(416, [1, 4]))

    def test_dust_shadow_after_landing(self):
        """The last tip of the dust stays put on the moving ground past the left edge."""
        # The smoke rushes out, then freezes. Require the motion
        # classifier to recover each original track, across all
        # eight cameras, and reject any kind of hold after.
        tracks = {2: 54, 3: 68, 6: 53, 7: 67, 10: 54, 11: 68, 14: 52, 15: 66}
        expected = {("remnant", 2, j, tr, j, 259 if j % 2 else 239, 60 if j % 2 else 62)
                    for j, tr in tracks.items()}
        unpushed = {(2, j, tr) for j, tr in tracks.items()}
        self.assertEqual(self.camera_waits(998, tracks, unpushed=unpushed), expected)
        self.assertFalse(self.camera_waits(998, tracks))

    def test_small_waits(self):
        """A scrap with nothing of its drawing inside 4:3 is told after a few clocks, and however small if it stays."""
        for n, where in ((1006, ("waits", 2, 11, "right")), (964, ("remnant", 2, 2, "left"))):
            with self.subTest(n=n):
                self.assertNotIn(where, self.found(n))
                with patch.object(self.baker, "parked", {}):
                    self.assertIn(where, self.found(n))

        # The adjacent left-hand streaks are reported separately. In
        # particular, the seed on track 7 must account for the final hold.
        self.assertIn(("remnant", 2, 2, 7, 2, 103, 49),
                      self.camera_waits(964, [2], unpushed={(2, 2, 7)}))

    def test_pushed_waits(self):
        """What is pushed on other clocks only is told on the rest, what pops up for eight, and what stands for three where it is pushed from elsewhere, each by its number on the disc."""
        for n, bank, index, track, clocks in ((518, 2, 3, 23, range(275, 283)), (518, 2, 3, 23, range(301, 306)), (833, 2, 0, 14, range(33, 45)), (407, 2, 8, 42, range(64))):
            with self.subTest(n=n):
                self.assertNotIn(("waits", bank, index, "right"), self.found(n))
                left = copy.deepcopy(self.baker.parked["TWP", n])
                for t in clocks:
                    left[bank, index][track].pop(t, None)
                pushes = copy.deepcopy(self.baker.pushes.get(("TWP", n), {}))
                if n == 407:
                    # Picture 42 follows actor 10. Moving the actor alone now
                    # clears this tip, even with the picture fix rolled back.
                    with patch.dict(self.baker.parked, {("TWP", n): left}):
                        self.assertNotIn(("waits", bank, index, "right"), self.found(n))
                    del pushes[bank, index][10]
                    with patch.dict(self.baker.pushes, {("TWP", n): pushes}):
                        self.assertNotIn(("waits", bank, index, "right"), self.found(n))
                with patch.dict(self.baker.parked, {("TWP", n): left}), patch.dict(
                        self.baker.pushes, {("TWP", n): pushes}):
                    data = self.baker.bake("TWP", n)[0]
                self.assertIn(("waits", bank, index, track), {r[:4] for r in self.checker.check("TWP", n, data)})

    def test_torn(self):
        """A drawing that goes on inside 4:3 may not lose its outer part; one that is out there whole may."""
        disc = np.broadcast_to(np.array(GROUND[:], "<i2"), (H, W, 3)).copy()
        disc[4:12, W * 3 // 4:] = 200  # it comes out of 4:3's border
        disc[20:26, -8:] = 200         # it lies out there
        self.assertEqual(torn(disc, disc), 0)
        whole, half = disc.copy(), disc.copy()
        whole[20:26, -8:] = GROUND[:]
        half[4:12, -8:] = GROUND[:]
        self.assertEqual(torn(disc, whole), 0)
        self.assertEqual(torn(disc, half), 8 * 8)

    def test_gap(self):
        """Clouds that shake: their corner peeps into 4:3 on some clocks, and 16:9 has a bare one there."""
        self.assertEqual(holes(Gaps(self.tmp.name), "TWP", 187), [])
        with patch.dict(CASES, {("TWP", 187): Case()}):
            self.assertIn((2, 5), {r[2:4] for r in holes(Gaps(self.tmp.name), "TWP", 187)})

    def test_chain(self):
        """Chains, feelers and cords that stop past the 4:3 border, a few units across, at either end."""
        for n, cut in ((1039, {("slim", 3, 0, "left"), ("slim", 2, 10, "right")}),
                       (205, {("slim", 2, 0, "left"), ("slim", 2, 11, "right")})):
            with self.subTest(n=n):
                self.assertLessEqual(cut, set(self.found(n, Case())))
                self.assertFalse(cut & set(self.found(n)))

    def test_cut_in_its_own_smoke(self):
        """The right shoulder of Chaos Leo stops upright at 352, dark on dark. 4:3 ends at 320 and never shows it."""
        data = Archive("TWP", JP).read(658, own=True)
        kinds = {r[:3] + (r[5],) for r in self.checker.check("TWP", 658, data, data)}
        self.assertIn(("raw", 2, 3, "right"), kinds)

    def test_cut_inside_a_texture(self):
        """Shinn stops at 342 in the sheet, and a part of another drawing comes next. Only the
        enlargement keeps that out; the crates and hulls that are drawn with upright lines pass."""
        data = self.baker.bake("TWP", 860)[0]
        self.assertFalse([r for r in self.checker.check("TWP", 860, data) if r[0] == "seam"])
        disc = Archive("TWP", JP).read(860, own=True)
        kinds = {r[:3] + (r[5],) for r in self.checker.check("TWP", 860, disc, disc)}
        self.assertIn(("seam", 2, 4, "right"), kinds)

    def test_frontal_face_moved_aside(self):
        """17 and 153 look into the camera, 116 and 144 lean on a side of 4:3: only the first are told."""
        for n, view, told in ((17, "right", True), (17, "centre", False), (153, "left", True),
                              (153, "centre", False), (116, "right", False), (144, "right", False)):
            with self.subTest(n=n, view=view), self.undrawn("TCI", n), patch.dict(self.baker.views, {("TCI", n): VIEWS[view]}):
                data = self.baker.bake("TCI", n)[0]
                self.checker.start("TCI")
                self.checker.member, self.checker.original = n, None
                lib = self.checker.library(data, list(archive("TCI").resources(n, data)))
                self.assertEqual("aside" in {r[0] for r in self.checker.framing("TCI", n, lib)}, told)


class Spread(unittest.TestCase):
    def test_same_script_different_fill_width(self):
        """A change to the HUD depth list alone must schedule a comparison."""
        with TemporaryDirectory() as tmp:
            player = reference.Replay(tmp, JP)
            old, new = (0x81FF, 0x81E0, 0x819A), (0x81FF, 0x81E0)
            player.kept = old
            player.depths(old)
            archive = Archive("TWP", JP)
            stream = reference.fill_samples(player, new, archive, 17, 0)
            try:
                camera, clock, delta = next(r for r in stream if r[2])
                self.assertEqual((camera, clock), ((2, 1), 37))
                self.assertGreater(min(delta[-3:]), 0)
            finally:
                stream.close()
            self.assertEqual(tuple(player.limits), (*old, 0))

    def test_depths_of_a_program(self):
        """The chain as v0.5.3 has it, and a program without."""
        words = [0x8CAD0018, 0x3C0E0008, 0x35CE1FF0, 0x11AEFDD8, 0x25CEFE10, 0x11AEFDD6, 0x25CEFBA0, 0x11AEFDD6, 0x00C70019]
        self.assertEqual(script_assets.kept_in([0, *words, 0]), (0x81FF, 0x81E0, 0x819A))
        self.assertEqual(script_assets.kept_in([0] * 12), ())

    def test_panels_behind_three_pilots(self):
        """TWP 305: in the game the red panel ends at -142 and the picture on it at -106, for the squeeze left the
        panel as it was. With no such depth in the program the two end together."""
        for keeps, told in (((0x819A,), True), ((), False)):
            with TemporaryDirectory() as tmp, patch.object(check_wide_picture, "fills_kept", lambda: keeps):
                checker = Checker(tmp)
                checker.start("TWP")
                checker.member, checker.numbers, checker.places = 305, {}, {}
                lib = checker.library(*archive("TWP").file(305))
                self.assertEqual(any(r[:3] == ("spread", 3, 6) for r in checker.spread(lib)), told)


if __name__ == "__main__":
    unittest.main()
