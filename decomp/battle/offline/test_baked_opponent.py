"""Enemy-turn regression controls. No disc or emulator required."""
from dataclasses import replace
from struct import pack_into, unpack_from
import unittest

from baked_opponent import Duel, align_shot, displayed_fields, in_margin, ordered_fields, scanline_parity


class EnemyTurnTests(unittest.TestCase):
    def setUp(self):
        self.seed = bytearray(4256)
        self.weapons = bytearray(8 * 21 * 8)
        pack_into("<I", self.seed, 3328 + 276, 1)
        pack_into("<I", self.seed, 72 + 180, 1720)
        pack_into("<H", self.weapons, 8 * (21 * 6 + 2), 23)
        self.duel = Duel(6, 2, 5, 2, 3)

    def test_substitution_uses_actual_opponent(self):
        a = self.duel.prepare(self.seed, self.weapons, 23)
        b = replace(self.duel, defender=7).prepare(self.seed, self.weapons, 23)
        self.assertEqual([i for i in range(len(a)) if a[i] != b[i]], [264])
        self.assertEqual(unpack_from("<H", a, 264), (5,))
        self.assertEqual(unpack_from("<H", b, 264), (7,))
        self.assertEqual(unpack_from("<H", a, 264 + 1628), (6,))
        self.assertEqual(a[3332], 2)
        self.assertEqual(unpack_from("<I", a, 3328 + 276), (1,))
        self.assertEqual(self.seed[264], 0)

    def test_terrain_order_and_outcome(self):
        for mode in range(4):
            a = replace(self.duel, mode=mode).prepare(self.seed, self.weapons, 23)
            self.assertEqual((a[64 + 1608], a[64 + 1628 + 1608]), (not mode & 1, not mode & 2))
        for branch, outcome, damage, flags in (
            (1, 0, 123, [0, 1]), (2, 2, 0, [0, 0]), (3, 1, 0, [1, 0]), (4, 0, 1720, [0, 0])
        ):
            a = replace(self.duel, branch=branch).prepare(self.seed, self.weapons, 23)
            self.assertEqual(a[3392 + 17], outcome)
            self.assertEqual(unpack_from("<I", a, 3392 + 20), (damage,))
            self.assertEqual(list(a[3392 + 25:3392 + 27]), flags)

    def test_incompatible_sources_fail(self):
        for sample in (self.seed[:-1], self.seed + bytes(40), bytes(4256)):
            with self.assertRaises(ValueError):
                self.duel.prepare(sample, self.weapons, 23)
        with self.assertRaises(ValueError):
            self.duel.prepare(self.seed, self.weapons[:-1], 23)
        with self.assertRaises(ValueError):
            self.duel.prepare(self.seed, self.weapons, 21)
        for item in (dict(slot=-1), dict(slot=21), dict(mode=4), dict(branch=0),
                     dict(attacker=1), dict(defender=8), dict(defender=-1)):
            with self.assertRaises(ValueError):
                replace(self.duel, **item).prepare(self.seed, self.weapons, 23)

    def test_margin_is_directional_and_exclusive(self):
        for box in ((585, 284, 640, 322), (560, 0, 640, 448), (629, 321, 630, 322)):
            self.assertTrue(in_margin(box, "right"))
            self.assertFalse(in_margin(box, "left"))
        self.assertTrue(in_margin((0, 0, 80, 448), "left"))
        self.assertFalse(in_margin((0, 0, 81, 448), "left"))
        for box in ((559, 0, 640, 448), (620, 0, 641, 448), (580, 8, 580, 20), (600, 8, 640, 449)):
            self.assertFalse(in_margin(box, "right"))
        with self.assertRaises(ValueError):
            in_margin((0, 0, 10, 20), "either")

    def test_scanlines_follow_shot_origin_before_the_display_delay(self):
        for local, arms, clock, expected in ((606, 691, 0, 1), (606, 692, 0, 0),
                                            (957, 1053, 0, 0), (675, 750, 55, 1),
                                            (675, 749, 55, 0), (10, 9, 2, 1)):
            phase = scanline_parity((local, clock), (arms, clock))
            self.assertEqual(phase, expected)
            self.assertEqual((local + phase) & 1, arms & 1)

    def test_scanline_alignment_requires_a_known_matching_clock(self):
        for anchor in ((-1, 0), (0, -1), (0, 1), (True, 0), (0.5, 0), (0, None)):
            with self.assertRaises(ValueError):
                scanline_parity(anchor, (7, 0))
            with self.assertRaises(ValueError):
                scanline_parity((7, 0), anchor)

    def test_alignment_skips_surplus_loading_calls_using_the_contiguous_shot(self):
        # Two captured runs hit the same scene at the same local clocks.
        # Initial loading holds clock 0. The first exact match is at clock 1.
        cameras = {f: (1, 2, (f - 777) // 2) for f in range(777, 1101)}
        for start, phase in ((860, 1), (861, 0)):
            offset = start - 779
            pairs = {f + offset: f for f in range(779, 1101)}
            pairs[start - 2] = 778
            marks = {f + offset: cameras[f][2] for f in range(1057, 1101)}
            result = align_shot(cameras, pairs, marks, 2)
            self.assertEqual(result.phase, phase)
            self.assertEqual(result.origin, (779, start, 1))
            self.assertEqual(result.matched[0], (1057, start + 278, 140))
            self.assertEqual(len(result.matched), 44)

    def test_alignment_requires_the_same_clock_group_and_camera(self):
        cameras = {i: (1, 8, i // 2) for i in range(12)}
        pairs = {i + 4: i for i in range(12)}
        marks = {12: 4, 13: 4, 14: 5, 15: 5}
        self.assertEqual(align_shot(cameras, pairs, marks, 8).origin, (0, 4, 0))
        for altered in ((2, 8, 4), (1, 9, 4), (1, 8, 6), (1, 8, 1)):
            with self.assertRaises(ValueError):
                align_shot({**cameras, 9: altered}, pairs, marks, 8)
        for hole in (7, 11, 13):
            with self.assertRaises(ValueError):
                align_shot(cameras, {k: v for k, v in pairs.items() if k != hole}, marks, 8)
        for window in ({}, {12: 4}, {4: 0, 5: 0}, {12: 4, 14: 5}, {12: 4, 13: 5}):
            with self.assertRaises(ValueError):
                align_shot(cameras, pairs, window, 8)
        with self.assertRaises(ValueError):
            align_shot({i: cameras[i] for i in range(6, 12)}, pairs, marks, 8)

    def test_discontinuous_dispatch_offset_is_rejected_even_if_parity_is_equal(self):
        cameras = {i: (2, 4, min(i, 2)) for i in range(8)}
        pairs = {4: 0, 5: 1, 6: 2, 7: 5}
        with self.assertRaises(ValueError):
            align_shot(cameras, pairs, {5: 1, 6: 2, 7: 2}, 4)

    def test_delay_is_measured_in_fields(self):
        clocks = [71, 71, 72, 72, 72, 73, 73]
        self.assertEqual(ordered_fields(clocks)[4], (72, 2))
        changes = {(71, 0): "start", (72, 1): "hold", (72, 2): "last"}
        self.assertEqual(displayed_fields(clocks, changes, 1),
                         {(71, 1): "start", (72, 2): "hold", (73, 0): "last"})
        self.assertEqual(displayed_fields(clocks, changes, 0), changes)

    def test_missing_picture_never_becomes_a_pass(self):
        for marks, duration in (([0, 1], 1), ([0], 0), ([2, 1], 0), ([-1, 1], 0), ([0, 1], -1)):
            with self.assertRaises(ValueError):
                displayed_fields(marks, {(1, 0): None}, duration)
