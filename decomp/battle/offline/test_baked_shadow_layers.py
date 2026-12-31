"""Reproductions of overlapping and adjacent shadow draws on SP 239 and SP 52."""
import unittest
from baked_shadow_layers import boundary_alerts, newly_visible, review_stack


def track(slot=5, **options):
    owner = f"60712/7038544/{slot}/0"
    row = dict(tag=55208+slot-5, scene=2, group=1, role=1, kind=130, slot=slot, member=slot-4,
               x=-400.0163, y=47.0849, plain_x=-400.0163, left=324, right=0, plain=0,
               middle=0, peak=78, actors=owner, plain_actors=owner, verdict="new")
    return [row | dict(field=1708+i, clock=456+i//2) | options for i in range(8)]


def report(*sequences):
    rows = [r for sequence in sequences for r in sequence]
    return dict(shadows=rows, counts=dict(detached=len(rows), submitted=16))


class TestShadowLayers(unittest.TestCase):
    def test_revealed_by_move_and_address_change(self):
        before = report(track(tag=55200, left=33, peak=2), track(6))
        after = report(track())
        hit, = newly_visible(before, after)
        self.assertEqual(([6], [6], 66, 25272, "both"),
                         tuple(hit[k] for k in ("adjacent", "coincident", "previous", "current", "origin")))
        moved = {(r["field"],r["tag"]) for r in track(6)}
        survivor, = review_stack(after, moved)
        self.assertEqual(5, survivor["slot"])
        self.assertFalse(review_stack(report(), moved))

    def test_partially_overlapping_and_dim(self):
        hit, = newly_visible(report(track(left=7, peak=2), track(6,x=-425.)),
                             report(track(left=79, peak=64)))
        self.assertEqual(([6], [], 14, 5056, "detached"),
                         tuple(hit[k] for k in ("adjacent", "coincident", "previous", "current", "origin")))

    def test_two_members_and_one_report_per_interval(self):
        self.assertEqual([5,6], [q["slot"] for q in boundary_alerts(report(track(6),track()))])
        self.assertFalse(list(boundary_alerts(report(track(actors="60712/7038544/5/1")))))

    def test_same_clock_different_shot_and_field(self):
        for bad in [dict(group=2), dict(scene=1), dict(field=104), dict(clock=200)]:
            item, = newly_visible(report(track(6, **bad)), report(track()))
            self.assertFalse(item["adjacent"])

    def test_partial_and_duplicate_measurements_are_rejected(self):
        rows = track()
        moved = {(1708,55208)}
        partial = report(rows)
        partial["shadows"].pop()
        for data, selected in [(partial,moved), (report(rows),moved),
                               (report(rows, rows),moved), (report(),set()),
                               (report(),{(i,1) for i in range(17)})]:
            with self.assertRaises(ValueError):
                review_stack(data,selected)


if __name__ == "__main__":
    unittest.main()
