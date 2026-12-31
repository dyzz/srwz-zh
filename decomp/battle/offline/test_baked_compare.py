"""Trace alignment without a game image or emulator."""
import gzip
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from baked_compare import align, camera_phase, compare, display_support, fields, hold_deltas


class HoldDeltas(TestCase):
    def test_only_unpaired_tails_count(self):
        a = fields([(5, 1, 4), (6, 1, 4), (7, 1, 5), (8, 1, 4)])
        b = fields([(16, 1, 4), (17, 1, 5), (18, 1, 5), (19, 1, 4)])
        x, y = hold_deltas(a, b)
        self.assertEqual((x["offline_only"], x["observed_only"]), ([6], []))
        self.assertEqual((y["offline_only"], y["observed_only"]), ([], [18]))
        self.assertTrue(x["continuous"] and y["continuous"])
        self.assertEqual(hold_deltas(a, a), [])
        _, pairs = align(a, b)
        self.assertEqual(set(a) - set(pairs.values()), {6})
        self.assertEqual(set(b) - set(pairs), {18})

    def test_missing_display_field_is_kept_as_a_gap(self):
        a = fields([(2, 5, 7), (4, 5, 7)])
        b = fields([(5, 5, 7)])
        row, = hold_deltas(a, b)
        self.assertFalse(row["continuous"])
        self.assertEqual(row["offline_only"], [4])

    def test_different_child_and_empty_traces_cannot_be_duration_only(self):
        a = fields([(1, 2, 3), (1, 2, 3)])
        b = fields([(1, 2, 3)])
        for left, right in [(a, b), (a, {}), ({}, {})]:
            with self.assertRaises(ValueError):
                hold_deltas(left, right)


class CameraPhase(TestCase):
    def setUp(self):
        self.rows = [[t, t // 2, 1.0 / (t + 1)] for t in range(10)]
        self.window = [5, 6, 7]

    def test_match_independent_of_absolute_field(self):
        reference = camera_phase(self.rows, self.window, origin=101)
        other = [[t + 3, *values] for t, *values in self.rows]
        self.assertEqual(reference, camera_phase(other, [8, 9, 10], origin=98))
        self.assertNotEqual(reference, camera_phase(other, [8, 9, 10], origin=99))

    def test_preceding_line_history_is_part_of_the_key(self):
        changed = [row[:] for row in self.rows]
        changed[2][-1] += 0.015625
        for history, expected in [(3, False), (0, True)]:
            a, b = (camera_phase(rows, self.window, origin=0, history=history)
                    for rows in (self.rows, changed))
            self.assertEqual(a == b, expected)

    def test_extra_wait_with_identical_clocks(self):
        a, b = (camera_phase(self.rows, self.window, origin=t) for t in [175, 176])
        self.assertEqual(a[1], b[1])
        self.assertNotEqual(a[0], b[0])

    def test_incomplete_or_ambiguous_fields_cannot_match(self):
        for rows in (self.rows[:7], self.rows[3:], self.rows[:5] + self.rows[4:],
                     self.rows[:5] + [[5, 0]], self.rows[:5] + [[5, 0, float("nan")]]):
            with self.assertRaises(ValueError):
                camera_phase(rows, self.window, origin=0)
        for window in ([], [0, 1], [5, 7], [6, 5], [5, 5], [5, True]):
            with self.assertRaises(ValueError):
                camera_phase(self.rows, window, origin=0)


class Display(TestCase):
    def test_only_matching_dispatches_reach_the_raw_capture(self):
        calls = [(10, 2, 9, 91), (11, 2, 9, 92), (12, 7, 9, 93),
                 (12, 2, 8, 93), (19, 2, 9, 101), (20, 2, 9, 102)]
        direct = display_support(calls, [(2, 9, 92, 101)], adaptive=False)
        self.assertEqual(direct, {12: [(0, 11, 92, 0)], 20: [(0, 19, 101, 0)]})

    def test_no_interpolation_across_pauses(self):
        calls = [(1, 2, 0, 16), (2, 2, 0, 16), (8, 2, 0, 17)]
        history = display_support(calls, [(2, 0, 16, 17)])
        self.assertEqual(sorted(history), [2, 3, 4, 5, 6, 9, 10, 11, 12])
        self.assertEqual(history[3], [(0, 1, 16, 1), (0, 2, 16, 0)])
        self.assertEqual(history[6], [(0, 2, 16, 3)])

    def test_keep_multiple_sources_on_one_field(self):
        calls = [(9, 2, 1, 7), (9, 2, 2, 12), (9, 2, 2, 12)]
        history = display_support(calls, [(2, 2, 10, 12), (2, 1, 7, 7)])
        self.assertEqual(history[11], [(1, 9, 7, 1), (0, 9, 12, 1), (0, 9, 12, 1)])
        self.assertEqual(display_support([], [(2, 2, 10, 12)]), {})

    def test_invalid_fields_cannot_explain_a_difference(self):
        for calls, spans in [
                ([], [(2, 3, 8, 7)]), ([], [(2, 3, -2, 4)]),
                ([(-1, 2, 0, 7)], []), ([(1, 2, 0, -1)], []),
                ([(1, 2, 0, 7), (0, 2, 0, 8)], []), ([(1, 2, 0, 0.5)], [])]:
            with self.assertRaises(ValueError):
                display_support(calls, spans)


class Dispatch(TestCase):
    def test_field_ids_can_shift_and_holds_can_differ(self):
        offline = fields([(3, 10, 1), (4, 10, 1), (5, 10, 2), (6, 10, 1)])
        vm = fields([(33, 10, 1), (34, 10, 2), (35, 10, 2), (36, 10, 1)])
        counts, paired = align(offline, vm)
        self.assertTrue(counts["same_runs"])
        self.assertEqual(counts["matched_runs"], 3)
        self.assertEqual(paired, {33: 3, 34: 5, 36: 6})
        self.assertEqual(counts["observed_fields"], 4)

    def test_same_camera_different_child(self):
        prefix = [(5, 10, 2), (5, 11, 2)]
        predicted = fields(prefix + [(6, 10, 3), (6, 11, 7), (7, 10, 4)])
        observed = fields(prefix[::-1] + [(6, 10, 3), (6, 11, 6), (7, 10, 4)])
        counts, paired = align(predicted, observed)
        self.assertFalse(counts["same_runs"])
        self.assertEqual(paired, {5: 5, 7: 7})
        extra = fields(prefix + [(5, 11, 2)])
        self.assertFalse(align(fields(prefix), extra)[1])

    def test_no_silent_sort_or_empty_success(self):
        for entries in ([], [(2, 1, 2), (1, 1, 1)], [(3, -1, 0)]):
            with self.assertRaises(ValueError):
                fields(entries)

    def test_receipts(self):
        with TemporaryDirectory() as tmp:
            offline, observed = Path(tmp) / "offline", Path(tmp) / "observed"
            offline.mkdir()
            observed.mkdir()
            rows = gzip.compress(b"70,122,234,138,8,2,0,0,0,60,0\n")
            (offline / "routes.csv.gz").write_bytes(rows)
            (offline / "receipt.json").write_text(json.dumps(dict(
                n=122, end=1, edition="sp", owner=7, mode="simple", calls=1, weapon="fixture",
                artifacts={"routes.csv.gz": sha256(rows).hexdigest()})))
            (observed / "cursors.json").write_text("[[90,138,8]]")
            record = dict(n=122, address=71, wide=1, selected=dict(twp=122, unit=7),
                          sha256="fixture", mode="simple", turns=[[160, 1]], world_end=True,
                          first=[[90, 138, 8]], calls=1)
            path = observed / "receipt.json"
            path.write_text(json.dumps(record))
            self.assertEqual(compare(offline, observed)[1], {90: 70})
            self.assertNotIn("hold_deltas", compare(offline, observed)[0])
            (observed / "cursors.json").write_text("[[90,138,8],[91,138,8]]")
            path.write_text(json.dumps(record | {"calls": 2}))
            info, pairs = compare(offline, observed, holds=True)
            self.assertEqual(pairs, {90: 70, 91: None})
            self.assertEqual(info["hold_deltas"][0]["observed_only"], [91])
            (observed / "cursors.json").write_text("[[90,138,8]]")
            path.write_text(json.dumps(record))
            for change in (dict(wide=0), dict(calls=2), dict(mode="normal"),
                           dict(sha256="other"), dict(world_end=False, turns=[[15, 1]])):
                path.write_text(json.dumps(record | change))
                with self.assertRaises(ValueError):
                    compare(offline, observed)
            path.write_text(json.dumps(record))
            (offline / "routes.csv.gz").write_bytes(rows[:-1])
            with self.assertRaises(ValueError):
                compare(offline, observed)


class Scenes(TestCase):
    @staticmethod
    def sample(t, bank, scene=6, clock=5, ptr=256):
        return [t, bank, 0, 3, 0, scene, clock, -1, 0, 0, ptr, 0, 0]

    def test_first_camera_cut_and_idle_fields(self):
        from baked_compare import camera_fields, nested_fields, scene_pairs
        weapons = fields([(20, 8, 7)])
        trace = [self.sample(19, 2), self.sample(19, 2, 99), self.sample(20, 2, clock=6),
                 self.sample(20, 3, clock=7, ptr=1032), self.sample(20, 7, 11, 0)]
        live = nested_fields(trace, weapons, 1024, 16)
        raw = b"4,3,6,5,-1,-1,0,0,1\n5,3,6,6,11,0,0,0,1\n"
        counts, pairs = scene_pairs(camera_fields(raw, fields([(5, 8, 7)])), live)
        self.assertTrue(counts["same_runs"])
        self.assertEqual(counts["paired_idle"], 1)
        self.assertEqual(pairs, {19: 4, 20: 5})
        for old, new, expected in [(b"11,0", b"11,1", {19: 4}), (b"3,6,5", b"4,6,5", {20: 5})]:
            off = camera_fields(raw.replace(old, new), fields([(5, 8, 7)]))
            counts, pairs = scene_pairs(off, live)
            self.assertFalse(counts["same_runs"])
            self.assertEqual(pairs, expected)
        off = camera_fields(raw, fields([(4, 8, 7), (5, 8, 7)]))
        self.assertEqual(scene_pairs(off, live)[1], {20: 5})

    def test_untrusted_camera_or_inconsistent_weapon(self):
        from baked_compare import camera_fields, nested_fields
        weapon = fields([(21, 8, 7)])
        line = b"21,3,6,5,-1,-1,0,0,1\n"
        for raw in (b"", line + line, line[:-3], line.replace(b"21", b"20"),
                    line.replace(b",-1,-1", b",-1,1"), line.replace(b"3,6", b"256,6")):
            with self.assertRaises(ValueError):
                camera_fields(raw, weapon)
        camera = self.sample(21, 2)
        child = self.sample(21, 3, clock=7, ptr=1032)
        for rows in ([camera], [child], [camera[:-1], child], [camera, child, child],
                     [camera, child, self.sample(20, 2)], [camera, child, self.sample(22, 7)],
                     [camera, self.sample(21, 3, clock=True, ptr=1032)]):
            with self.assertRaises(ValueError):
                nested_fields(rows, weapon, 1024, 16)
        for start, length in [(1024, 8), (0, 16), (1024, 0), (1023, 16)]:
            with self.assertRaises(ValueError):
                nested_fields([camera, child], weapon, start, length)

    def test_separate_guard_receipt_and_compressed_events(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            off, arm, guard = [root / v for v in ("primary", "capture", "guard")]
            for d in (off, arm, guard):
                d.mkdir()
            def logs(folder, clock):
                rows = {"roots.csv.gz": f"5,3,6,{clock},-1,-1,0,0,1\n".encode(),
                        "routes.csv.gz": b"5,122,234,8,7,2,0,0,0,60,0\n"}
                hashes = {}
                for name, data in rows.items():
                    raw = gzip.compress(data)
                    (folder / name).write_bytes(raw)
                    hashes[name] = sha256(raw).hexdigest()
                return hashes
            raw = json.dumps(dict(n=122, end=1, edition="sp", owner=7, mode="normal", calls=1,
                                  weapon="fixture", inputs={"delay": 0}, artifacts=logs(off, 4))).encode()
            (off / "receipt.json").write_bytes(raw)
            record = dict(n=122, address=1024, size=16, wide=1, selected=dict(twp=122, unit=7),
                          sha256="fixture", mode="normal", turns=[[160, 1]], world_end=True,
                          first=[[90, 8, 7]], calls=1)
            (arm / "receipt.json").write_text(json.dumps(record))
            (arm / "cursors.json.gz").write_bytes(gzip.compress(b"[[90,8,7]]"))
            nested = [self.sample(90, 2), self.sample(90, 3, clock=7, ptr=1032)]
            (arm / "nested.json.gz").write_bytes(gzip.compress(json.dumps(nested).encode()))
            key = dict(receipt=sha256(raw).hexdigest(), lag=1)
            report = dict(n=122, key=key, files=logs(guard, 5), stats=dict(n=122, end=1, calls=1))
            path = guard / "guard.json"
            path.write_text(json.dumps(report))
            self.assertEqual(compare(off, arm)[1], {90: 5})
            self.assertEqual(compare(off, arm, scenes=True)[1], {90: None})
            self.assertIsNone(compare(off, arm, scenes=True, holds=True)[0]["hold_deltas"])
            self.assertEqual(compare(off, arm, scenes=True, guard=guard, holds=True)[0]["hold_deltas"], [])
            info, pairs = compare(off, arm, scenes=True, guard=guard)
            self.assertEqual(info["guard_lag"], 1)
            self.assertEqual(pairs, {90: 5})
            for edit in (dict(key=key | {"lag": 0}), dict(key=key | {"receipt": "other"}),
                         dict(n=555), dict(stats=dict(n=122, end=0))):
                path.write_text(json.dumps(report | edit))
                with self.assertRaises(ValueError):
                    compare(off, arm, scenes=True, guard=guard)
            path.write_text(json.dumps(report))
            (guard / "roots.csv.gz").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                compare(off, arm, scenes=True, guard=guard)
            self.assertEqual(compare(off, arm, scenes=True)[1], {90: None})
