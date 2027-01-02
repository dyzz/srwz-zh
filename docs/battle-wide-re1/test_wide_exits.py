"""Terminal motion, including the pose the game may hold beyond the script."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from bake_wide_pieces import Baker
from check_wide_exits import Exits, report, reviewed, stop
from check_wide_picture import Checker
from script_assets import EDITION
from wide_player import archive, shot


class Stops(unittest.TestCase):
    def test_projection(self):
        def seen(offsets, sign):
            boxes = [(x, x + 35, 10, 29) for x in offsets]
            return stop(boxes[-1], len(boxes) - 1, sign, boxes.__getitem__)

        self.assertEqual(seen([250, 320, 356, 357, 356], 1), (2, 106))
        self.assertEqual(seen([-280, -370, -370], -1), (1, 90))
        self.assertEqual(seen([-600, -355, -355], -1), (1, -245))
        self.assertIsNone(seen([-280, -370, -370], 1))
        self.assertIsNone(seen([330, 337, 345, 345, 345], 1))
        self.assertIsNone(seen([230, 275, 332, 380], 1))
        self.assertIsNone(seen([350, 350, 350, 350], 1))

    def test_duration(self):
        self.assertFalse(report(12, 12, 7, 90))
        self.assertFalse(report(12, 13, 1, 90))
        self.assertTrue(report(12, 13, 7, 90))
        self.assertTrue(report(12, 14, 1, 90))

    def test_review(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "review.csv"
            header = "sp,sequence,side,first,last,parts,cells,left,right,top,bottom,travel,why\n"
            line = "10,2,left,32,41,2,83,4,14,10,20,218,beam\n"
            path.write_text(header + line)
            known = reviewed(path)
            self.assertIn((10, 2, "left", 32, 41, 2, 83, 4, 14, 10, 20, 218), known)
            self.assertNotIn((10, 2, "left", 32, 42, 2, 83, 4, 14, 10, 20, 218), known)
            path.write_text(header + line * 2)
            with self.assertRaises(ValueError):
                reviewed(path)


@unittest.skipUnless(EDITION == "sp", "SP animation numbers")
class TerminalShots(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.checker, cls.baker = Exits(tmp.name), Baker(tmp.name)

    def frames(self, n, data, j, a, z):
        b = self.baker
        b.start("TWP", n)
        lib = b.library(data, list(archive("TWP").resources(n, data)))
        for t, frame, view in b.play(lib, (2, j)):
            if a <= t <= z:
                b.look(view)
                yield t, shot(b.sc, frame, 0, 320).copy(), shot(b.sc, frame, 1).copy()

    def check_exit(self, n, j, first, last, side, start):
        key = "TWP", n
        before = self.baker.parked[key].copy()
        del before[2, j]
        with patch.dict(self.baker.parked, {key: before}):
            data, stats = self.baker.bake(*key)
        self.assertFalse(stats["too large"])
        self.assertIn((n, j, side, first, last), {r[:5] for r in self.checker.check(n, data)})
        baked, stats = self.baker.bake(*key)
        self.assertFalse(stats["too large"])
        self.assertNotIn(j, {r[1] for r in self.checker.check(n, baked)})
        old = list(self.frames(n, data, j, start - 2, last))
        changed = set()
        for (t, plain, wide), (u, after, new) in zip(old, self.frames(n, baked, j, start - 2, last), strict=True):
            self.assertEqual(t, u)
            np.testing.assert_array_equal(plain, after)
            if not np.array_equal(wide, new):
                changed.add(t)
        self.assertIn(last, changed)
        self.assertGreaterEqual(min(changed), start)

    def test_visibility_keys(self):
        from wide_files import same_picture
        from wide_tracks import DEFAULT, HIDDEN, WIDE, keys_at
        old = keys_at([0, 6], np.repeat(DEFAULT, 2))
        new = keys_at([0, 2, 6], np.repeat(DEFAULT, 3))
        new["s"]["b"][1] = WIDE

        def same(keys):
            return same_picture(old, keys, 8, self.baker.sc.c.sample_key)
        self.assertTrue(same(new))
        for field, value in (("x", 1), ("b", 0), ("b", HIDDEN | WIDE)):
            broken = new.copy()
            broken["s"][field][1] = value
            self.assertFalse(same(broken))
        for field, k, value in (("commands", 1, 1), ("time", 1, 0), ("time", 2, 5), ("time", 2, 8)):
            broken = new.copy()
            broken[field][k] = value
            self.assertFalse(same(broken))

    def test_split_turn(self):
        from check_split_turns import begin, curves, most
        n = 416
        data, _ = self.baker.bake("TWP", n)
        with TemporaryDirectory() as folder:
            begin(folder)
            with patch.object(archive("TWP"), "read", return_value=data):
                _, _, plays = curves((n, False))
            self.assertEqual(most(plays, plays), 1264)

    def test_rifle(self):
        # The runner holds the last pose long after the gun should be gone.
        self.check_exit(1252, 0, 118, 123, "right", 119)

    def test_opposite_side(self):
        self.check_exit(711, 0, 115, 121, "left", 116)

    def test_turnaround(self):
        # The other ship trades layers and comes back from beyond 16:9.
        self.check_exit(522, 1, 199, 207, "left", 200)

    def test_attached_ray(self):
        # The ray is still attached until the last clock.
        self.check_exit(676, 0, 337, 354, "right", 354)

    def test_earlier_passes(self):
        # The same machine pauses on both sides before its final exit.
        # Removing only the two earlier passes must still raise an alert.
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        c = Checker(tmp.name)
        n = 722
        key = "TWP", n
        raw = archive("TWP").read(n)
        earlier = deepcopy(self.baker.parked[key])
        for index in (0, 9):
            for clocks in earlier[2, index].values():
                for t in list(clocks):
                    if t < 250:
                        del clocks[t]
        with patch.dict(self.baker.parked, {key: earlier}):
            old, _ = self.baker.bake(*key)
        final, _ = self.baker.bake(*key)

        def waits(data):  # a short one is told as a tip that peeks or leaps
            return {(r[2], r[5]) for r in c.check(*key, data, raw) if r[0] in ("waits", "peek", "leap") and r[8] < 250}

        lost = {(j, side) for j in (0, 9) for side in ("left", "right")}
        # Match the list of applied displacements to each checked member.
        with patch.dict(c.parked, {key: earlier}):
            self.assertLessEqual(lost, waits(old))
        self.assertFalse(lost & waits(final))


class ShadowTiming(unittest.TestCase):
    @unittest.skipUnless(EDITION == "sp", "SP-only ground cameras")
    def test_leader_shadow_with_duplicate_escort_header(self):
        from types import SimpleNamespace
        from bake_wide_pieces import moving_ground_pushes
        from wide_cases import moving_shadows, push_at, unit_pushes

        # TWP 660 draws the leader's shadow with the same participant as
        # the second escort's. Track 7 follows 14 but must still name 13.
        kinds = [255] + [1] * 4 + [130] * 3 + [1] * 4 + [128] * 3
        data = bytearray(6 * len(kinds))
        for k, member in ((5, 1), (6, 2), (7, 2), (12, 1), (13, 2), (14, 0)):
            data[6 * k + 4:6 * k + 6] = bytes((1, member))
        sq = SimpleNamespace(length=208, seq={"cam": 1, "kinds": kinds, "data": data},
                             place=lambda t: (t - 1, t * 6, t * 6 + 6))
        shadows = moving_shadows()["TWP", 660]
        units = unit_pushes()["TWP", 660]
        self.assertEqual(set(shadows), {(2, j) for j in range(5, 9)})
        for j in range(5, 9):
            with self.subTest(camera=j):
                legs = shadows[2, j]
                self.assertEqual(legs, [(13, 7, 96, 174, -172, -172)])
                moves = units[2, j]
                self.assertEqual(moves[14], [(96, 103, "out", -172), (104, 174, "all", -172)])
                out = moving_ground_pushes(sq, moves, legs)
                self.assertEqual({k: v for k, v in out.items() if k != 7}, moves)
                for t in range(sq.length):
                    self.assertEqual(push_at(out[7], t), -172 if 96 <= t <= 174 else 0)

    def test_early_flash_preserves_reentry_and_original_participant(self):
        from types import SimpleNamespace
        from bake_wide_pieces import reentry_pushes
        from wide_cases import push_at
        data = bytearray(18)
        data[10:12] = bytes((1, 0))
        sq = SimpleNamespace(length=598, seq={"cam": 1, "kinds": [255, 128, 130], "data": data},
                             place=lambda t: (t - 1, t * 6, t * 6 + 6))
        original = {1: [(146, 147, "all", 40)], 2: [(147, 149, "all", -62)]}
        legs = [(1, 1, 0, 146, 146, 98, 98), (1, 1, 0, 147, 149, 196, 196),
                (1, 1, 0, 150, 151, 131, 65)]
        moves = deepcopy(original)
        out = reentry_pushes(sq, moves, legs)
        self.assertEqual(moves, original)
        self.assertEqual(out[2], original[2])
        self.assertEqual([push_at(out[1], t) for t in range(145, 154)], [0, 98, 196, 196, 196, 131, 65, 0, 0])
        for bad in ((1, 0, 153, 154, 4, 4), (1, 1, 151, 152, 5, 7), (2, 1, 8, 12, 3, 3),
                    (1, 1, 599, 600, 8, 8), (1, 1, 9, 9, 8, 9), (1, 1, 6, 8, 5, -5)):
            with self.assertRaises(ValueError):
                reentry_pushes(sq, original, [*legs, (*bad[:2], 0, *bad[2:])])
        with self.assertRaisesRegex(ValueError, "conflicting"):
            reentry_pushes(sq, original, [(1, 1, 0, 145, 146, -10, -20)])
        data[11] = 2
        with self.assertRaisesRegex(ValueError, "participant"):
            reentry_pushes(sq, original, legs)
        team = reentry_pushes(sq, original, [(1, 1, 2, 131, 147, 108, 108)])
        self.assertEqual([push_at(team[1], t) for t in (130, 131, 147, 148)], [0, 108, 108, 0])
        with self.assertRaisesRegex(ValueError, "track"):
            reentry_pushes(sq, original, [(1, 1, 3, 131, 147, 108, 108)])

    def test_moving_ground_keeps_stops_and_actor(self):
        from types import SimpleNamespace
        from bake_wide_pieces import moving_ground_pushes
        from wide_cases import push_at
        data = bytearray(18)
        data[10:12] = data[16:18] = b"\x01\x02"
        sq = SimpleNamespace(length=18, seq={"cam": 1, "kinds": [255, 129, 130], "data": data},
                             place=lambda t: (t - 1, t * 6, t * 6 + 6))
        before = {1: [(5, 12, "all", -60)], 2: [(9, 10, "all", -90)]}
        moves = deepcopy(before)
        legs = [(1, 2, 4, 6, -20, -60), (1, 2, 7, 12, -80, -80)]
        out = moving_ground_pushes(sq, moves, legs)
        self.assertEqual(moves, before)
        self.assertEqual(out[1], before[1])
        self.assertEqual([push_at(out[2], t) for t in range(3, 14)],
                         [0, -20, -40, -60, -80, -80, -90, -90, -80, -80, 0])
        for extra in ((1, 2, 0, 4, -30, -30), (1, 2, 13, 18, -25, -25),
                      (1, 2, 13, 13, 45, 50), (2, 1, 14, 17, 10, 10)):
            with self.assertRaises(ValueError):
                moving_ground_pushes(sq, moves, [*legs, extra])
        with self.assertRaisesRegex(ValueError, "conflicting"):
            moving_ground_pushes(sq, moves, [(1, 2, 8, 11, 24, 24)])
        data[17] = 3
        with self.assertRaisesRegex(ValueError, "participant"):
            moving_ground_pushes(sq, moves, legs)
        direct = [(0, 2, 1, 3, -20, -40)]
        with self.assertRaisesRegex(ValueError, "unexpected ground actor"):
            moving_ground_pushes(sq, moves, direct)
        data[16:18] = bytes(2)
        self.assertEqual(push_at(moving_ground_pushes(sq, moves, direct)[2], 2), -30)
        data[10:12] = bytes(2)
        with self.assertRaisesRegex(ValueError, "unexpected ground actor"):
            moving_ground_pushes(sq, moves, direct)

    @unittest.skipUnless(EDITION == "sp", "SP track numbers")
    def test_moving_ground_original_keys(self):
        from wide_cases import CASES, shadow_pushes
        slides = CASES["TWP", 1198].unit_slides
        stops = shadow_pushes()["TWP", 1198]
        for j in (3, 5, 6, 8, 9, 10):
            self.assertNotIn(5, stops[2, j])
            self.assertNotIn(32, slides[2, j, 5])
            self.assertEqual(slides[2, j, 5][33], -232)
        self.assertEqual(slides[2, 6, 5][139], -215)
        self.assertEqual(slides[2, 9, 5][137], -168)
        self.assertEqual(CASES["TWP", 227].unit_slides[2, 0, 34], {67: 0, 73: -42, 89: 0})

    @unittest.skipUnless(EDITION == "sp", "SP track numbers")
    def test_departure_without_an_actor_push(self):
        from wide_cases import moving_shadows, push_at, unit_pushes
        source = moving_shadows()["TWP", 626]
        # The actor has a later exit. The early shadow corrections must
        # work without inheriting a displacement from that separate exit.
        actor = unit_pushes()["TWP", 626][2, 3][8]
        self.assertEqual(push_at(actor, 144), 51)
        self.assertTrue(all(push_at(actor, t) == 0 for t in range(114)))
        self.assertIn((8, 5, 2, 30, -112, -112), source[2, 3])
        self.assertIn((55, 7, 87, 89, 172, 172), source[2, 5])

    @unittest.skipUnless(EDITION == "sp", "SP track numbers")
    def test_last_zoom_with_actor_and_shadow(self):
        from wide_cases import moving_shadows, push_at, unit_pushes
        actors, shadows = unit_pushes(), moving_shadows()
        for n in (611, 620):
            actor = actors["TWP", n][2, 7][8]
            self.assertTrue(all(push_at(actor, t) == 0 for t in range(119)))
            self.assertEqual([push_at(actor, t) for t in (119, 125, 126, 147, 148, 149, 150)],
                             [23, 161, 184, 184, 123, 61, 0])
            legs = shadows["TWP", n][2, 7]
            self.assertEqual([leg for leg in legs if leg[:2] == (8, 6)],
                             [(8, 6, 119, 147, 244, 244), (8, 6, 148, 149, 163, 81)])

    @unittest.skipUnless(EDITION == "sp", "SP track numbers")
    def test_two_flashes_in_one_offscreen_turn(self):
        from wide_cases import returning_units
        turns = returning_units()
        for n in (1015, 1018, 1021, 1024):
            for j, first in ((3, 119), (11, 104)):
                self.assertEqual(turns["TWP", n][2, j], [(4, 0, 0, first, first + 4, 76, 76)])

    def test_linked_pictures_and_ground_clear_together(self):
        from wide_cases import picture_pushes, shadow_pushes, push_at
        pictures, shadows = picture_pushes(), shadow_pushes()
        for j in (0, 8):
            tracks = pictures["TWP", 48][2, j]
            self.assertEqual(set(tracks), {42, 43, 69, 78, 79, 80, 81, 86})
            for offsets in tracks.values():
                self.assertEqual(offsets, dict.fromkeys(range(62, 68), (-108, 0)))
            ground = shadows["TWP", 48][2, j][5]
            self.assertEqual([push_at(ground, t) for t in (61, 62, 67, 68)], [0, -135, -135, 0])
        self.assertNotIn((2, 4), pictures["TWP", 48])

        a, b = (675, 684) if EDITION == "sp" else (658, 667)
        for n, j, start, low, h in ((a, 3, 114, 37, 4), (a, 4, 116, 37, 4),
                                    (a, 13, 116, 26, 5), (a, 14, 114, 26, 5), (b, 3, 119, 36, 3)):
            tracks = pictures["TWP", n][2, j]
            for i in range(low, low + 19):
                self.assertTrue(all(tracks[i][t] == (138, 0) for t in range(start, start + 16)))
                self.assertNotIn(start + 16, tracks[i])
            ground = shadows["TWP", n][2, j][h]
            self.assertEqual([push_at(ground, start + t) for t in (1, 2, 6, 7, 15, 16)],
                             [58, 76, 148, 166, 166, 0])

    def test_ground_holds_on_separate_terrain_branches(self):
        from wide_cases import moving_shadows, returning_units
        motion = moving_shadows()
        delta = 0 if EDITION == "sp" else 17
        first = 537 if EDITION == "sp" else 527
        for n, j, expected in (
                (1063 - delta, 2, (91, 6, 85, 108, -180, -180)),
                (862 - delta, 2, (0, 4, 0, 6, 128, 128)),
                (1068 - delta, 11, (45, 8, 68, 89, -120, -120)),
                (1068 - delta, 12, (45, 8, 68, 89, -120, -120)),
                (first, 1, (44, 7, 263, 269, -100, -100)),
                *((t - delta, 7, (9, 7, 64, 68, 144, 144)) for t in (1044, 1048, 1052))):
            with self.subTest(weapon=n, camera=j):
                self.assertEqual(motion["TWP", n][2, j], [expected])
                self.assertNotIn((2, j), returning_units().get(("TWP", n), {}))
        for j in (1, 3):
            self.assertIn((8, 3, 85, 109, -100, -100), motion["TWP", 1063 - delta][2, j])
        self.assertIn((24, 22, 67, 68, 68, 68), motion["TWP", 1044 - delta][2, 8])

    def test_exit_starts_when_the_horizontal_motion_stops(self):
        from wide_cases import picture_pushes
        cuts = picture_pushes()["TWP", 51]
        for j, start, gap in ((0, 121, 0), (4, 111, 8)):
            for idx in (75, 76, 78, 79, 80, 81):
                with self.subTest(camera=j, track=idx - gap):
                    clocks = cuts[2, j][idx - gap]
                    self.assertNotIn(start, clocks)
                    self.assertEqual(tuple(clocks[start + 1]), (-11, 0))
                    for t in range(start + 6, start + 17):
                        self.assertEqual(tuple(clocks[t]), (-62, 0))
                    self.assertNotIn(start + 17, clocks)

    def test_extended_departure_leaves_a_stationary_overlay(self):
        from push_wide_parked import moving_parts
        from wide_cases import picture_pushes

        def rect(x, y=0):
            return (0, 0, 0, 0, x, x + 22, y, y + 8)

        # In the middle frame a moving highlight returns over the line.
        frames = [(t, {"actor": rect(t * 8), "line": rect(11),
                       "glow": rect(11, int(t == 1))}, None) for t in range(3)]
        moves = {t: (set(shows), (t * 4, 0)) for t, shows, _ in frames}
        self.assertEqual(moving_parts(frames, "line", moves), moves)
        result = moving_parts(frames, "actor", moves)
        self.assertEqual(result, {t: ({"actor", "glow"}, (t * 4, 0)) for t in moves})
        self.assertIn("line", moves[2][0])
        n = 697 if EDITION == "sp" else 680
        line = picture_pushes()["TWP", n][2, 3][163]
        self.assertTrue(all(t not in line for t in range(160, 173)))
        self.assertEqual(tuple(line[173]), (22, 22))
        self.assertEqual(tuple(line[174]), (43, 43))
        self.assertTrue(all(tuple(line[t]) == (57, 57) for t in range(175, 183)))

    def test_alternate_finish_releases_the_right_foot(self):
        from wide_cases import returning_units
        moves = returning_units()["TWP", 61]
        # The first take uses unit-pushes.csv. Its track numbers differ.
        for other in (7, 8, 9, 10, 23):
            self.assertNotIn((2, other), moves)
        for camera, actor, start in ((20, 26, 72), (21, 6, 67), (22, 7, 114)):
            with self.subTest(camera=camera):
                self.assertEqual(moves[2, camera], [
                    (actor, 0, 0, start, start + 3, 20, 80)])

    def test_returning_actor_leaves_after_the_ground_only_interval(self):
        from wide_cases import returning_units
        first, second = (706, 756) if EDITION == "sp" else (689, 739)
        turns = returning_units()
        self.assertEqual(turns["TWP", first][2, 2], [
            (11, 0, 0, 92, 94, -24, -72),
            (11, 0, 0, 95, 100, -72, -72),
            (11, 0, 0, 101, 105, -60, -12)])
        for camera, index in ((2, 12), (6, 10), (10, 9)):
            with self.subTest(camera=camera, actor=index):
                self.assertEqual(turns["TWP", second][2, camera], [
                    (index, 0, 0, 104, 124, -112, -112),
                    (index, 0, 0, 125, 132, -100, -16)])

    def test_picture_departure_continues_through_the_pause(self):
        from wide_cases import picture_pushes
        moves = picture_pushes()
        first, second = (212, 697) if EDITION == "sp" else (203, 680)
        for camera, last in ((3, 60), (6, 62), (9, 62)):
            with self.subTest(weapon=first, camera=camera):
                piece = moves["TWP", first][2, camera][15]
                self.assertNotIn(42, piece)
                self.assertEqual(tuple(piece[43]), (-8, 0))
                self.assertEqual(tuple(piece[last]), (-103, 0))
                self.assertTrue(all(piece[t][0] < piece[t - 1][0] for t in range(44, 51)))
        piece = moves["TWP", second][2, 3][125]
        self.assertNotIn(160, piece)
        self.assertEqual(tuple(piece[161]), (7, -2))
        self.assertEqual(tuple(piece[182]), (96, -28))
        for t in range(162, 167):
            self.assertGreater(piece[t][0], piece[t - 1][0])
            self.assertLess(piece[t][1], piece[t - 1][1])

    def test_ground_prefix_releases_on_the_first_actor_clock(self):
        from wide_cases import push_at, shadow_pushes
        moves = shadow_pushes()
        for n, j, first in ((245 if EDITION == "sp" else 236, 5, 14), (151, 1, 71)):
            with self.subTest(weapon=n, camera=j):
                cuts = moves["TWP", n]
                self.assertEqual(set(cuts[2, j]), {6})
                self.assertEqual([push_at(cuts[2, j][6], t) for t in range(first + 10)],
                                 [100] * first + [0] * 10)
                self.assertNotIn(6, cuts.get((2, j + 1), {}))

    def test_alternate_cut_hides_only_the_shadow(self):
        from wide_cases import moving_shadows, push_at, shadow_pushes, returning_units
        key = "TWP", 706 if EDITION == "sp" else 689
        moves = shadow_pushes()[key]
        self.assertEqual(set(moves[2, 2]), {4})
        self.assertEqual([push_at(moves[2, 2][4], t) for t in range(60, 82)],
                         [0] + [100] * 12 + [0] * 9)
        # No actor displacement during the early shadow correction.
        self.assertTrue(all(a >= 92 for _, _, _, a, *_ in returning_units()[key][2, 2]))
        self.assertEqual(moving_shadows()[key][2, 3], [(17, 4, 61, 63, 144, 144)])
        self.assertEqual(returning_units()[key][2, 3],
                         [(17, 0, 0, 61, 69, 144, 144), (17, 0, 0, 70, 77, 128, 16)])

    def test_interrupted_cut_keeps_the_corner_clear(self):
        # The first flash is only one field. On clock 155 the same target
        # is already in the next composition and must be fully released.
        from wide_cases import returning_units
        n = 316 if EDITION == "sp" else 306
        rows = returning_units()["TWP", n]
        expected = {2: 11, 5: 11, 6: 13, 7: 13, 8: 11, 11: 11}
        self.assertEqual(set(rows), {(2, j) for j in expected})
        for j, actor in expected.items():
            self.assertEqual(rows[2, j], [
                (actor, 1, 0, 147, 147, -20, -20),
                (actor, 1, 0, 148, 148, -100, -100),
                (actor, 1, 0, 149, 154, -180, -180),
            ])

    def test_three_independent_ground_participants(self):
        from types import SimpleNamespace
        from bake_wide_pieces import TRI_GROUND_MOTION, moving_ground_pushes, triple_ground_pushes
        from wide_cases import push_at, unit_pushes
        # Ground 3 belongs to the first escort, 4 to the leader, 5 to
        # the second escort. Check every clock, including the neighbours.
        kinds = [255, 1, 1, 130, 130, 130, 129, 129, 129]
        data = bytearray(6 * len(kinds))
        for k, member in enumerate((1, 0, 2), 3):
            data[6 * k + 5] = data[6 * (k + 3) + 5] = member
        sq = SimpleNamespace(length=192, seq={"cam": 1, "kinds": kinds, "data": data},
                             place=lambda i: (i - 1, 6 * i, 6 * i + 6))
        expected = {2: {(3, 100): 12, (5, 104): 12, (4, 105): -50, (4, 106): -50,
                        **{(4, t): -64 for t in range(133, 144)}},
                    3: {(5, 74): 12}, 4: {(3, 27): 28, (3, 74): 56}}
        self.assertEqual(set(TRI_GROUND_MOTION), set(expected))
        for j in (0, 4):
            for n, clocks in expected.items():
                old = triple_ground_pushes(kinds, unit_pushes()["TRICMN", 3][2, j]) if n == 3 else {}
                new = moving_ground_pushes(sq, old, TRI_GROUND_MOTION[n])
                for k in range(3, 9):
                    for t in range(sq.length):
                        value = clocks.get((k, t), push_at(old.get(k, ()), t))
                        self.assertEqual(push_at(new.get(k, ()), t), value, (n, j, k, t))
        data[6 * 5 + 5] = 0
        with self.assertRaisesRegex(ValueError, "participant"):
            moving_ground_pushes(sq, {}, TRI_GROUND_MOTION[3])

    def test_triple_ground_departure(self):
        from bake_wide_pieces import triple_ground_pushes
        from wide_cases import push_at, unit_pushes
        kinds = [255, 1, 1, 130, 130, 130, 129, 129, 129]
        cameras = unit_pushes()["TRICMN", 3]
        for j in (0, 4):
            owner = cameras[2, j]
            before = deepcopy(owner)
            moved = triple_ground_pushes(kinds, owner)
            self.assertEqual(owner, before)
            self.assertEqual(moved[6], owner[6])
            self.assertEqual(set(moved) - set(owner), {3})
            for t in range(183):
                self.assertAlmostEqual(push_at(moved[3], t) / 200, push_at(owner[6], t) / 163)
            self.assertEqual(push_at(moved[3], 77), 200 / 12)
            self.assertEqual(push_at(moved[3], 173), 200)
            self.assertEqual(push_at(moved[3], 181), 25)
            with self.assertRaisesRegex(ValueError, "participants"):
                triple_ground_pushes(kinds[:3] + [129] * 6, owner)
            for unexpected in ({}, moved, {6: owner[6][:-1]}):
                with self.assertRaisesRegex(ValueError, "escort"):
                    triple_ground_pushes(kinds, unexpected)

    def test_second_departure(self):
        from push_wide_shadows import follow
        prior = {0: 115, 41: 115}
        shot = {t: -159 for t in range(227, 240)}
        body = {t: -min(137, (t - 230) * 40) for t in range(231, 240)}
        self.assertEqual(follow(body, prior), prior)
        self.assertEqual(follow(None, shot), shot)
        self.assertEqual(follow(body, shot), body)
        with self.assertRaises(ValueError):
            follow(body, {231: -90})
        with self.assertRaises(ValueError):
            follow(body, {t: 100 for t in shot})

    @unittest.skipUnless(EDITION == "sp", "SP camera numbers")
    def test_ground_tracks(self):
        from push_wide_shadows import EXITS, departures
        from wide_cases import picture_pushes, push_at, shadow_pushes
        shots = departures()
        self.assertEqual(len(shots), 5)
        shadows, pictures = shadow_pushes(), picture_pushes()
        for (n, j, track), (seed, first, last) in EXITS.items():
            with self.subTest(n=n):
                shadow = shadows["TWP", n][2, j][track]
                shot = shots[n, 2, j, track]
                self.assertTrue(shot)
                self.assertEqual(set(shot), set(range(first + 1, last + 1)))
                # Do not detach from the lit machine during the beam.
                for t in range(first - 10, first + 1):
                    self.assertEqual(push_at(shadow, t), 0)
                for t in shot:
                    x = pictures["TWP", n][2, j][seed][t][0]
                    self.assertAlmostEqual(push_at(shadow, t), x)
        self.assertEqual(push_at(shadows["TWP", 469][2, 2][4], 0), 115)

    def test_short_exit_with_a_held_last_pose(self):
        from push_wide_shadows import stopped_exit
        moves = {142: -56., 143: -111.5, 144: -167.}
        plans = {(2, 0, 30, 141): moves}
        params = dict(plans=plans, where=(2, 0, 3), clocks=np.arange(140, 145),
                      xs=np.array([-424., -432., -432., -432., -432.]),
                      ys=np.full(5, 40.), sizes=np.full(5, 2.), zooms=np.ones(5), units=[[]] * 5)
        self.assertEqual(stopped_exit(**params), moves)
        # The trailing edge of a wide shadow may still be visible after
        # the picture is clear. Scale travel, never advance its onset.
        short = {142: -12., 143: -36., 144: -48.}
        shot = stopped_exit(**(params | dict(plans={(2, 0, 30, 141): short}, zooms=np.full(5, .5))))
        self.assertEqual(shot, {142: -72.5, 143: -217.5, 144: -290.})
        for other in (dict(where=(3, 0, 3)), dict(clocks=np.arange(141, 146) + 1),
                      dict(clocks=np.array([140, 141, 142, 144, 144])),
                      dict(units=[[], [], [], [-405.], []]), dict(xs=-params["xs"]),
                      dict(xs=np.full(5, -550.)), dict(xs=np.full(5, -325.)),
                      dict(ys=np.full(5, 261.)), dict(sizes=np.zeros(5)),
                      dict(xs=np.array([-424., -426., -430., -434., -438.]))):
            with self.subTest(change=other):
                self.assertFalse(stopped_exit(**(params | other)))
        with self.assertRaises(ValueError):
            stopped_exit(**(params | dict(plans=plans | {(2, 0, 19, 141): moves | {144: -101.}})))

    def test_brief_shadows_follow_the_approved_exits(self):
        from wide_cases import picture_pushes, push_at, shadow_pushes
        from script_assets import sp_numbers
        # These stops range from two to seven clocks. The last clock in
        # 340/11 stays on screen for 165 fields in the measured battle.
        links = [(340, 0, 30, 3, 141, 144), (340, 11, 19, 4, 138, 145),
                 (469, 7, 81, 14, 139, 144), (711, 0, 33, 3, 115, 121),
                 (715, 0, 33, 3, 115, 121), (1068, 3, 75, 8, 130, 134),
                 (1121, 0, 16, 3, 115, 119), (1121, 4, 19, 3, 115, 119),
                 (1149, 1, 60, 2, 145, 147), (1252, 0, 64, 3, 118, 123),
                 (1252, 1, 47, 3, 118, 123), (1252, 2, 64, 3, 118, 123)]
        files = {sp: n for (name, n), (sp, _) in sp_numbers().items() if name == "TWP"}
        shadows, pictures = shadow_pushes(), picture_pushes()
        for sp, j, body, track, first, last in links:
            with self.subTest(sp=sp, shot=j):
                n = files[sp]
                ground = shadows["TWP", n][2, j][track]
                picture = pictures["TWP", n][2, j][body]
                self.assertEqual(push_at(ground, first), 0)
                gain = push_at(ground, last) / picture[last][0]
                self.assertGreaterEqual(gain, 1)
                # Piecewise integer endpoints are rounded by lines().
                for clock in range(first + 1, last + 1):
                    self.assertAlmostEqual(push_at(ground, clock), picture[clock][0] * gain, delta=2.5)
        self.assertGreaterEqual(push_at(shadows["TWP", files[340]][2, 11][4], 145), 165)
        self.assertLessEqual(push_at(shadows["TWP", files[1121]][2, 0][3], 119), -154)
        # The other mark in 469/2 is still moving. Keep its earlier exit as well.
        other = shadows["TWP", files[469]][2, 2][21]
        self.assertTrue(push_at(other, 1))
        self.assertFalse(push_at(other, 239))

    def test_shadow_cache_uses_values_and_preserves_order_of_legs(self):
        from collections import defaultdict
        from push_wide_shadows import unit_key
        a = [(1, 3, "out", -44), (4, 6, "all", -44)]
        b = [(7, 9, "in", -44)]
        first = defaultdict(lambda: defaultdict(list))
        second = defaultdict(lambda: defaultdict(list))
        first[2, 0][10] = a
        first[2, 0][11] = b
        second[2, 0][11] = b
        second[2, 0][10] = list(a)
        self.assertEqual(unit_key(first), unit_key(second))
        self.assertNotIn("0x", repr(unit_key(first)))
        second[2, 0][10].reverse()
        self.assertNotEqual(unit_key(first), unit_key(second))
        second[2, 0][10] = [a[0], (4, 6, "all", -45)]
        self.assertNotEqual(unit_key(first), unit_key(second))

class ReviewedHolds(unittest.TestCase):
    def test_guarded_boundaries(self):
        from wide_stops import Stop, add_mounts
        from push_wide_shadows import add_stops
        stop = Stop(15, 2, 4, 5, "in", 38, 6, 3, -540, -72)
        self.assertEqual(stop.near, 8)
        self.assertEqual(list(stop.shadow_lines()), [(0, 5, -72, -72), (6, 8, -72, -24)])
        stop.validate(38, -540, 1)
        for request in ((39, -540, 1), (38, -530, 1), (38, -540, 0)):
            with self.assertRaises(ValueError):
                stop.validate(*request)
        for add in (add_mounts, add_stops):
            rows = add([], [stop])
            self.assertEqual(len(rows), 2)
            with self.assertRaises(ValueError):
                add(rows, [stop])
        with self.assertRaises(ValueError):
            Stop(15, 2, 4, 5, "out", 38, 1, 3, -540, -72)

    def test_existing_key_for_rounding_sensitive_exit(self):
        from wide_stops import reviewed as holds
        from wide_cases import push_at, shadow_pushes
        from script_assets import sp_numbers
        # On the EE, intermediate keys on the 135..147 run would move
        # the 4:3 shadow by two pixels at clocks 140, 142 and 145.
        stop, = (s for s in holds("sp")[630] if s.sequence == 6)
        self.assertEqual((stop.shadow, stop.near, stop.full), (4, 147, 147))
        for (name, n), source in sp_numbers().items():
            if name == "TWP" and source == (630, "same"):
                rows = shadow_pushes()[name, n][2, 6][4]
                self.assertFalse(any(push_at(rows, t) for t in range(135, 147)))
                self.assertTrue(all(push_at(rows, t) == stop.push for t in range(147, 175)))
                break
        else:
            self.fail("missing mapped exit")

    def test_independent_launch_times(self):
        from push_wide_parked import staged, staged_move
        plans = staged("sp")[945]
        craft, rocket = plans[2, 4, 120], plans[2, 4, 31]
        self.assertGreater(staged_move(craft, 99), 0)
        self.assertEqual(staged_move(rocket, 47), 0)
        self.assertGreater(staged_move(rocket, 48), staged_move(rocket, 79))
        self.assertEqual(staged_move(rocket, 80), 0)
        self.assertEqual(staged_move(craft, 169), 0)
        self.assertEqual(staged_move(staged("sp")[59][2, 2, 9], 72), 0)

    def test_reappearing_plume(self):
        from wide_cases import picture_pushes
        n = 469 if EDITION == "sp" else 459
        moves = picture_pushes()["TWP", n]
        for j, first in ((1, 22), (2, 24)):
            for t in range(first, first + 4):
                part = moves[2, j][t]
                self.assertLess(part[236][0], -120)
                self.assertLess(part[237][1], 0)  # retain the original diagonal move
                self.assertLess(part[239][0], -120)

    def test_missing_clock_and_extra_layer(self):
        from check_wide_endpoints import differences, reviewed as endpoints
        table = endpoints()
        n = 663 if EDITION == "sp" else 649
        key = 1, "out"
        clock, keep = table[n][key]
        self.assertEqual(clock, 99)
        self.assertEqual(len(keep), 2)  # two moving fragments at ground level
        wanted = {key: (clock, keep)}
        self.assertFalse(differences(wanted, wanted))
        for actual in ({}, {key: (98, keep)}, {key: (99, keep + keep[:1])}):
            self.assertEqual(len(differences(wanted, actual)), 1)


class BakedEndpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from check_wide_endpoints import Endpoints, reviewed as endpoints
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.table = endpoints()
        cls.checker, cls.baker = Endpoints(folder.name), Baker(folder.name)

    def test_removed_motion_exposes_the_original_drawing(self):
        from check_wide_endpoints import differences
        # The controls remove the displacement from the same baked shot.
        # Count the visible layer after occlusion, including a moving last pose.
        for sp, original, j, edge in ((579, 569, 1, "in"), (945, 928, 4, "in"),
                                      (976, 959, 4, "out"), (663, 649, 1, "out")):
            n = sp if EDITION == "sp" else original
            with self.subTest(twp=n, camera=j):
                key = "TWP", n
                want = {(j, edge): self.table[n][j, edge]}
                before = self.baker.parked[key].copy()
                del before[2, j]
                with patch.dict(self.baker.parked, {key: before}):
                    data, stats = self.baker.bake(*key)
                self.assertFalse(stats["too large"])
                broken = self.checker.check(n, data, want)
                self.assertGreater(len(broken[j, edge][1]), len(want[j, edge][1]))
                data, stats = self.baker.bake(*key)
                self.assertFalse(stats["too large"])
                self.assertFalse(differences(want, self.checker.check(n, data, want)))

    def test_last_pose_of_the_three_entries(self):
        from check_wide_fragments import Fragments, reviewed as clear
        n = 535 if EDITION == "sp" else 525
        key = "TWP", n
        windows = clear()[n]
        old = deepcopy(self.baker.parked[key])
        for j, tr in ((9, 28), (11, 136)):
            del old[2, j][tr][41]
        with TemporaryDirectory() as folder:
            checker = Fragments(folder)
            with patch.dict(self.baker.parked, {key: old}):
                partial, _ = self.baker.bake(*key)
            sampled, found = checker.check(n, partial, windows)
            self.assertEqual(sampled, 21)
            self.assertEqual([(r[0], r[3], *r[-5:]) for r in found],
                             [(j, 41, 638, 640, 293, 311, 12) for j in (9, 11)])
            self.assertEqual(checker.check(n, self.baker.bake(*key)[0], windows), (21, []))

    def test_launch_at_upper_right_waits_until_21(self):
        from check_wide_fragments import Fragments, reviewed as clear
        with TemporaryDirectory() as folder:
            checker = Fragments(folder)
            for n in ((797, 801, 805) if EDITION == "sp" else (780, 784, 788)):
                with self.subTest(n=n):
                    key = "TWP", n
                    old = deepcopy(self.baker.parked[key])
                    for j, tracks in ((1, (109, 113)), (2, (95, 99)), (3, (85, 89))):
                        for tr in tracks:
                            self.assertEqual(tuple(old[2, j][tr].pop(20)), tuple(old[2, j][tr][19]))
                    with patch.dict(self.baker.parked, {key: old}):
                        premature, _ = self.baker.bake(*key)
                    sampled, findings = checker.check(n, premature, clear()[n])
                    self.assertEqual(sampled, 12)
                    self.assertEqual([(r[0], r[3], *r[-5:]) for r in findings],
                                     [(1, 20, 604, 640, 0, 18, 409), (2, 20, 604, 640, 0, 18, 409),
                                      (3, 20, 604, 640, 0, 19, 419)])
                    self.assertEqual(checker.check(n, self.baker.bake(*key)[0], clear()[n]), (12, []))

    def test_two_frozen_tips(self):
        from check_wide_fragments import Fragments, reviewed as clear
        n = 995 if EDITION == "sp" else 978
        key = "TWP", n
        windows = clear()[n]
        old = deepcopy(self.baker.parked[key])
        for track in (28, 38):
            del old[2, 11][track]
        with TemporaryDirectory() as folder:
            checker = Fragments(folder)
            with patch.dict(self.baker.parked, {key: old}):
                broken, stats = self.baker.bake(*key)
            self.assertFalse(stats["too large"])
            sampled, rows = checker.check(n, broken, windows)
            self.assertEqual(sampled, 8)
            self.assertEqual(sorted((r[3], r[6], *r[-5:]) for r in rows),
                             [(t, *tip) for t in range(90, 98) for tip in
                              [(37, 639, 640, 176, 183, 7), (47, 629, 640, 220, 244, 184)]])
            data, stats = self.baker.bake(*key)
            self.assertFalse(stats["too large"])
            self.assertEqual(checker.check(n, data, windows), (8, []))

    def test_single_clock_exhaust_return(self):
        from check_wide_fragments import Fragments, reviewed as clear
        cases = ((472, 2, 35), (489, 1, 36)) if EDITION == "sp" else ((462, 2, 35), (479, 1, 36))
        with TemporaryDirectory() as folder:
            checker = Fragments(folder)
            for n, j, track in cases:
                with self.subTest(twp=n, camera=j):
                    key = "TWP", n
                    windows = clear()[n]
                    old = deepcopy(self.baker.parked[key])
                    # Removing just one clock uncovered six columns. The
                    # padded texture was too large for the survey filter.
                    del old[2, j][track][167]
                    actor = deepcopy(self.baker.pushes[key])
                    actor[2, j][4] = [(168, 168, "out", -104), (169, 170, "all", -104)]
                    with patch.dict(self.baker.parked, {key: old}), patch.dict(self.baker.pushes, {key: actor}):
                        broken, stats = self.baker.bake(*key)
                    self.assertFalse(stats["too large"])
                    sampled, rows = checker.check(n, broken, windows)
                    self.assertEqual(sampled, 5)
                    self.assertEqual([(r[0], r[3], *r[-5:]) for r in rows],
                                     [(j, 167, 0, 6, 276, 345, 141)])
                    data, stats = self.baker.bake(*key)
                    self.assertFalse(stats["too large"])
                    self.assertEqual(checker.check(n, data, windows), (5, []))

    @unittest.skipUnless(EDITION == "sp", "SP camera and part numbers")
    def test_clamped_child_and_detached_piece(self):
        from dataclasses import replace
        from check_wide_fragments import CLEAR, Fragments, Window
        from wide_cases import CASES
        with TemporaryDirectory() as tmp:
            checker = Fragments(tmp)
            for n, j, t in ((1117, 0, 76), (1126, 0, 222), (1126, 2, 150), (1139, 3, 390)):
                with self.subTest(file=n, camera=j, clock=t):
                    region = next(w for w in CLEAR[n] if w.camera == j)
                    self.assertLessEqual(region.first, t)
                    self.assertGreaterEqual(region.last, t)
                    window = [region._replace(first=t, last=t)]
                    key = "TWP", n
                    if j == 2:
                        # Keep the split for camera 3. Drop only the mask on
                        # the shared child waiting behind the close-up.
                        fault = patch.dict(CASES, {key: replace(CASES[key], offstage={})})
                    else:
                        partial = self.baker.parked[key].copy()
                        del partial[2, j]
                        fault = patch.dict(self.baker.parked, {key: partial})
                    with fault:
                        before, stats = self.baker.bake(*key)
                    self.assertFalse(stats["too large"])
                    seen, fragments = checker.check(n, before, window)
                    self.assertEqual(seen, 1)
                    self.assertTrue(fragments)
                    baked, stats = self.baker.bake(*key)
                    self.assertFalse(stats["too large"])
                    self.assertEqual(checker.check(n, baked, window), (1, []))
            with self.assertRaisesRegex(ValueError, "missing clock"):
                checker.check(n, baked, [Window(3, 391, 391, 0, 40, 40, 192)])

    @unittest.skipUnless(EDITION == "sp", "SP camera and part numbers")
    def test_blinking_lamp(self):
        # The blink is just inside the old frame. Its light follows the
        # arriving actor for one clock and is not a second projectile.
        key = "TWP", 706
        moves = deepcopy(self.baker.parked[key])
        lamp = moves[2, 1].pop(34)
        self.assertEqual(list(lamp), [11])
        np.testing.assert_array_equal(lamp[11], moves[2, 1][33][11])
        with patch.dict(self.baker.parked, {key: moves}):
            before, _ = self.baker.bake(*key)
        baked, _ = self.baker.bake(*key)

        def frames(data):
            b = self.baker
            b.start(*key)
            lib = b.library(data, list(archive("TWP").resources(706, data)))
            result = {}
            for t, frame, view in b.play(lib, (2, 1)):
                if t > 12:
                    break
                if t >= 10:
                    b.look(view)
                    for mode, half in ((0, 320), (1, 1280 / 3)):
                        result[t, mode] = shot(b.sc, frame, mode, half, height=448).copy()
            return result
        old, new = frames(before), frames(baked)
        self.assertEqual(len(old), 6)
        self.assertEqual([k for k in old if not np.array_equal(old[k], new[k])], [(11, 1)])

    @unittest.skipUnless(EDITION == "sp", "SP camera and part numbers")
    def test_leaving_ray_is_not_extended_during_fire(self):
        key = "TWP", 862
        parked = self.baker.parked[key].copy()
        del parked[2, 5]
        with patch.dict(self.baker.parked, {key: parked}):
            before, _ = self.baker.bake(*key)
        baked, _ = self.baker.bake(*key)

        def poses(data):
            b = self.baker
            b.start(*key)
            lib = b.library(data, list(archive("TWP").resources(862, data)))
            result = {}
            for t, frame, view in b.play(lib, (2, 5)):
                if t in (175, 190, 199, 215):
                    b.look(view)
                    result[t] = shot(b.sc, frame, 1).copy()
            return result
        old, new = poses(before), poses(baked)
        self.assertEqual(len(old), 4)
        self.assertEqual([k for k in old if not np.array_equal(old[k], new[k])], [215])
