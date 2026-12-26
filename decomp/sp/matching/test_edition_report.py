"""No game, emulator or compiler needed for these dashboard checks."""

import csv
import json
import unittest

import edition_report
import mainline_record
import match


class TimelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.versions = mainline_record.report()["versions"]
        with (match.ROOT / "docs/battle-wide-re1/mainline.csv").open() as f:
            cls.raw = list(csv.DictReader(f))
        cls.runs = [
            edition_report.replay(r, cls.versions[r["edition"]]) for r in cls.raw
        ]

    def test_full_series(self):
        self.assertEqual(len(self.runs), 16)
        self.assertEqual(sum(r["ticks"] for r in self.runs), 13012)
        self.assertEqual(sum(r["scenes"] for r in self.runs), 26024)
        self.assertEqual({r["map"] - r["closed"] for r in self.runs}, {33})
        for key in self.versions:
            routes = {r["case"]: r for r in self.runs if r["edition"] == key}
            self.assertEqual(routes.keys(), edition_report.KEYS.keys())
            self.assertEqual(
                routes["normal"]["timeline"], routes["closing"]["timeline"]
            )
            self.assertEqual(
                routes["normal"]["closed"] - routes["circle"]["closed"], 212
            )
            self.assertEqual(
                {r["case"] for r in routes.values() if r["alpha"] == -1},
                {"opening", "adjacent", "cross"},
            )
            a, b = routes["adjacent"], routes["cross"]
            self.assertEqual([a["closed"], b["closed"]], [606, 607])
            self.assertEqual(
                (a["lock"] + b["lock"], a["elapsed"] + b["elapsed"]), (1, 1)
            )
            self.assertEqual(routes["waiting"]["busy"], 7 if key == "original" else 8)
            for row in (a, b):
                self.assertEqual(row["timeline"][-1][1:7], [46, 4, 30, 0, 0, 1])

    def test_reject_altered_dashboard(self):
        r = next(r for r in self.raw if r["case"] == "waiting")

        def invalid(**fields):
            with self.assertRaises(ValueError):
                edition_report.replay({**r, **fields}, self.versions[r["edition"]])

        invalid(locks="0" + r["locks"][1:])
        invalid(scenes="1")
        invalid(joined="0" * 64)
        invalid(accepted="-1")
        invalid(busy="0")
        for k, bad in [
            (0, 0),
            (1, 4),
            (2, 60),
            (3, 34),
            (4, -1),
            (5, 1),
            (6, 0),
            (7, 2),
            (8, 15),
            (9, -1),
        ]:
            timeline = json.loads(r["timeline"])
            timeline[-1][k] = bad
            invalid(timeline=json.dumps(timeline))
