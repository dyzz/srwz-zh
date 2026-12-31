"""The same threshold must keep a true foreground and a weak trace distinct."""
import unittest

from baked_shadow_sight import findings, strength


def layer(wing=0, strong=0, power=0, total=0):
    return dict(total=max(total, strong), strong=strong, wing=wing, power=power)


def report(samples):
    marks, nearby = [], []
    for f, t, area, pic in samples:
        marks.append(dict(field=f, clock=t, tag=79, slot=0, scene=3, group=4, right=area,
                          left=0, peak=60, verdict="unbound", plain=0))
        nearby.append(dict(field=f, tag=79, side="right", pictures=pic, other=layer()))
    return dict(shadows=marks, handoffs=[], neighbors=nearby)


class GroundSight(unittest.TestCase):
    def test_smoke_is_not_a_body(self):
        # SP 10, scene 3. Dust stays visible after the attacker has gone.
        data = report([(693, 107, 1080, layer(81, 414, 162)),
                       (694, 107, 1080, layer(81, 414, 162)),
                       (695, 108, 782, layer(51, 88, 120)),
                       (696, 108, 782, layer(51, 88, 120)),
                       (697, 109, 506, layer(22, 37, 62)),
                       (698, 109, 506, layer(22, 37, 62)),
                       (699, 110, 258, layer(0, 5, 9)),
                       (700, 110, 66, layer(total=6, power=4))])
        cases = list(findings(data))
        self.assertEqual([v["review"] for v in cases], ["sparse"] * 6 + ["middle", "faint"])
        self.assertEqual({(v["first"], v["last"]) for v in cases}, {(107, 110)})

    def test_one_clock_before_motion_in_two_branches(self):
        # SP 1108. Same field and footprint in two target branches, but
        # scene 8 has only 21 strong pixels above a 784-pixel shadow.
        for scene, tag, art, review in [(8, 63736, layer(21, 21, 32, 27), "sparse"),
                                        (6, 54852, layer(2145, 2145, 248, 2328), "art")]:
            data = report([(1007, 165, 784, art)])
            data["shadows"][0].update(scene=scene, tag=tag, peak=67)
            data["neighbors"][0]["tag"] = tag
            row, = findings(data)
            self.assertEqual((row["scene"], row["first"], row["last"], row["review"]),
                             (scene, 165, 165, review))

    def test_passing_slash_survives_for_review(self):
        # A bright sliver near a fading shadow merits a look as well.
        data = report([(1199, 158, 697, layer(844, 844, 162)),
                       (1200, 158, 697, layer(844, 844, 162)),
                       (1201, 159, 347, layer(195, 195, 51)),
                       (1202, 159, 347, layer(195, 195, 51)),
                       (1203, 160, 59, layer(total=2, power=3))])
        self.assertEqual([v["review"] for v in findings(data)], ["transition"] * 4 + ["faint"])

    def test_do_not_bridge_another_camera_or_a_clock_reset(self):
        full = layer(2289, 4064, 201)
        data = report([(80, 33, 194, full), (81, 0, 73, layer()),
                       (82, 1, 350, full), (90, 2, 762, full)])
        data["shadows"][2]["scene"] += 1
        self.assertEqual([v["review"] for v in findings(data)], ["art", "empty", "art", "art"])

    def test_visible_art_still_emits_a_lead(self):
        data = report([(457, 61, 841, layer(2601, 3321, 239))])
        found, = findings(data)
        self.assertEqual((found["change"], found["review"]), ("added", "art"))
        self.assertEqual(strength(dict(pictures=layer(121, 135, 8), other=layer()), 140), "sparse")

    def test_wrong_side_or_incomplete_measurement_fails(self):
        data = report([(700, 110, 258, layer(0, 5, 9))])
        data["neighbors"][0]["side"] = "left"
        with self.assertRaises(ValueError):
            list(findings(data))
