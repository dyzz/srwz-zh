"""Reduced traces for cut handoffs, actor flashes and edge-only repairs."""
from dataclasses import replace
import unittest

import numpy as np

from baked_confinement import check_routes, region, windows
from baked_detached import Body, Mark, Pixels
from baked_edges import neighbors
from baked_edge_cause import explain
from baked_handoff import transfers
import baked_released as released
from baked_reentry import Presence, decode, describe, intervals

ZERO = Pixels(0, 0, 0, 0)


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.cam = {907: (1, 2, 94), 908: (1, 2, 94), 909: (1, 3, 0)}
        self.old = b"907,7956,130,0,120,28,1,0,-544.4916,67.0092,2,1"
        self.new = b"908,29668,130,0,120,28,0,0,-544.4916,67.0092,2,1"
        self.body = Body(29784, 7030352, 0, 136.87, 52, 41, Pixels(0, 0, 10577, 146))
        self.mark = Mark(908, 29668, 130, 0, 0, 0, -544.4916, 67.0092,
                         Pixels(204, 0, 0, 30), (self.body,))

    def test_61_next_header_keeps_old_position_for_one_field(self):
        self.assertEqual(list(transfers([self.old, self.new], self.cam)),
                         [(908, 29668, 7956, True, True, True)])
        self.assertEqual(self.mark.status(), "opposite")
        close = replace(self.body, x=-287)
        self.assertEqual(replace(self.mark, bodies=(close,)).status(), "owner")
        wing = replace(self.body, pixels=Pixels(1, 0, 0, 1))
        self.assertEqual(replace(self.mark, bodies=(wing,)).status(), "owner")

    def test_motion_without_identity_change_or_with_missing_sample(self):
        same = self.new.replace(b"29668", b"7956")
        self.assertFalse(list(transfers([self.old, same], self.cam)))
        later = self.new.replace(b"908,", b"909,")
        self.assertFalse(list(transfers([self.old, later], self.cam)))
        with self.assertRaises(ValueError):
            list(transfers([self.new, self.old], self.cam))

    def test_626_new_offset_same_role_and_changed_transform_at_cut(self):
        cam = {2641: (1, 5, 89), 2642: (1, 5, 89), 2643: (1, 6, 0)}
        old = b"2641,166916,130,128,130,20,0,0,401.8959,59.3815,1.6603,0.8301"
        new = b"2642,188316,130,128,130,20,0,0,-132.2504,9.1311,6.3091,1.0790"
        self.assertEqual(list(transfers([old, new], cam)), [(2642, 188316, 166916, False, False, True)])
        cam[2643] = (1, 5, 90)
        self.assertFalse(list(transfers([old, new], cam)))

    def test_nearby_foreground_is_evidence_only_and_cannot_hide_a_lead(self):
        raw = b"908,29668,0,0,61,125,148,2,302,55,281,201,44,0,0,0,0,0,0\n"
        marks = {(908, 29668): self.mark}
        part, = neighbors(raw, marks)
        self.assertEqual(part["pictures"]["high"], 44)
        self.assertEqual(self.mark.status(), "opposite")
        for bad in (b"", raw * 2, raw.replace(b"281,", b"303,"), raw.replace(b",0,0,61", b",1,0,61")):
            with self.assertRaises(ValueError):
                neighbors(bad, marks)


class ReleasedShadowTests(unittest.TestCase):
    clocks = {2642: (6, 5, 89)}
    wide = b"2642,51,7699552,166916,130,20,537,640,156,184,0,1193,123,124\nend,1\n"
    plain = b"2642,49,7699552,166916,130,20,610,640,156,184,0,165,0,15\nend,1\n"
    fixed = b"2642,51,7699552,168020,130,20,640,640,156,184,0,0,0,0\nend,1\n"

    def test_626_missing_parent_at_final_draw(self):
        w = released.decode(self.wide, self.clocks)
        p = released.decode(self.plain, self.clocks)
        hit, = released.compare(w, p, self.clocks)
        self.assertEqual((hit["clock"], hit["right"], hit["plain"], hit["previous"]),
                         (89, 1193, 165, 166916))
        fixed = released.decode(self.fixed, self.clocks)
        original = released.decode(self.plain.replace(b"166916", b"168020"), self.clocks)
        self.assertEqual(released.compare(fixed, original, self.clocks), [])
        self.assertEqual(released.compare(w, w, self.clocks)[0]["plain"], 1316)

    def test_same_address_can_be_used_twice(self):
        a = self.wide.splitlines()[0]
        b = a.replace(b",51,", b",58,").replace(b",166916,", b",-1,")
        rows = released.decode(a + b"\n" + b + b"\nend,2\n", self.clocks)
        self.assertEqual([v.previous for v in rows.values()], [166916, -1])
        with self.assertRaises(ValueError):
            released.compare(rows, released.decode(self.plain, self.clocks), self.clocks)

    def test_missing_clock_remains_visible_and_trace_must_be_complete(self):
        w, p = (released.decode(data, {}) for data in (self.wide, self.plain))
        self.assertEqual(released.compare(w, p, {})[0]["clock"], -1)
        for bad in (self.wide.splitlines()[0], self.wide.replace(b"end,1", b"end,2"),
                    self.wide.replace(b"1193", b"11930"), self.wide.replace(b"2642", b"0")):
            with self.assertRaises(ValueError):
                released.decode(bad, self.clocks)


class IsolatedActorTests(unittest.TestCase):
    def setUp(self):
        self.cam = {f: (1, 3, 146 + (f-2711)//2) for f in range(2711, 2727)}
        self.sample = Presence(2715, 607924, 7041104, 128, 1, 0, 4, 388.2014, 101.7844, 21, 3,
                               Pixels(0, 1150, 0, 159))

    def path(self):
        points = {}
        for f in self.cam:
            v = replace(self.sample, field=f)
            if f >= 2725:
                p = Pixels(0, 120, 6, 159)  # actual entrance at 153
            elif f == 2715:
                p = v.pixels
            elif 2713 <= f <= 2718:
                p = Pixels(0, 2, 0, 10)
            else:
                p = ZERO
            points[f, v.identity()] = replace(v, pixels=p)
        return points

    def test_674_isolate_flash_but_keep_scheduled_arrival(self):
        points = self.path()
        segment, = intervals(points, self.cam)
        self.assertEqual([p.field for p in segment], list(range(2713, 2719)))
        control = {k: replace(p, pixels=ZERO) for k, p in points.items()}
        report, = describe([segment], control, self.cam)
        self.assertEqual((report["first"], report["last"], report["added"], report["area"]),
                         (147, 149, 6, 1150))
        self.assertEqual(report["peak"], 2715)
        control[2715, self.sample.identity()] = self.sample
        report, = describe([segment], control, self.cam)
        self.assertEqual((report["added"], report["plain"]), (5, 1150))

    def test_two_exhaust_flashes_during_one_offscreen_turn(self):
        # SP 1015, scene 3. A whole clock of silence separates the two
        # returns. At 124 the part still exists but contributes no pixels.
        values = [(0, 0), (245, 142), (245, 145), (0, 0), (0, 0),
                  (411, 158), (411, 159), (109, 122), (110, 109),
                  (97, 60), (97, 54), (0, 0)]
        clocks, wide, plain = {}, {}, {}
        for f, (area, power) in enumerate(values, 808):
            clocks[f] = (2, 3, 119 + (f - 809) // 2)
            p = replace(self.sample, field=f, role=0, member=0, mode=3 if area or f == 819 else 0,
                        pixels=Pixels(0, area, 0, power))
            wide[f, p.identity()] = p
            plain[f, p.identity()] = replace(p, mode=0, pixels=ZERO)
        reports = describe(intervals(wide, clocks), plain, clocks)
        self.assertEqual([(r["first"], r["last"], r["peak"], r["added"], r["area"]) for r in reports],
                         [(119, 119, 810, 2, 245), (121, 123, 814, 6, 411)])
        self.assertFalse(list(intervals(plain, clocks)))

    def test_part_only_witness_and_full_pose_both_interrupt_an_edge_visit(self):
        # The centre of a clipped pose can be transparent even though
        # individual parts are visible well inside the original aperture.
        p = self.sample
        full = replace(p, pixels=Pixels(0, 2969, 13331, 213))
        witness = replace(p, mode=2, pixels=Pixels(0, 0, 8, 8))
        for point in (full, witness):
            self.assertFalse(point.absent())
            self.assertFalse(point.edge())
            values = self.path()
            values[p.field, p.identity()] = point
            self.assertFalse(list(intervals(values, self.cam)))

    def test_interior_claim_requires_enough_real_pixels_inside_the_aperture(self):
        def mark(left, middle, power):
            return Presence.parse(
                f"2715,607924,7041104,128,1,0,4,388.2,101.8,21,2,{left},0,{middle},{power}".encode())

        self.assertFalse(mark(0, 8, 8).edge())
        for row in ((193, 7, 120), (0, 12, 7), (0, 201, 128), (0, 0, 0)):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "interior proof"):
                mark(*row)

    def test_a_gap_must_be_measured_on_both_sides(self):
        for f in (2712, 2719):
            key = f, self.sample.identity()
            for replacement in (None, dict(mode=1), dict(node=17), dict(pixels=Pixels(0, 0, 2, 8))):
                points = self.path()
                p = points.pop(key)
                if replacement:
                    other = replace(p, **replacement)
                    points[f, other.identity()] = other
                self.assertFalse(list(intervals(points, self.cam)))

    def test_clock_reset_and_cut_end_the_interval(self):
        for change in ((1, 4, 0), (1, 3, 0), (2, 3, 148)):
            clocks = self.cam.copy()
            clocks[2716] = change
            self.assertFalse(list(intervals(self.path(), clocks)))

    def test_trace_footer_and_full_measurement(self):
        raw = b"2715,607924,7041104,128,1,0,4,388.2014,101.7844,21,3,0,1150,0,159\n"
        points = decode(raw + b"end,16,1\n", self.cam)
        self.assertEqual(points[2715, self.sample.identity()], self.sample)
        for bad in (raw, raw + b"end,16,2", raw * 2 + b"end,16,2",
                    raw.replace(b",21,3,", b",21,1,") + b"end,16,1"):
            with self.assertRaises(ValueError):
                decode(bad, self.cam)


class ConfinementTests(unittest.TestCase):
    def test_suppressing_a_ground_draw_must_explain_every_changed_pixel(self):
        a = np.full((2, 448, 640, 4), 128, dtype=np.uint8)
        b = a.copy()
        a[0, 291, 20:110, :3] = 64
        b[0, 291, :30, :3] = 64
        row = dict(field=1, clock=1, **region(a[0], b[0], "left"))
        answer = explain(a, b, "left", row)
        self.assertEqual((answer["outside"], answer["cleared_middle"]), (0, 30))
        b[:, 291, 560, :3] = 32
        with self.assertRaisesRegex(ValueError, "reproduce"):
            explain(a, b, "left", row)
        row.update(region(a[0], b[0], "left"))
        self.assertEqual(explain(a, b, "left", row)["outside"], 1)

    def test_877_horizontal_streak_is_a_failure_even_after_actor_disappears(self):
        control = np.zeros((448, 640, 4), dtype=np.uint8)
        changed = control.copy()
        changed[365, :41, 1] = 9
        changed[:, :, 3] = 255
        self.assertEqual(region(control, changed, "left")["outside"], 0)
        self.assertEqual(region(control, changed, "neither")["outside"], 41)
        changed[324, :, 0] = 174
        result = region(control, changed, "left")
        self.assertEqual((result["outside"], result["right"], result["center"]), (560, 80, 480))

    def test_one_pixel_is_enough_and_boundary_is_exclusive(self):
        before = np.zeros((448, 640, 4), dtype=np.uint8)
        after = before.copy()
        after[42, 560, 2] = 1
        self.assertEqual(region(before, after, "right")["outside"], 0)
        after[42, 559, 2] = 1
        self.assertEqual(region(before, after, "right")["outside"], 1)

    def test_allow_moved_offsets_but_not_slot_reuse_or_changed_clocks(self):
        route = b"527,674,758620,284,0,2,8,0,0,346,50\n"
        moved = route.replace(b"284,", b"394,").replace(b",50\n", b",7a\n")
        check_routes(route * 2, moved * 2)
        for new in (moved + route, moved, moved.replace(b",0,2,", b",1,2,") * 2):
            with self.assertRaises(ValueError):
                check_routes(route * 2, new)

    def test_history_includes_next_camera(self):
        clocks = {f: (1, 0 if f <= 5 else 1, f) for f in range(1, 13)}
        self.assertEqual(windows(clocks, 0, 5, 5), list(range(2, 9)))
        with self.assertRaises(ValueError):
            windows(clocks, 1, 5, 5)


if __name__ == "__main__":
    unittest.main()
