"""Regression examples for shadows that grow while nearby art changes."""
import csv
import io
import unittest

from baked_shadow_entrance import candidates, export
from test_baked_shadow_sight import layer, report


class ShadowEntrance(unittest.TestCase):
    def test_675_slash_is_not_the_incoming_unit(self):
        # SP 675, group 4 scene 14, left. Tuple order is shadow area,
        # contrast, strong wing, strong anywhere, maximum, total picture.
        samples = [
            (22, 2, 663, 1898, 147, 2409), (21, 2, 660, 1879, 146, 2396),
            (75, 5, 204, 619, 234, 1117), (77, 5, 213, 617, 233, 1100),
            (171, 10, 99, 249, 234, 265), (176, 10, 95, 238, 233, 252),
            (273, 15, 79, 219, 234, 230), (272, 15, 75, 216, 228, 230),
            (426, 30, 59, 186, 234, 199), (418, 30, 59, 180, 240, 192),
            (564, 30, 43, 143, 234, 154), (554, 30, 43, 178, 230, 189),
            (738, 47, 35, 139, 233, 154), (741, 47, 33, 135, 226, 148),
            (914, 51, 24, 133, 234, 159), (912, 50, 26, 121, 226, 129),
            (1079, 56, 0, 76, 222, 88), (1084, 56, 0, 88, 222, 105),
            (1597, 61, 301, 380, 195, 406),
        ]
        data = report([(883 + i, 64 + i // 2, a, layer(*pic))
                       for i, (a, _, *pic) in enumerate(samples)])
        for row, near, (area, peak, *_) in zip(data["shadows"], data["neighbors"], samples, strict=True):
            row.update(scene=14, tag=518116, left=area, right=0, peak=peak)
            near.update(tag=518116, side="left")
        data["shadows"][-1]["plain"] = 24
        result, = candidates(data)
        self.assertEqual((result["begin"], result["end"], result["fields"]), (883, 900, 18))
        self.assertEqual((result["first"], result["last"], result["follows_in_plain"]), (64, 72, 1))
        self.assertEqual([result[k] for k in ("transition", "sparse", "middle")], [5, 11, 2])
        self.assertEqual((result["direction"], result["growth"], result["total"]), ("growing", 1062, 354206))
        # The corrected interval ends on clock 71. The first real entrance
        # is left in place even if the 4:3 counterpart starts a clock later.
        data["shadows"] = data["shadows"][-3:]
        contact, = candidates(data)
        self.assertEqual((contact["first"], contact["last"], contact["fields"]), (72, 72, 2))

    def test_visible_art_and_one_field_flashes_stay_in_the_queue(self):
        data = report([(100, 1, 120, layer(500, 800, 150)), (104, 2, 180, layer())])
        self.assertEqual([x["art"] for x in candidates(data)], [1, 0])

    def test_no_join_across_resets_camera_slot_or_owner_change(self):
        data = report([(31 + i, clock, 200, layer()) for i, clock in enumerate((4, 0, 1, 2, 3))])
        for i, row in enumerate(data["shadows"]):
            row.update(scene=int(i > 1), slot=int(i > 2))
        data["shadows"][-1]["verdict"] = "opposite"
        self.assertCountEqual([(x["fields"], x["change"]) for x in candidates(data)],
                              [(1, "added")] * 4 + [(1, "owner")])

    def test_4_3_gap_and_drop_are_distinct(self):
        data = report([(9, 1, 900, layer()), (10, 2, 100, layer()),
                       (12, 3, 80, layer()), (13, 4, 600, layer())])
        data["shadows"][2]["plain"] = 3
        a, b = candidates(data)
        self.assertEqual((a["direction"], a["follows_in_plain"], b["begin"]), ("shrinking", 0, 13))

    def test_multiple_predecessors_are_not_duplicate_shadow_draws(self):
        data = report([(770, 44, 512, layer())])
        row, = data["shadows"]
        data["handoffs"] = [dict(row, nearby=False, previous=21712, prior_slot=i) for i in (4, 6)]
        marks = list(candidates(data))
        self.assertEqual([x["prior_slot"] for x in marks], [None, 4, 6])
        self.assertEqual([x["section"] for x in marks], ["shadows", "handoffs", "handoffs"])

    def test_preserve_receipts_and_reject_incomplete_reports(self):
        data = dict(report([(12, 14, 900, layer())]), source="main/8", edition="sp", n=8, receipt="a")
        dst = io.StringIO()
        summary = export([data, dict(data, receipt="b")], dst)
        self.assertEqual(summary["fields"], 2)
        self.assertEqual([x["receipt"] for x in csv.DictReader(io.StringIO(dst.getvalue()))], ["a", "b"])
        with self.assertRaises(ValueError):
            list(candidates(dict(data, neighbors=[])))
        with self.assertRaises(ValueError):
            list(candidates(dict(data, shadows=data["shadows"] * 2)))
        with self.assertRaises(ValueError):
            export([], dst)
