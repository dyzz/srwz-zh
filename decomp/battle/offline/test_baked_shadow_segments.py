"""Review each weak part even when the dominant exposure has ample foreground."""
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from baked_shadow_segments import export, main, segments
from test_baked_shadow_sight import layer, report


class ShadowSegments(unittest.TestCase):
    def test_early_single_field_is_preserved_before_a_larger_body(self):
        art = layer(710, 890, 90)
        data = report([(11, 4, 58, layer()), (12, 4, 1200, art), (13, 5, 1900, art)])
        weak, full = segments(data)
        self.assertEqual((weak["begin"], weak["end"], weak["watch"]), (11, 11, 1))
        self.assertEqual((weak["value"], weak["maximum"]), (3480, 114000))
        self.assertEqual((full["level"], full["watch"], full["fields"]), ("art", 0, 2))
        self.assertEqual(full["direction"], "growing")
        self.assertEqual(weak["mass"] + full["mass"], full["total"])

    def test_944_known_missing_owner_and_normal_partner(self):
        data = report([(2133, 61, 481, layer()), (2134, 61, 479, layer()),
                       (2135, 62, 322, layer(2, 6, 47)), (2136, 62, 318, layer(2, 6, 47))])
        for mark in data["shadows"]:
            mark.update(plain=1, verdict="lost_owner", peak=100 if mark["clock"] == 61 else 56)
        lost, tail = segments(data)
        self.assertEqual([x["lost_owner_fields"] for x in (lost, tail)], [2, 2])
        self.assertEqual([x["first_lost"] for x in (lost, tail)], [2133, 2135])
        self.assertEqual((lost["level"], tail["level"]), ("bare", "low"))
        self.assertEqual((lost["value"], tail["value"]), (48100, 18032))
        self.assertEqual((lost["watch"], tail["watch"]), (1, 1))
        for mark in data["shadows"]:
            mark["verdict"] = "unbound"
        self.assertEqual(list(segments(data)), [])

    def test_bright_effect_does_not_hide_a_nonpeak_owner_loss(self):
        art = layer(880, 1120, 205)
        data = report([(3, 1, 4, art), (4, 2, 1107, art)])
        data["shadows"][0]["verdict"] = "lost_owner"
        data["shadows"][1]["verdict"] = "opposite"
        interval, = segments(data)
        self.assertEqual((interval["level"], interval["focus"], interval["watch"]), ("art", 4, 1))
        self.assertEqual((interval["first_lost"], interval["lost_owner_fields"]), (3, 1))

    def test_thresholds_preserve_small_and_accumulated_signals(self):
        data = report([(i, i // 2, 40, layer()) for i in range(5)])
        r, = segments(data)
        self.assertEqual((r["value"], r["mass"], r["watch"]), (2400, 12000, 1))
        delayed, = segments(data, sum_score=12001)
        self.assertEqual(delayed, dict(r, watch=0))
        with self.assertRaises(ValueError):
            list(segments(data, peak_score=-1))

    def test_transitions_and_distinct_fields_on_the_same_clock(self):
        data = report([(40, 10, 440, layer(95, 113, 42)),
                       (41, 10, 480, layer(96, 111, 42)),
                       (42, 11, 470, layer(120, 130, 42)),
                       (43, 11, 311, layer(0, 9, 22)),
                       (44, 12, 280, layer(power=4, total=35))])
        result = list(segments(data))
        self.assertEqual([x["level"] for x in result], ["low", "thin", "art", "bare"])
        self.assertEqual([x["fields"] for x in result], [1, 1, 1, 2])
        self.assertEqual([x["watch"] for x in result], [1, 1, 0, 1])
        self.assertTrue(all(r["direction"] == "shrinking" for r in result))

    def test_do_not_bridge_cross_cuts_resets_or_a_plain_field(self):
        data = report([(i, t, 91, layer()) for i, t in enumerate([3, 4, 5, 0, 1, 2, 3, 4])])
        data["shadows"][1]["plain"] = 3
        data["shadows"][4]["scene"] = 9
        data["shadows"][6]["slot"] = 2
        items = sorted(segments(data), key=lambda x: x["begin"])
        self.assertEqual([r["begin"] for r in items], [0, 2, 3, 4, 5, 6, 7])
        self.assertEqual([r["follows_in_plain"] for r in items], [1, 0, 0, 0, 0, 0, 0])

    def test_two_prior_owners_and_a_single_physical_shadow(self):
        data = report([(770, 44, 512, layer())])
        row, = data["shadows"]
        data["handoffs"] = [dict(row, previous=21712, prior_slot=i, nearby=i == 1) for i in (4, 6, 1)]
        observed = list(segments(data))
        self.assertEqual([s["prior_slot"] for s in observed], [None, 4, 6])
        self.assertEqual([s["section"] for s in observed], ["shadows", "handoffs", "handoffs"])

    def test_reject_ambiguous_or_incomplete_foreground(self):
        data = report([(16, 1, 300, layer())])
        for change in (dict(neighbors=[]), dict(neighbors=data["neighbors"] * 2),
                       dict(shadows=data["shadows"] * 2)):
            with self.assertRaises(ValueError):
                list(segments(dict(data, **change)))

    def test_csv_separates_receipts_and_retains_zero_priority(self):
        data = dict(report([(35, 8, 1, layer())]), source="main/17", edition="sp", n=17, receipt="a")
        dst = io.StringIO()
        stats = export([data, dict(data, receipt="b")], dst)
        self.assertEqual((stats["paths"], stats["segments"], stats["watch"]), (2, 2, 0))
        self.assertEqual([(r["receipt"], r["watch"]) for r in csv.DictReader(io.StringIO(dst.getvalue()))],
                         [("a", "0"), ("b", "0")])
        with self.assertRaises(ValueError):
            export([], dst)

    def test_bad_report_does_not_replace_existing_result(self):
        data = dict(report([(35, 8, 1, layer())]), source="main/17", edition="sp", n=17, receipt="a")
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / "review.jsonl"
            out = Path(folder) / "result.csv"
            src.write_text(json.dumps(data) + "\n" + json.dumps(dict(data, neighbors=[])))
            out.write_text("existing")
            with patch.object(sys, "argv", ["tool", str(src), str(out)]), self.assertRaises(ValueError):
                main()
            self.assertEqual(out.read_text(), "existing")
            self.assertFalse(out.with_suffix(".csv.part").exists())


if __name__ == "__main__":
    unittest.main()
