"""Visibility diagnostics for a camera held on a single script clock."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from baked_ground import Ground, compare, comparisons, difference, holds, survey
from baked_review import artifacts, intact

ROW = b"642,1234,130,128,250,32,1,0,-506,40,2,1"


def camera(items):
    return [f"{f},{g},{j},{t},0,0,0,0,0".encode() for f, g, j, t in items]


class GroundVisibility(unittest.TestCase):
    def test_paired_ground_keeps_snapshots_interleaved(self):
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            raw = np.zeros((4, 448, 640, 4), np.uint8)
            raw[0, 0, 1, 0] = 16
            raw[2, 1, 2, 1] = 47
            raw[3, 1, 2, 1] = 45
            pair = ({"calls": 4}, b"r", b"s")
            args = (["sim"], {"PARITY": "0"}, folder, pair[1:], 164,
                    [(-390, [10], folder / "a.jpg"), (-380, [11], folder / "b.jpg")])
            with patch("baked_ground.probe", return_value=(*pair, raw.tobytes())) as call:
                records = list(comparisons(*args, submitted=True, paired=True))
                self.assertEqual(records, [(1, 10, 1, 16, "a.jpg"), (1, 11, 1, 2, "b.jpg")])
                self.assertEqual(call.call_count, 1)
                self.assertEqual(call.call_args.args[1], {"PARITY": "0", "GROUND_SKIP": "164", "GROUND_PAIR": "1"})
            for result in ((*pair, raw[::2].tobytes()), (pair[0], b"r", b"t", raw.tobytes())):
                with patch("baked_ground.probe", return_value=result):
                    with self.assertRaises(ValueError):
                        list(comparisons(*args, paired=True))

    def test_magnified_1256_far_vertex(self):
        shadow = replace(Ground.parse(ROW), x=-1280, width=110, sx=14.5454)
        self.assertLess(shadow.reach(), -50)
        self.assertTrue(shadow.wraps())
        self.assertTrue(shadow.candidate())
        self.assertTrue(replace(shadow, x=1280, sx=-shadow.sx).candidate())
        self.assertFalse(replace(shadow, x=-1245).candidate())
        self.assertFalse(replace(shadow, alpha=0).candidate())
        roots = camera([(642, 0, 6, 80)])
        self.assertEqual(len(list(survey(roots, [shadow], 8))), 1)

    def test_overflow_checks_both_edges_excluding_dialogue(self):
        a = np.zeros((448, 640, 4), np.uint8)
        b = a.copy()
        b[4, 10, 0] = b[4, 620, 1] = 13
        b[5, 636, 1] = b[403, 5, 0] = b[4, 120, 1] = 22
        self.assertEqual(difference(a, b, None)[:2], (3, 22))
        self.assertEqual(difference(a, b, None, 642)[:2], (2, 13))

    def test_parse(self):
        sample = Ground.parse(ROW)
        self.assertTrue(sample.candidate())
        self.assertAlmostEqual(sample.reach(), 170.667, places=3)
        self.assertTrue(replace(sample, sx=-2, x=506).candidate())
        for key, value in (("x", 300), ("x", -680), ("width", 0), ("alpha", 0),
                           ("height", 0), ("sx", 0), ("sy", 0), ("y", 133)):
            self.assertFalse(replace(sample, **{key: value}).candidate())
        for before, after in ((b"130", b"129"), (b"642", b"0"), (b"1234", b"33554432"),
                              (b"128", b"256"), (b"-506", b"NaN"), (b"40", b"-inf")):
            with self.assertRaises(ValueError):
                Ground.parse(ROW.replace(before, after))
        with self.assertRaises(ValueError):
            Ground.parse(ROW + b",2")

    def test_reused_camera(self):
        runs = list(holds(camera([(1, 0, 4, 0), (2, 0, 4, 1), (3, 0, 4, 2),
                                  (4, 0, 4, 0), (6, 0, 4, 0), (7, 1, 4, 0), (8, 1, 5, 1)])))
        self.assertEqual([v[2] for v in runs], ["start", "end", "both", "both", "both", "both"])
        self.assertEqual([v[4] for v in runs], [[1], [3], [4], [6], [7], [8]])
        with self.assertRaises(ValueError):
            list(holds(camera([(5, 2, 3, 8), (5, 2, 3, 9)])))

    def test_terminal_and_interior_holds(self):
        source = Ground.parse(ROW)
        clocks = [110, 111, 112] + [113] * 10 + [114, 115, 116, 117] + [118] * 74
        roots = camera([(f, 1, 0, t) for f, t in enumerate(clocks, 1)])
        trace = [replace(source, field=f, x=-455 if f == 20 else -506)
                 for f in range(1, len(clocks) + 1)]
        trace += [replace(source, field=90, offset=2345), replace(source, field=91, alpha=0)]
        first, hold, end, other = list(survey(roots, trace, 8))
        self.assertEqual(first[0][:5], (1, 0, "start", 110, 1))
        self.assertEqual(hold[0][:5], (1, 0, "hold", 113, 10))
        self.assertEqual(end[0][:6], (1, 0, "end", 118, 74, 1234))
        self.assertEqual(end[0][-1], 74)
        self.assertEqual(end[1], [18, 20, 21, 55, 91])
        self.assertEqual(other[1], [90])

    def test_large_target_waits_while_clock_advances(self):
        # TWP 1068 (SP), shot 4. The shadow centre is even past the old
        # "fully hidden" line x=576.67. Ten clocks elapse before entry.
        source = replace(Ground.parse(ROW), x=-578., offset=225516)
        self.assertTrue(source.outside())
        self.assertTrue(replace(source, x=578., sx=-2.).outside())
        self.assertFalse(replace(source, x=-418.).outside())
        roots = camera([(f, 1, 4, (f - 1) // 2) for f in range(1, 23)])
        trace = [replace(source, field=f, x=-578 if f <= 20 else -418) for f in range(1, 23)]
        hits = list(survey(iter(roots), iter(trace), 8, 6))
        self.assertEqual([r[0][2] for r in hits], ["start", "end", "stationary"])
        row, picks = hits[-1]
        self.assertEqual(row[:6], (1, 4, "stationary", 0, 20, 225516))
        self.assertEqual(row[-2:], (98.667, 20))
        self.assertEqual(picks, [1, 4, 11, 20])
        shifted = [replace(r, x=r.x - 122) for r in trace]
        self.assertEqual([r[0][2] for r in survey(roots, shifted, 8, 6)], ["end"])

    def test_stationary_visit_has_consecutive_distinct_fields(self):
        sample = Ground.parse(ROW)
        roots = camera([(f, 0, 1, (f - 1) % 6) for f in range(1, 13)])
        trace = [replace(sample, field=f) for f in range(1, 13)]

        def spans(r, s, n):
            return [fields for row, fields in survey(r, s, 8, n) if row[2] == "stationary"]

        self.assertEqual(spans(roots, trace, 6), [[1, 4, 6], [7, 10, 12]])
        self.assertEqual(spans(roots, trace, 7), [])
        self.assertEqual(spans(roots, [r for r in trace if r.field % 6 != 2 for _ in range(2)], 6), [])
        self.assertEqual(spans(roots, [replace(r, member=r.field % 2) for r in trace], 6), [])
        self.assertEqual(spans(roots, [replace(r, x=r.x + .4 * r.field) for r in trace], 6), [])
        self.assertEqual(spans(camera([(f, 0, 1, 0) for f in range(1, 13)]), trace, 6), [])

    def test_visible_channel_and_dialogue(self):
        a = np.zeros((448, 640, 4), np.uint8)
        b = a.copy()
        b[0, 79, 1] = 1
        b[367, 560, 0] = 251
        b[0, 80:560, 2] = 255
        b[368:, :, :] = 255
        b[:, :, 3] = 255
        self.assertEqual(difference(a, b, -420)[:2], (1, 1))
        self.assertEqual(difference(a, b, 420)[:2], (1, 251))

    def test_receipt_requires_exact_ground_trace(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("routes.csv.gz", "roots.csv.gz", "call.ctx", "signature", "stderr"):
                (folder / name).write_bytes(b"old")
            cfg = dict(textures=False, stride=0)
            old = dict(inputs=cfg, artifacts=artifacts(folder, cfg))
            ground = folder / "ground.csv.gz"
            ground.write_bytes(b"trace")
            new = cfg | {"ground": True}
            row = dict(inputs=new, artifacts=artifacts(folder, new))
            self.assertTrue(intact(folder, row))
            ground.write_bytes(b"other")
            self.assertFalse(intact(folder, row))
            ground.unlink()
            self.assertTrue(intact(folder, old))
            self.assertFalse(intact(folder, row))

    def test_separate_submitted_lines_from_interlaced_history(self):
        frame = np.zeros((448, 640, 4), np.uint8)
        without = frame.copy()
        without[80, 4:7, 1] = 29
        without[81, 6:8, 2] = 11
        without[368, 1:8, 0] = 255
        self.assertEqual(difference(frame, without, -400)[:2], (5, 29))
        self.assertEqual(difference(frame, without, -400, 836)[:2], (3, 29))
        self.assertEqual(difference(frame, without, -400, 837)[:2], (2, 11))
        self.assertEqual(difference(frame, without, 400, 836)[:2], (0, 0))

    def test_motion_on_previous_field_is_not_a_wait(self):
        frame = np.zeros((2, 448, 640, 4), np.uint8)
        hidden = frame.copy()
        hidden[0, 100, 580:590, 1] = 25
        hidden[1, 101, 590:620, 1] = 15
        same = ({"calls": 4}, b"route", b"roots")
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            args = (["sim"], {"PARITY": "0"}, path, (b"route", b"roots"), 99)
            jobs = [(400, [837, 838], path / "wait.jpg")]
            with patch("baked_ground.probe", side_effect=[(*same, frame.tobytes()), (*same, hidden.tobytes())]):
                self.assertEqual(list(comparisons(*args, jobs, submitted=True)), [(2, 838, 0, 0, "")])
            self.assertFalse(jobs[0][2].exists())

    def test_merge_requests_for_the_same_shadow(self):
        a = np.zeros((3, 448, 640, 4), np.uint8)
        b = a.copy()
        b[0, 0, 0, 2] = 30
        b[1, 8, 630:, 0] = 11
        b[2, 1, :2, 0] = 19
        same = ({"calls": 4}, b"route", b"roots")
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            args = (["sim"], {}, path, (b"route", b"roots"), 456)
            requests = [(540, [45, 51], path / "right.jpg"), (-578, [10, 51], path / "left.jpg")]
            with patch("baked_ground.probe", side_effect=[(*same, a.tobytes()), (*same, b.tobytes())]) as call:
                self.assertEqual(list(comparisons(*args, requests)),
                                 [(2, 45, 10, 11, "right.jpg"), (2, 51, 2, 19, "left.jpg")])
                self.assertEqual(call.call_count, 2)
                self.assertEqual(call.call_args.args[3], [10, 45, 51])
            with self.assertRaises(ValueError):
                list(comparisons(*args, [(510, range(61), path / "bad.jpg")]))

    def test_removal_requires_identical_execution(self):
        a = np.zeros((448, 640, 4), np.uint8)
        b = a.copy()
        b[46, 0, 0] = 78
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / "mark.jpg"
            args = (["sim"], {}, folder, (b"route", b"roots"), 1234, -410, [9], path)
            same = ({"calls": 4}, b"route", b"roots")
            with patch("baked_ground.probe", side_effect=[(*same, a.tobytes()), (*same, b.tobytes())]) as call:
                self.assertEqual(compare(*args), (1, 9, 1, 78, path.name))
                self.assertEqual(call.call_args.args[1], {"GROUND_SKIP": "1234"})
                self.assertTrue(path.is_file())
            for different in (({"calls": 3}, b"route", b"roots"), (same[0], b"route", b"other")):
                with patch("baked_ground.probe", side_effect=[(*same, a.tobytes()), (*different, b.tobytes())]):
                    with self.assertRaises(ValueError):
                        compare(*args)


if __name__ == "__main__":
    unittest.main()
