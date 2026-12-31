import json
import unittest
from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from baked_entry_plan import Sample, beats, bind, clearance, extend, select
from baked_entry_trial import apply, certify, combine, edits
from baked_entry_solve import candidate
from baked_review import digest
from wide_mount_holds import Hold


def at(t, x, visible, original=0, strength=80):
    return Sample(t + 1, t, x, visible, original, visible if x < 0 else 0,
                  visible if x > 0 else 0, strength if visible else 0)


def transfer(sign=1):
    return ([at(t, sign*590, 0) for t in range(6)]
            + [at(t, sign*(575-2*t), 2500, 22) for t in range(6, 17)]
            + [at(17, 20, 4000, 5000), at(18, -sign*530, 0)])


def approach():
    # A real exit, a small tip, a gap, a second slow visit, then a true approach.
    return ([at(0, 520, 2400, 1500), at(1, -165, 2300, 2600), at(2, -700, 500, 450)]
            + [at(t, -700 + 9*(t-2), 25, 4 if t == 5 else 0) for t in range(3, 6)]
            + [at(t, -650, 0) for t in range(6, 14)]
            + [at(t, -600 + 3*(t-14), 280, 0) for t in range(14, 26)]
            + [at(26, -510, 1100, 35), at(27, -450, 1550, 340),
               at(28, -390, 2900, 1600), at(29, -330, 4800, 3200),
               at(30, -170, 0), at(31, -130, 6500, 7900)])


class EntryPlan(unittest.TestCase):
    def test_hold_with_a_real_but_tiny_original_tip(self):
        for sign in (-1, 1):
            hit = select(transfer(sign), 6, 16)
            self.assertEqual((hit.side, hit.first, hit.last, hit.release), (sign, 6, 16, 17))
            old = Hold(19, 1, 11, 0, 2, 5, 10, sign*84)
            self.assertEqual(extend(hit, old), replace(old, through=16, end=16))
            self.assertIsNone(extend(hit, replace(old, push=-old.push)))

    def test_split_visits_and_protected_fly_by(self):
        hit = select(approach(), 14, 29)
        self.assertEqual((hit.first, hit.last, hit.release, hit.anchor), (3, 25, 29, 30))
        self.assertEqual(hit.episodes, ((3, 5), (14, 25)))
        self.assertEqual((hit.visible, hit.strong), (15, 12))

    def test_does_not_consume_previous_actor_visibility(self):
        route = approach()
        route[5] = at(5, -673, 90, 83)
        self.assertEqual(select(route, 14, 29).first, 14)

    def test_real_unit_in_original(self):
        rows = transfer()
        rows[11] = at(11, 553, 3800, 1600)
        self.assertIsNone(select(rows, 6, 16))

    def test_short_legal_crossing(self):
        self.assertIsNone(select(transfer(), 6, 16, minimum=12))
        rows = [at(0, 610, 0), at(1, 485, 2400, 0), at(2, 350, 7100, 4900), at(3, 180, 8300, 9500)]
        self.assertIsNone(select(rows, 1, 2, minimum=2))

    def test_missing_gap_or_centre(self):
        rows = transfer()
        rows[5] = at(5, 570, 1)
        self.assertIsNone(select(rows, 6, 16))
        rows = transfer()
        rows[17] = at(17, 20, 0)
        self.assertIsNone(select(rows, 6, 16))

    def test_clock_discontinuity_and_large_drift(self):
        rows = transfer()
        for data in (rows[:4]+rows[5:], rows[:6]+[rows[5]]+rows[6:],
                     rows[:5]+[replace(rows[5], x=5, clock=4)]+rows[6:]):
            with self.assertRaises(ValueError):
                beats(data)

    def test_original_on_either_field_is_a_veto(self):
        rows = [replace(a, field=i+1) for i, a in enumerate(x for x in transfer() for _ in range(2))]
        self.assertEqual(select(rows, 6, 16).strong, 22)
        rows[16] = replace(rows[16], plain=2000)
        self.assertIsNone(select(rows, 6, 16))

    def test_wrong_side_and_dim_burst(self):
        rows = transfer()
        rows[7] = replace(rows[7], left=1, right=2499)
        self.assertIsNone(select(rows, 6, 16))
        self.assertIsNone(select([replace(q, power=5) if q.wide else q for q in transfer()], 6, 16))

    def test_contours_bridge_and_release(self):
        hit = select(approach(), 14, 29)
        legs = clearance(hit, {t: 50 if t >= 14 else 82 for t in range(3, 26)})
        self.assertEqual(legs[0], (3, 5, -120, -120))
        self.assertEqual(legs[-2:], [(14, 25, -80, -80), (26, 28, -60, -20)])
        self.assertEqual([t for a, b, *_ in legs for t in range(a, b+1)], list(range(3, 29)))
        for bad in (0, 340):
            with self.assertRaises(ValueError):
                clearance(hit, {t: bad for t in range(3, 26)})

    def test_ground_pair_by_owner_not_track_order(self):
        tracks = [(1, 50, 130, 1, 2), (3, 64, 130, 0, 2), (7, 90, 128, 1, 2)]
        self.assertEqual(bind(tracks, 90, 1, 2), (7, 1))
        self.assertEqual(bind(tracks[1:], 90, 1, 2), (7, None))
        for v in (tracks+[tracks[0]], tracks+[tracks[2]], tracks[:2], tracks+[(5, 77, 131, 1, 2)]):
            with self.assertRaises(ValueError):
                bind(v, 90, 1, 2)


def movement():
    rows = approach()
    window = select(rows, 14, 29)
    return dict(camera=4, actor=15, role=1, member=2, shadow=3, window=asdict(window),
                depth={t: 44 for t in range(window.first, window.last+1)},
                samples=[asdict(p) for p in rows])


def record(key, note):
    return dict(edition="sp", n=24, source="raw", baked="old", owner="sp",
                number=24, key=key, report=[note])


def cleared(note):
    rows = approach()
    low, high = note["window"]["first"], note["window"]["last"]
    return [replace(p, wide=0, left=0, right=0, power=0) if low <= p.clock <= high else p for p in rows]


class Trial(unittest.TestCase):
    def test_fit_largest_model_per_exposure(self):
        a, b = movement(), movement()
        b["depth"][5] = 100
        p, = combine([record("x", a), record("y", b)])
        self.assertEqual(p["legs"][0], (3, 5, -144, -144))
        self.assertEqual(p["legs"][-2], (14, 25, -72, -72))
        self.assertEqual(p["cases"], ["x", "y"])

    def test_contested_window(self):
        a, b = movement(), movement()
        b["window"]["release"] += 1
        with self.assertRaisesRegex(ValueError, "boundaries"):
            combine([record("x", a), record("y", b)])

    def test_ambiguous_shadow_is_not_a_proposal(self):
        a = movement()
        a["review"] = "multiple tracks"
        with self.assertRaisesRegex(ValueError, "multiple tracks"):
            combine([record("x", a)])

    def test_motion_and_shadow_are_coupled(self):
        base = SimpleNamespace(returning={}, motion={}, pushes={})
        plan = combine([record("x", movement())])
        apply(base, plan)
        body, ground = (a["TWP", 24][2, 4] for a in (base.returning, base.motion))
        self.assertEqual([p[3:] for p in body], [p[2:] for p in ground])
        self.assertEqual(ground[0][:2], (15, 3))
        self.assertEqual(body[0][:3], (15, 1, 2))
        with self.assertRaisesRegex(ValueError, "overlap"):
            apply(base, plan)

    def test_shared_member_references_owner_and_shadows(self):
        data = record("shared", movement())
        data.update(edition="best", owner="sp", number=61)
        change, = edits(combine([data]))
        self.assertEqual(change["add"]["unit-pushes-moving.csv"][0][:6], ["sp", 61, 4, 15, 1, 2])
        self.assertEqual(change["add"]["shadow-pushes-moving.csv"][0][:5], ["sp", 61, 4, 15, 3])

    def test_stale_hold(self):
        w = select(transfer(), 6, 16)
        h = Hold(24, 4, 15, 0, 2, 5, 10, 84)
        note = dict(camera=4, actor=15, role=1, member=2, shadow=None, window=asdict(w),
                    prior=asdict(h), hold=asdict(extend(w, h)))
        plan = combine([record("x", note)])
        base = SimpleNamespace(returning={}, motion={}, pushes={("TWP", 24): {(2, 4): {15: list(h.legs())}}})
        apply(base, plan)
        self.assertTrue(edits(plan)[0]['retain_check_column'])
        self.assertEqual(base.pushes["TWP", 24][2, 4][15], list(extend(w, h).legs()))
        with self.assertRaisesRegex(ValueError, "existing hold changed"):
            apply(base, plan)

    def test_no_pixel_tolerance_in_verified_window(self):
        note = movement()
        trial = cleared(note)
        self.assertEqual(certify(note, trial, [])["remaining"], [])
        trial[4] = at(4, trial[4].x, 1, strength=1)
        q = certify(note, trial, [(4, 3, 1, "alone")])
        self.assertEqual(q["remaining"], [(4, 5, 1)])
        self.assertEqual(q["orphan"], [(3, 4, 1, "alone")])

    def test_real_entry_cannot_disappear(self):
        note = movement()
        trial = cleared(note)
        trial[26] = at(26, trial[26].x, 0, original=35)
        with self.assertRaisesRegex(ValueError, "entrance obscured"):
            certify(note, trial, [])

    def test_plain_image_and_previous_visit_are_guarded(self):
        note = movement()
        for i, update in [(1, {"wide": 5000}), (3, {"plain": 1})]:
            trial = cleared(note)
            trial[i] = replace(trial[i], **update)
            with self.assertRaises(ValueError):
                certify(note, trial, [])


class CompareData(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        base = Path(folder.name)
        old = base / "old" / "media"
        self.new = base / "new" / "media"
        self.name = "5-32.dat"
        for root, data in [(old, b"old"), (self.new, b"new")]:
            root.mkdir(parents=True)
            (root.parent / "voice.msh").write_bytes(b"timing")
            (root / self.name).write_bytes(data)
            desc = dict(tables="base", voice=digest(b"timing"),
                        members=[[5, "TWP", 24, 32, 3, 3, digest(data)]])
            (root / "manifest.json").write_text(json.dumps(desc))
        self.guard = SimpleNamespace(args=SimpleNamespace(media=old), members={24: desc["members"][0]})
        self.records = [dict(n=24, baked=digest(b"old"), report=[{}])]

    def test_changed_input_matches_its_own_manifest(self):
        data = candidate(self.guard, self.new, self.records)
        self.assertEqual(data, {24: dict(before=digest(b"old"), after=digest(b"new"), size=3)})

    def test_wrong_manifest_or_timing_is_not_accepted(self):
        (self.new / self.name).write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "changed candidate"):
            candidate(self.guard, self.new, self.records)
        (self.new.parent / "voice.msh").write_bytes(b"new timing")
        with self.assertRaisesRegex(ValueError, "voice or media"):
            candidate(self.guard, self.new, self.records)

    def test_layout_identifies_the_same_actor_data(self):
        manifest = self.new / "manifest.json"
        data = json.loads(manifest.read_bytes())
        data["members"][0][3] += 1
        manifest.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "layout"):
            candidate(self.guard, self.new, self.records)


if __name__ == "__main__":
    unittest.main()
