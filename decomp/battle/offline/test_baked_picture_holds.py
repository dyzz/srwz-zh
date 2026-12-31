"""Short pre-entry holds, withdrawal through art and cross-build attribution."""
import csv
import io
import unittest

from baked_picture_holds import alerts, export, history, layer_counts
from test_baked_shadow_sight import layer, report


def trace(positions, *, paired=False, actor=False, flip=False):
    art = layer(1500, 2500, 209)
    marks = report([(i + 100, 61 + i // 2, 450, art)
                    for i in range(2 * (len(positions) + int(paired)))])
    for i, (row, near) in enumerate(zip(marks["shadows"], marks["neighbors"], strict=True)):
        original = i // 2 == len(positions)
        row.update(x=positions[min(i//2, len(positions)-1)], actors="77/500/0/0" if actor else "",
                   plain=30 if original else 0, verdict="new" if actor else "unbound")
        if flip:
            row["left"], row["right"] = row["right"], row["left"]
            near["side"] = "left"
    return marks


class PhysicalMarks(unittest.TestCase):
    def test_held_prefix_and_acceleration_are_separate(self):
        # Alternate team camera. The first legal moving clock still has no 4:3 shadow.
        r = trace([-538, -536, -536, -534, -532, -532, -454], flip=True, paired=True)
        item, = alerts(r)
        self.assertEqual((item["side"], item["reason"], item["first"], item["last"], item["end"]),
                         ("left", "held", 61, 66, 111))
        self.assertEqual(list(alerts(trace([-454], flip=True, paired=True))), [])

    def test_faint_held_shadow_under_bright_pieces(self):
        r = trace([-538, -536, -536, -534, -532, -532, -454], flip=True, paired=True)
        for mark in r["shadows"][:12]:
            mark.update(peak=5, left=60)
        h, = alerts(r)
        self.assertEqual((h["reason"], h["last"], h["score"]), ("pieces", 66, 300))
        for n in r["neighbors"][:12]:
            n["pictures"] = layer()
        self.assertEqual(list(alerts(r)), [])

    def test_speed_lines_do_not_restore_a_missing_actor(self):
        x = trace([450, 456, 462, 468, 474, 480, 486, 492, 498, 504], actor=True)
        item, = alerts(x)
        self.assertEqual((item["reason"], item["first"], item["last"]), ("detached", 61, 70))

    def test_large_independent_art_over_a_return(self):
        item, = alerts(trace([512, 492, 470, 450, 432, 428, 426, 424, 422]))
        self.assertEqual((item["reason"], item["last"]), ("return", 69))

    def test_motion_that_enters_plain_aperture(self):
        self.assertEqual(list(alerts(trace([512, 492, 470, 450], paired=True))), [])

    def test_duration_is_in_clocks_not_fields(self):
        data = trace([450, 454, 462], actor=True)
        self.assertEqual(list(alerts(data)), [])
        self.assertEqual(len(list(alerts(data, min_clocks=3))), 1)

    def test_ownership_loss_with_ground_in_both_views(self):
        r = trace([430], actor=True)
        r["shadows"][0].update(plain=77, peak=1, verdict="lost_owner")
        hit, = alerts(r, min_clocks=800, min_score=10**10)
        self.assertEqual((hit["lost"], hit["reason"], hit["begin"]), (1, "owner", 100))

    def test_separate_recoveries_in_different_shots(self):
        data = trace([420, 420, 420, 420, 420, 420])
        for row in data["shadows"][6:]:
            row["scene"] += 1
        self.assertEqual(list(alerts(data)), [])
        data = trace([420] * 6)
        for row in data["shadows"][6:]:
            row["clock"] -= 3
        self.assertEqual(list(alerts(data)), [])

    def test_headers_and_identity(self):
        r = trace([420] * 4)
        r.update(source="owner-a", edition="sp", n=87, receipt="input-1")
        buf = io.StringIO()
        self.assertEqual(export([r], buf)["alerts"], 1)
        row, = csv.DictReader(io.StringIO(buf.getvalue()))
        self.assertEqual((row["receipt"], row["scene"], row["side"]), ("input-1", "3", "right"))

    def test_incomplete_and_invalid_input(self):
        r = trace([420] * 4)
        for opt in (dict(max_step=float("nan")), dict(min_score=-1), dict(min_clocks=0)):
            with self.assertRaises(ValueError):
                list(alerts(r, **opt))
        r["shadows"].append(r["shadows"][0])
        with self.assertRaises(ValueError):
            list(alerts(r))


class CameraAndRevision(unittest.TestCase):
    def test_compose_all_pieces_and_exclude_other_side(self):
        # Only one of the overlapping pieces contributes at the next clock.
        data = [(4, [(-1, 2, 8, 6), (-1, 2, 10, 4), (1, 2, 11, 444), (-1, 3, 7, 1)]),
                (5, [(-1, 2, 10, 1)]), (6, [])]
        self.assertEqual(layer_counts(data, iter, -1, 4, 6), {4: 10, 5: 1, 6: 0})

    def test_whole_window_required(self):
        for clocks in ((4, 6), (4, 5), (4, 4, 5, 6), ()):
            with self.assertRaises(ValueError):
                layer_counts(((t, []) for t in clocks), iter, 1, 4, 6)

    def test_a_reduced_count_is_not_a_fix(self):
        result = history([(10, 25), (11, 17), (12, 17), (13, 0)])
        self.assertEqual((result["first"], result["fixed"], result["regressions"]), (10, [13], []))

    def test_track_recurrences_even_after_next_fix(self):
        h = history(enumerate([0, 9, 0, 3, 0, 4, 0], start=4))
        self.assertEqual((h["first"], h["fixed"], h["regressions"], h["present"]),
                         (5, [6, 8, 10], [7, 9], False))

    def test_asset_history_must_be_contiguous(self):
        for rows in ([], [(2, 2), (4, 0)], [(1, 1), (1, 1)], [(9, -1)], [(4, None)]):
            with self.assertRaises(ValueError):
                history(rows)

    def test_a_legal_control_cannot_be_merged_with_a_different_camera(self):
        self.assertIsNone(history([(17, 0), (18, 0)])["first"])
        self.assertTrue(history([(17, 20), (18, 20)])["present"])


if __name__ == "__main__":
    unittest.main()
