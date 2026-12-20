"""Exercise the published setup evidence without any disc or emulator."""

import csv
import json
from unittest import TestCase
from unittest.mock import patch

import animation_build
import match
import setup_record
import setup_report


class Reports(TestCase):
    @classmethod
    def setUpClass(cls):
        def read(name):
            with (match.ROOT / "docs/battle-wide-re1" / name).open() as f:
                return list(csv.DictReader(f))

        cls.rows = {n: read(n) for n in ("map-setup.csv", "mainline.csv")}
        cls.sp = [dict(name=r["symbol"]) for r in animation_build.specs()[0]]
        cls.data = setup_record.report()

    def report(self):
        with patch.object(setup_record, "report", return_value=self.data.copy()):
            return setup_report.report(self.rows.__getitem__, self.sp)

    def test_roundtrip(self):
        runs = self.report()["runs"]
        self.assertEqual(len(runs), 12)
        self.assertEqual([r["tick"] for r in runs[:2]], [82, 81])
        self.assertEqual(sum(r["services"] for r in runs), 478)
        self.assertEqual([len(r["counts"]) for r in runs], [16, 16] + [17] * 9 + [18])
        self.assertEqual(
            runs[-1]["turns"][0]["hits"], [[1, 0, 0, 0, 0, 1], [0, 1827, 0, 0, 0, 0]]
        )

    def test_rejected_changes(self):
        row = self.rows["map-setup.csv"][-1]
        counts = json.loads(row["counts"])
        counts.pop("no_target")
        for field, value in (
            ("counts", json.dumps(counts)),
            ("context", "4256"),
            ("tick", "9"),
            ("stage", "15"),
            ("joined", "0" * 64),
            ("repeat_seed", row["seed"]),
            ("repeat_events_sha", "f" * 64),
        ):
            with (
                self.subTest(field=field),
                patch.dict(row, {field: value}),
                self.assertRaises(ValueError),
            ):
                self.report()
        with (
            patch.dict(self.rows["mainline.csv"][0], first="83"),
            self.assertRaisesRegex(ValueError, "playback"),
        ):
            self.report()

    def test_same_content_has_no_timestamp_requirement(self):
        row = self.rows["map-setup.csv"][0]
        for value in (row["trace"], "c" * 64):
            with patch.dict(row, repeat_trace=value):
                self.report()
