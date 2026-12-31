"""Regression coverage for alternate routes, brief marks and participant changes."""
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from baked_shadow_diff import compare, export, main


def mark(**kw):
    return dict(field=2133, scene=6, group=2, clock=61, tag=337668,
                kind=130, role=1, member=1, slot=5, x=465.6459, y=42.3369,
                left=0, middle=0, right=481, peak=100, plain=243, verdict="lost_owner") | kw


def report(*rows, source="scenes/m0r2/944"):
    return dict(edition="sp", n=944, source=source, receipt="example",
                counts=dict(detached=len(rows)), shadows=list(rows))


class ShadowChanges(unittest.TestCase):
    def test_offset_alone_does_not_make_a_new_problem(self):
        self.assertEqual(list(compare(report(mark()), report(mark(tag=337880)))), [])

    def test_one_new_field_is_visible_even_if_net_count_falls(self):
        old = report(mark(), mark(field=2134))
        new = report(mark(field=2135, clock=62, right=1, peak=1))
        out = io.StringIO()
        self.assertEqual(export([old], [new], out), dict(added=1, removed=2, paths=1))
        newly, = [r for r in csv.DictReader(io.StringIO(out.getvalue())) if r["change"] == "added"]
        self.assertEqual((newly["field"], newly["area"], newly["verdict"]), ("2135", "1", "lost_owner"))

    def test_a_right_mark_cannot_cancel_a_left_mark_or_a_different_owner(self):
        for row in (mark(left=481, right=0), mark(slot=4), mark(member=2),
                    mark(group=3), mark(scene=11), mark(clock=62), mark(verdict="new")):
            with self.subTest(row=row):
                diff = list(compare(report(mark()), report(row)))
                self.assertCountEqual([r["change"] for r in diff], ["added", "removed"])

    def test_same_owner_multiplicity_is_preserved(self):
        delta, = compare(report(mark()), report(mark(tag=42), mark(tag=84)))
        self.assertEqual(delta["change"], "added")

    def test_invalid_samples_do_not_count_as_a_fix(self):
        for r in (report(mark(right=0)), report(mark(), mark()),
                  report() | {"counts": dict(detached=4)}, report(source="main/944"),
                  report() | {"edition": "best"}, report() | {"n": 966}):
            with self.assertRaises(ValueError):
                list(compare(report(mark()), r))

    def test_reports_must_match_one_to_one(self):
        for a, b in (([], []), ([report()], []), ([report(), report()], [report(), report()])):
            with self.assertRaises(ValueError):
                export(a, b, io.StringIO())

    def test_incomplete_file_leaves_the_previous_comparison_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b, dest = (Path(tmp) / f for f in ("a", "b", "delta"))
            a.write_text(json.dumps(report()) + "\n")
            b.write_text(json.dumps(report(mark())) + "\n")
            with patch.object(sys, "argv", ["compare", str(a), str(b), str(dest), "--strict"]):
                with patch("sys.stdout", new=io.StringIO()):
                    self.assertEqual(main(), 1)
                content = dest.read_bytes()
                b.write_text("")
                with self.assertRaises(ValueError):
                    main()
                self.assertEqual(dest.read_bytes(), content)


if __name__ == "__main__":
    unittest.main()
