"""Controls for individual scanlines, including the second field of a pose."""
import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from check_wide_fields import field, runs, specks
from check_wide_samples import compare, measure


class UnblendedFields(unittest.TestCase):
    def test_unchanged_bright_sample_at_top_edge(self):
        rgb = np.full((224, 640, 3), 185, dtype="u1")
        rgb[0, 630] = 245
        self.assertFalse(list(specks(rgb, rgb)))
        hit = dict(x=630, y=0, r=180, g=180, b=180, under_r=240, under_g=240, under_b=240)
        self.assertEqual(list(measure(rgb, [hit], 16)), [["point", 245, 60, -60, 60]])
        self.assertEqual(next(measure(rgb, [dict(hit, under_g=0)], 16))[0], "sampled")
        with self.assertRaises(ValueError):
            list(measure(rgb, [dict(hit, x=-1)], 16))

    def test_joint_capture_requires_same_phase_and_unique_clock(self):
        with TemporaryDirectory() as d:
            folder = Path(d)
            shots, joints, results = (folder / (s + ".csv") for s in ("shots", "joints", "results"))
            Image.new("RGB", (640, 224)).save(folder / "field.png")
            header = "archive,member,camera,clock,phase"
            rows = ["TWP,659,2/1,60", "TWP,659,2/2,60"]
            shots.write_text(header + ",candidate\n" + rows[0] + ",1,field.png\n")
            joints.write_text(header + ",pose,x,y,r,g,b,under_r,under_g,under_b\n" +
                              "".join(f"{rows[s]},{p},{i},4,5,22,22,22,0,0,0\n"
                                      for s, p, i in ((0, 1, 3), (0, 1, 4), (0, 0, 3), (1, 1, 5))))
            self.assertEqual(compare(joints, shots, "candidate", results, 16), {"ambiguous": 2, "missing": 2})
            shots.write_text(header + ",pose,candidate\n" + rows[0] + ",1,3,field.png\n")
            self.assertEqual(compare(joints, shots, "candidate", results, 16), {"sampled": 1, "missing": 3})
            with results.open() as f:
                records = list(csv.DictReader(f))
            self.assertEqual([r["pose"] for r in records if r["status"] == "sampled"], ["3"])

    def test_lower_arm_line_in_one_field(self):
        base = np.full((224, 640, 3), 76, dtype="u1")
        frame = base.copy()
        frame[216, 580:597] = 49
        frame[216, 580:585] = 40
        self.assertFalse(list(specks(base, frame)))
        self.assertEqual(list(runs(base, frame)), [("new", "dark", 580, 216, 596, 216, 17, 36)])
        self.assertEqual(list(runs(frame, base)), [("gone", "dark", 580, 216, 596, 216, 17, 36)])
        self.assertFalse(list(runs(frame, frame)))

    def test_column_and_adjacent_shadows(self):
        base = np.full((32, 48, 3), 80, dtype="u1")
        frame = base.copy()
        frame[:8, 15] = 192
        frame[10:20, 12:42] = 8
        frame[25, :4] = 240
        frame[26, -7:] = 151
        self.assertCountEqual(list(runs(base, frame)), [
            ("new", "light", 15, 0, 15, 7, 8, 112),
            ("new", "light", 41, 26, 47, 26, 7, 71)])
        self.assertFalse(list(runs(base, base // 2)))
        self.assertFalse(list(runs(base, base[:, ::-1])))

    def test_one_pixel_and_runs(self):
        base = np.full((224, 640, 3), (148, 151, 180), dtype="u1")
        holes = base.copy()
        holes[162, 602:605] = 0
        holes[200, 600] = 0
        holes[222, 562] = [72, 34, 0]
        holes[223, 599] = [87, 42, 0]
        found = list(specks(base, holes))
        self.assertEqual({(x, y) for _, _, x, y, *_ in found},
                         {(602, 162), (603, 162), (604, 162), (600, 200), (562, 222), (599, 223)})
        self.assertTrue(all(q[:2] == ("new", "dark") for q in found))
        self.assertEqual([q[1:5] for q in found], [q[1:5] for q in specks(holes, base) if q[0] == "gone"])

    def test_last_corner_both_signs(self):
        base = np.full((224, 640, 3), 120, dtype="u1")
        after = base.copy()
        after[0, 0] = 240
        after[223, 639] = 16
        self.assertEqual({(q[1], q[2], q[3], q[-2], q[-1]) for q in specks(base, after)},
                         {("light", 0, 0, 0, 120), ("dark", 639, 223, 0, -104)})

    def test_keep_restored_ridge_for_review(self):
        base = np.full((12, 12, 3), 100, dtype="u1")
        base[4:7, -2:] = 179
        after = base.copy()
        base[5, -1] = 69
        bright = [q for q in specks(base, after) if q[:2] == ("new", "light")]
        self.assertEqual(len(bright), 1)
        self.assertEqual(bright[0][-2:], (-110, 0))

    def test_bright_and_flat(self):
        base = np.zeros((12, 12, 3), dtype="u1")
        after = base.copy()
        after[2:11, 3] = 220
        after[5, 7] = 220
        self.assertEqual([q[:4] for q in specks(base, after)], [("new", "light", 7, 5)])
        self.assertFalse(list(specks(after, after)))
        self.assertFalse(list(specks(base, np.full_like(base, 255))))
        self.assertFalse(list(specks(base, after // 10)))

    def test_input_field(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "field.png"
            pixels = np.full((224, 640, 3), 120, dtype="u1")
            pixels[73, 250] = 0
            for data in (pixels, pixels.repeat(2, axis=0)):
                Image.fromarray(data).save(source)
                np.testing.assert_array_equal(field(source), pixels)
            data[147, 250] = 64
            Image.fromarray(data).save(source)
            with self.assertRaisesRegex(ValueError, "scanlines"):
                field(source)
            Image.fromarray(data[:, :512]).save(source)
            with self.assertRaisesRegex(ValueError, "native"):
                field(source)


if __name__ == "__main__":
    unittest.main()
