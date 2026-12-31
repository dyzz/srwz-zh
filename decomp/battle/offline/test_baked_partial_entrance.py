import gzip
import struct
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from baked_detached import Pixels
from baked_partial_entrance import cached, describe, evaluate, natural_rear, pauses, waiting_entries
from baked_reentry import Presence
from baked_review import digest


class PartialEntranceTests(unittest.TestCase):
    def setUp(self):
        self.points = [Presence(i, 156596, 7069776, 128, 1, 2, 6, 664., -48., 65, 2,
                                Pixels(0, 0, 46, 127)) for i in range(733, 759)]
        self.clocks = {p.field: (6, 4, 3 + (p.field - 733) // 2) for p in self.points}

    def test_sliver_is_not_clear(self):
        # A narrow gun tip contributes to the original aperture. A hull is
        # visible in the margin before the camera starts moving.
        self.assertFalse(any(p.edge() for p in self.points))
        run, = pauses(self.points, self.clocks)
        s = describe(run, self.clocks)
        self.assertEqual((s["first"], s["last"], s["count"], s["witness"]), (3, 15, 26, 26))
        self.assertIsNone(s["measured_edge"])
        wide, plain = self.pair()
        r = evaluate(s, wide, plain)
        self.assertEqual((r["stronger"], r["missing_in_plain"]), (26, 0))
        self.assertEqual((r["peak"]["plain"], r["peak"]["wide"]), (66, 3002))

    def pair(self):
        def view(pixels):
            return {(p.field, p.identity()): replace(p, mode=3, pixels=pixels) for p in self.points}
        return view(Pixels(0, 2954, 48, 157)), view(Pixels(0, 66, 0, 120))

    def test_existing_subject_is_not_a_new_hull(self):
        d = describe(self.points, self.clocks)
        wide, _ = self.pair()
        self.assertEqual(evaluate(d, wide, wide)["stronger"], 0)

    def test_stationary_prefix_before_normal_entry(self):
        # The last two margin fields are already in motion. The actor
        # reaches the middle on the next field; it never vanishes.
        points, clocks = {}, {}
        for i in range(39):
            f = 687 + i
            p = replace(self.points[0], field=f, x=-426 if i < 36 else -386 if i < 38 else -346,
                        mode=3, pixels=Pixels(847, 0, 0, 127) if i < 38 else Pixels(854, 0, 3, 145))
            points[f, p.identity()] = p
            clocks[f] = (6, 1, i // 2)
        item, = waiting_entries(points, clocks)
        self.assertEqual((item["first"], item["last"], item["count"], item["entry_end"]),
                         (0, 17, 36, 724))
        moving = {k: replace(p, x=-426 + (p.field - 687) // 2 * 10) for k, p in points.items()}
        self.assertFalse(list(waiting_entries(moving, clocks)))
        control = {k: replace(p, mode=0, pixels=Pixels(0, 0, 0, 0)) for k, p in points.items()}
        self.assertEqual(evaluate(item, points, control)["missing_in_plain"], 36)

    def test_never_join_entry_across_a_cut(self):
        pts = {(p.field, p.identity()): replace(p, mode=3, pixels=Pixels(40, 0, 0, 99))
               for p in self.points}
        last = self.points[-1]
        pts[last.field, last.identity()] = last
        clocks = self.clocks.copy()
        clocks[last.field] = (7, 5, 0)
        self.assertFalse(list(waiting_entries(pts, clocks)))

    def test_missing_or_sampled_original_is_an_error(self):
        d = describe(self.points, self.clocks)
        w, p = self.pair()
        k = next(iter(p))
        del p[k]
        with self.assertRaises(ValueError):
            evaluate(d, w, p)
        p[k] = self.points[0]
        with self.assertRaises(ValueError):
            evaluate(d, w, p)

    def test_held_clock_and_mirrored_position(self):
        # Only the sign of a measured position changes. No image is mirrored.
        pts = [replace(p, x=-664., mode=3, pixels=Pixels(460, 0, 24, 127)) for p in self.points]
        clocks = dict.fromkeys(self.clocks, (6, 4, 0))
        run, = pauses(pts, clocks)
        self.assertEqual(describe(run, clocks)["measured_edge"], 460)
        self.assertEqual(len(run), 26)

    def test_no_join_across_unobserved_field_or_recycled_slot(self):
        self.assertFalse(list(pauses(self.points[:3] + self.points[4:7], self.clocks)))
        for change in (dict(node=123), dict(tag=200), dict(slot=5), dict(member=0), dict(role=0)):
            pts = self.points[:3] + [replace(p, **change) for p in self.points[3:6]]
            self.assertFalse(list(pauses(pts, self.clocks)))

    def test_motion_or_switch_is_not_a_hold(self):
        pts = [replace(p, x=p.x - i * 8) for i, p in enumerate(self.points)]
        self.assertFalse(list(pauses(pts, self.clocks)))
        for changed in ((7, 4, 4), (6, 5, 4), (6, 4, 0)):
            clocks = self.clocks.copy()
            clocks[736] = changed
            self.assertFalse(list(pauses(self.points[:5], clocks)))

    def test_nearby_ordinary_target_does_not_contribute(self):
        for mode, pixels in ((0, Pixels(0, 0, 0, 0)), (1, Pixels(0, 0, 0, 0)),
                             (3, Pixels(0, 0, 160, 54)), (3, Pixels(0, 445, 0, 91))):
            pts = [replace(p, mode=mode, pixels=pixels) for p in self.points]
            self.assertFalse(list(pauses(pts, self.clocks)))

    def test_sealed_trace_and_bad_counts(self):
        with TemporaryDirectory() as tmp:
            src = Path(tmp)
            row = {"end": 1, "frames": 26, "artifacts": {},
                   "inputs": {"format": 23, "edge_cache": True, "ground": True}}

            def save(key, text):
                blob = gzip.compress(text.encode())
                (src / key).write_bytes(blob)
                row["artifacts"][key] = digest(blob)

            save("roots.csv.gz", "".join(f"{f},6,4,{t},-1,-1,9418,{t},61\n"
                                          for f, (_, _, t) in self.clocks.items()))
            text = "".join(f"{f},156596,7069776,128,1,2,6,664,-48,65,2,0,0,46,127\n"
                           for f in self.clocks)
            save("bodies.csv.gz", text + "end,26,26\n")
            total, hits = cached(src, row)
            self.assertEqual((total, len(hits), hits[0]["count"]), (26, 1, 26))
            save("bodies.csv.gz", text + "end,26,25\n")
            with self.assertRaises(ValueError):
                cached(src, row)
            (src / "bodies.csv.gz").write_bytes(b"not sealed")
            with self.assertRaises(ValueError):
                cached(src, row)


class NormalTeamTests(unittest.TestCase):
    @staticmethod
    def team(size, side, rear):
        data = bytearray(size)
        base = 80 if size == 4296 else 64
        turn = base + 3264
        team = base + 1628 * (side ^ 1)
        for offset, value in ((turn + 276, side), (turn + 268, 3), (team + 1620, 3)):
            struct.pack_into("<I", data, offset, value)
        data[turn + 64:turn + 160:32] = bytes((2, 0, 1))
        struct.pack_into("<h", data, team + 600, rear)
        return data

    def test_only_rear_changes(self):
        for size, wide, ordinary in ((4296, 327, 810), (4256, 305, 754)):
            for side in (0, 1):
                current = self.team(size, side, wide)
                donor = self.team(size, side, ordinary)
                donor[7] = 5
                out, rear = natural_rear(current, donor, wide)
                self.assertEqual(rear, ordinary)
                self.assertEqual(out, self.team(size, side, ordinary))
                self.assertEqual(current, self.team(size, side, wide))
                self.assertEqual(donor[7], 5)

    def test_invalid_donor(self):
        current = self.team(4296, 0, 327)
        for size, side, rear in ((4256, 0, 754), (4296, 1, 810), (4296, 0, -1)):
            with self.assertRaises(ValueError):
                natural_rear(current, self.team(size, side, rear), 327)
        for offset in (3344 + 268, 3344 + 64, 80 + 1628 + 1620):
            donor = self.team(4296, 0, 810)
            donor[offset] = 1
            with self.assertRaises(ValueError):
                natural_rear(current, donor, 327)
        with self.assertRaises(ValueError):
            natural_rear(current, current, 305)


if __name__ == "__main__":
    unittest.main()
