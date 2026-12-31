import unittest

from baked_shadow_boundary import boundary_alerts
from baked_rear_ground import detached


def blink(**attrs):
    base = dict(group=2, scene=8, tag=370036, kind=130, role=1, member=1, slot=5,
                verdict="lost_owner", left=158, right=0, middle=8, plain=10, peak=124,
                x=-343.5906, plain_x=-343.5906, actors="372320/7044688/5/0",
                plain_actors="372320/7044688/5/12", clock=81)
    return [dict(base, field=i) | attrs for i in (1475,1476)]


def check(rows):
    return list(boundary_alerts({"shadows": rows}))


class TestShadowBoundary(unittest.TestCase):
    def test_bright_cut_with_a_native_fringe(self):
        self.assertEqual(list(detached({"shadows": blink()})), [])
        alert, = check(blink())
        self.assertEqual((81,81,2,10), tuple(alert[k] for k in ("first","last","bright","plain")))
        self.assertTrue(alert["flash"])

    def test_visible_body_is_protected(self):
        for changes in (dict(actors="372320/7044688/5/2"),
                        dict(actors="372320/7044688/6/0"),
                        dict(actors=""), dict(member=0), dict(role=0),
                        dict(plain_actors="372320/7044688/5/45")):
            self.assertFalse(check(blink(**changes)))

    def test_native_content_and_central_draws(self):
        for changes in (dict(plain=50), dict(middle=40), dict(right=1), dict(x=-295), dict(peak=30)):
            self.assertFalse(check(blink(**changes)))

    def test_no_bridge_across_other_tracks_and_cuts(self):
        left, right = blink()
        for change in (dict(tag=32),dict(clock=0),dict(clock=83),dict(slot=6),dict(field=1478),
                       dict(group=4),dict(scene=7),dict(left=0,right=158),dict(x=344.,plain_x=344.)):
            self.assertFalse(check([left, right | change]))

    def test_sustained_lower_contrast(self):
        seq = [blink(peak=40, left=276, verdict="both", plain_actors="372320/7044688/5/0")[0] |
               dict(field=k,clock=k//2) for k in range(6)]
        self.assertFalse(check(seq[:-1]))
        item, = check(seq)
        self.assertEqual((False,0,2), (item["flash"],item["first"],item["last"]))

    def test_zoom_hysteresis_needs_an_independent_trigger(self):
        # Same owner, alternating area ratios. The middle frames are weak
        # continuation evidence and may not trigger on their own.
        seq = [blink(left=900, peak=80, middle=x, plain=100)[0] |
               dict(field=k, clock=k//2) for k, x in enumerate([290, 190, 200, 260, 285, 200, 201, 290])]
        self.assertFalse(check(seq[3:5]))
        hit, = check(seq)
        self.assertEqual((0, 7, 4), (hit["begin"], hit["end"], hit["bright"]))
        self.assertFalse(check([seq[1], seq[2] | dict(middle=290)]))

    def test_continuation_stops_at_new_owner_body_or_native_content(self):
        for change in (dict(actors="372320/7044688/5/1"), dict(actors="112233/7044688/5/0"),
                       dict(middle=160), dict(plain=165), dict(scene=2), dict(slot=6), dict(tag=10)):
            a,b = blink()
            third = b | dict(field=1477, clock=82, middle=46) | change
            hit, = check([a, b, third])
            self.assertEqual(1476, hit["end"])

    def test_a_single_sharp_field_cannot_promote_a_weak_interval(self):
        seq = [blink(left=321, peak=51, middle=(20 if k % 2 else 110))[0] |
               dict(field=k, clock=k//2) for k in range(16)]
        self.assertFalse(check(seq))

    def test_reversed_camera_and_invalid_identity(self):
        rows = blink(x=344, plain_x=344)
        self.assertTrue(check(rows)[0]["mirrored"])
        with self.assertRaises(ValueError):
            check(rows + rows)

    def test_no_confusion_between_neighbours(self):
        rows = blink()
        rows.extend(blink(tag=55, slot=6, member=2, actors="55220/7044922/6/0", plain_actors=""))
        self.assertEqual({5,6}, {z["slot"] for z in check(rows)})


if __name__ == "__main__":
    unittest.main()
