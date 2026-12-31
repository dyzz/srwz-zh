import unittest
from baked_rear_ground import detached


def row(t, **overrides):
    return dict(group=9, scene=1, kind=130, role=1, slot=5, member=1, tag=100, field=2*t, clock=t,
                left=230, middle=0, right=0, plain=0, x=-450., plain_x=-450., peak=50,
                verdict="new", actors="230/420/5/0", plain_actors="230/420/5/0") | overrides


def trace(n=6, **attrs):
    return [row(t, **attrs) | dict(field=2*t+i) for t in range(n) for i in range(2)]


def pick(rows):
    return list(detached(dict(shadows=rows)))


class TestGround(unittest.TestCase):
    def test_distinct_members_and_sides(self):
        marks = trace() + trace(tag=88, member=2, slot=6, x=450, plain_x=450, left=0, right=180,
                                actors="125/530/6/0")
        hits = pick(list(reversed(marks)))
        self.assertEqual({(p["side"],p["member"],p["bright"]) for p in hits},
                         {("left",1,12),("right",2,12)})

    def test_never_hide_draws_inside_original(self):
        for kwargs in (dict(plain=1), dict(middle=1), dict(actors="229/100/5/1"),
                       dict(plain_actors="338/200/5/4"), dict(actors=""), dict(verdict="alias"),
                       dict(verdict="lost_owner"), dict(x=-319), dict(x=351), dict(role=0),
                       dict(kind=131), dict(left=3), dict(peak=3, left=2900)):
            self.assertFalse(pick(trace(**kwargs)), kwargs)

    def test_do_not_bridge_cuts_or_reappearances(self):
        rows = trace()
        for part in (dict(group=5), dict(slot=6), dict(member=2), dict(scene=3), dict(tag=101)):
            self.assertFalse(pick(rows[:6]+[r | part for r in rows[6:]]))
        self.assertFalse(pick(rows[:5]+rows[7:]))
        self.assertFalse(pick(rows[:6]+[r | dict(clock=r["clock"]-3) for r in rows[6:]]))
        self.assertFalse(pick(rows[:6]+[rows[6] | dict(plain=1)]+rows[7:]))

    def test_dialogue_hold_not_four_clocks(self):
        self.assertFalse(pick([r | dict(clock=0) for r in trace()]))

    def test_weak_leads_keep_their_ends(self):
        rows=trace()
        rows[0]["peak"]=1
        rows[-1]["left"]=1
        item,=pick(rows)
        self.assertEqual((item["begin"], item["end"], item["bright"]), (0,11,10))

    def test_long_pause_has_its_own_reason(self):
        rows = [r | dict(clock=313) for r in trace(12)]
        item, = pick(rows)
        self.assertEqual((item["first"], item["last"], item["held"]), (313, 313, 24))
        self.assertFalse(pick(rows[:-1]))
        self.assertFalse(pick(rows[:10] + [rows[10] | dict(peak=1)] + rows[11:]))

    def test_mirrored_camera_requires_consistent_position(self):
        item, = pick(trace(x=540, plain_x=520))
        self.assertEqual((item["side"], item["mirrored"]), ("left", True))
        item, = pick(trace(x=-540, plain_x=-520, left=0, right=220))
        self.assertEqual((item["side"], item["mirrored"]), ("right", True))

    def test_bad_input(self):
        for marks in (trace()+trace(),trace(x=float("nan")),trace(peak=-1)):
            with self.assertRaises(ValueError):
                pick(marks)

if __name__ == "__main__":
    unittest.main()
