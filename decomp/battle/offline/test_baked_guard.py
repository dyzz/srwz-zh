"""The delayed pass must not hide a missing field or inflate primary accuracy."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from baked_compare import fields, route_fields
from baked_guard import added, cached, environment, hashes, sheet, transitions, drawing_order


class Delay(TestCase):
    def test_only_holds(self):
        a = fields([(1, 20, 1), (2, 20, 1), (4, 20, 2)])
        b = fields([(7, 20, 1), (8, 20, 2), (9, 20, 2)])
        self.assertEqual(added(a, b), (0, []))

    def test_new_child_pose_including_held_fields(self):
        a = fields([(1, 12, 0), (2, 12, 1), (2, 16, 2), (3, 12, 2)])
        b = fields([(8, 12, 0), (9, 12, 1), (9, 16, 3), (10, 16, 3), (10, 12, 1), (11, 12, 2)])
        self.assertEqual(added(a, b), (1, [[9, 10]]))
        self.assertEqual(added(b, a), (1, [[2]]))

    def test_multiplicity_and_new_run_after_return(self):
        a = fields([(1, 1, 1), (2, 2, 2)])
        b = fields([(5, 1, 1), (6, 2, 2), (7, 1, 1), (8, 1, 1), (8, 1, 1)])
        self.assertEqual(added(a, b), (0, [[7], [8]]))
        self.assertEqual(added(b, a), (2, []))

    def test_missing_and_mixed_records(self):
        route = b"99,2,1,4,2,0,0,0,0,100,0\n"
        self.assertEqual(route_fields(route, 2, 1), {99: ((4, 2),)})
        for data, n, count in ((route, 1, 1), (route, 2, 2), (route[:10], 2, 1)):
            with self.assertRaises(ValueError):
                route_fields(data, n, count)

    def test_preserve_primary_rng(self):
        cfg = dict(delay=1, seed=None, menu=dict(state=123))
        with patch.dict("os.environ", dict(RNG="42", MARKS="old", BAKED_HOLD_FIELDS="100")):
            env = environment(cfg, Path("media"), Path("tmp"))
            self.assertEqual((env["RNG"], env["VOICE_LAG"]), ("123", "2"))
            self.assertNotIn("MARKS", env)
            self.assertNotIn("BAKED_HOLD_FIELDS", env)
            self.assertEqual(environment(dict(cfg, seed=0), Path("."), Path("."))["RNG"], "0")
            self.assertNotIn("RNG", environment(dict(delay=0, seed=None), Path("."), Path(".")))

    def test_short_seek_is_independent_of_global_lag(self):
        args = dict(delay=0, seed=0), Path("."), Path(".")
        with patch.dict("os.environ", BAKED_NEAR_LAG="-3"):
            self.assertNotIn("BAKED_NEAR_LAG", environment(*args))
        self.assertEqual(environment(*args, -1)["VOICE_LAG"], "-1")
        for delta in (-3, -1, 1):
            env = environment(*args, 0, delta)
            self.assertEqual((env["VOICE_LAG"], env["BAKED_NEAR_LAG"]), ("0", str(delta)))
        for lag, near in [(1, 1), (0, 0), (0, 20), (-3, 0)]:
            with self.assertRaises(ValueError):
                environment(*args, lag, near)

    def test_phase_shift_with_identical_weapons(self):
        weapons = fields([(1, 16588, 2), (2, 16588, 2), (3, 16588, 3)])
        a = b"1,5,4,118,-1,-1,0,0,0\n2,5,4,118,-1,-1,0,0,0\n3,5,4,119,-1,-1,0,0,0\n"
        b = a.replace(b"119", b"120").replace(b"118", b"119")
        self.assertEqual(transitions(weapons, weapons, a, a), (0, [], []))
        self.assertEqual(transitions(weapons, weapons, a, b), (0, [], [[1, 2], [3]]))

    def test_idle_camera_and_cut_keep_their_order(self):
        x, y = fields([(1, 5, 5), (3, 5, 6)]), fields([(1, 6, 5), (3, 5, 6)])
        a = b"1,1,0,7,-1,-1,0,0,0\n2,1,0,8,-1,-1,0,0,0\n3,1,0,9,-1,-1,0,0,0\n"
        b = a.replace(b",8,-1,-1,", b",8,2,1,").replace(b",9,-1,-1,", b",9,2,2,")
        self.assertEqual(transitions(x, y, a, b), (1, [[1]], [[2], [3]]))
        self.assertEqual(drawing_order([[1], [4]], [[2, 3]]), [1, 2, 3, 4])
        with self.assertRaises(ValueError):
            drawing_order([[1, 2]], [[2]])

    def test_only_held_camera_fields(self):
        a = b"1,1,0,7,-1,-1,0,0,0\n"
        b = a + b"2,1,0,7,-1,-1,0,0,0\n"
        x, y = fields([(1, 5, 6)]), fields([(1, 5, 6), (2, 5, 6)])
        self.assertEqual(transitions(x, y, a, b), (0, [], []))
        with self.assertRaisesRegex(ValueError, "no camera"):
            transitions(x, y, a, a)

    def test_reject_old_or_inconsistent_camera_report(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("routes.csv.gz", "roots.csv.gz", "page-0.jpg"):
                (folder / name).write_bytes(b"complete")
            key = {"lag": -1}
            legacy = dict(key=key, files=hashes(folder, 2), added=[[5]], fields=1)
            camera = dict(legacy, camera_only=[[6]], fields=2)
            dest = folder / "guard.json"
            for report in (legacy, dict(camera, fields=1), dict(camera, camera_only=[[5]])):
                dest.write_text(json.dumps(report))
                self.assertIsNone(cached(folder, key))
            dest.write_text(json.dumps(camera))
            self.assertEqual(cached(folder, key), camera)

    def test_partial_output(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            page = folder / "page-0.jpg"
            with self.assertRaises(ValueError):
                sheet(page, 10, [5], b"")
            page.write_bytes(b"image")
            (folder / "routes.csv.gz").write_bytes(b"trace")
            roots = folder / "roots.csv.gz"
            roots.write_bytes(b"cameras")
            row = dict(key={"lag": 1}, files=hashes(folder, 1), added=[[5]], fields=1, camera_only=[])
            (folder / "guard.json").write_text(json.dumps(row))
            self.assertEqual(cached(folder, {"lag": 1}), row)
            self.assertIsNone(cached(folder, {"lag": 0}))
            roots.write_bytes(b"changed")
            self.assertIsNone(cached(folder, {"lag": 1}))
            roots.write_bytes(b"cameras")
            page.write_bytes(b"")
            self.assertIsNone(cached(folder, {"lag": 1}))
            page.unlink()
            self.assertIsNone(cached(folder, {"lag": 1}))
