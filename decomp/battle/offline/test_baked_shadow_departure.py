from unittest import TestCase

from baked_shadow_departure import departures, same_motion


def sequence():
    return [dict(group=0, scene=1, kind=130, role=0, slot=0, tag=2, member=0,
                 field=i + 1, clock=10 + (i + 1) // 2, left=0, middle=0,
                 right=700 if i < 3 else 30, plain=int(i == 0), peak=54 if i < 3 else 9,
                 actors="20/100/0/0", plain_actors="", x=x, y=55, plain_x=x,
                 verdict="new" if i else "both") for i, x in enumerate((419, 471, 471, 527, 527))]


class ShortExit(TestCase):
    def test_keep_faint_tail(self):
        (_, tail), = departures({"shadows": sequence()})
        self.assertEqual([x["field"] for x in tail], [2, 3, 4, 5])

    def test_ambiguous_or_visible(self):
        for key, value in (("actors", ""), ("actors", "20/100/0/1"), ("slot", 1),
                           ("role", 1), ("middle", 1), ("plain", 1), ("scene", 2),
                           ("clock", 19), ("field", 8), ("x", 400)):
            rows = sequence()
            rows[1][key] = value
            self.assertFalse(list(departures({"shadows": rows})), key)

    def test_mirror_other_camera_and_turn(self):
        a, = departures({"shadows": sequence()})
        rows = sequence()
        for r in rows:
            r.update(scene=7, tag=15, x=-r["x"]+2, plain_x=-r["x"], left=r["right"], right=0)
        b, = departures({"shadows": rows})
        self.assertTrue(same_motion(a, b))
        rows[-2]["x"] = -450
        c, = departures({"shadows": rows})
        self.assertFalse(same_motion(a, c))
