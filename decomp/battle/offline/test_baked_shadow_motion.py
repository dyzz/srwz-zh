"""A TRI actor can leave a moving shadow even when no hold is reported."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from baked_shadow_motion import participant, score, select, tags


class ParticipantTests(unittest.TestCase):
    def setUp(self):
        self.script = bytearray(120)
        self.ordered = [(i + 3, 16 * i, 130 if i < 3 else 129) for i in range(6)]
        for (_, p, _), member in zip(self.ordered, (1, 0, 2, 1, 0, 2), strict=True):
            self.script[p + 5] = member

    def test_resolve_leader_and_both_escorts(self):
        poses = {(1, 4, i, offset + 3072, kind): [] for i, offset, kind in self.ordered[3:]}
        with patch("baked_shadow_motion.layout", return_value=self.ordered):
            self.assertEqual(tags(self.script, 4, poses, member=0), (3088, 3136))
            self.assertEqual(tags(self.script, 4, poses, member=1), (3072, 3120))
            self.assertEqual(tags(self.script, 4, poses, member=2), (3104, 3152))

    def test_reject_wrong_shadow_member(self):
        self.script[5] = 0
        with self.assertRaisesRegex(ValueError, "shadow owner"):
            participant(self.script, self.ordered, 1)

    def test_reject_duplicate_actor_shadow_pair(self):
        self.script[5] = self.script[53] = 0
        with self.assertRaisesRegex(ValueError, "ambiguous TRI member"):
            participant(self.script, self.ordered, 0)


class EscortShadowTests(unittest.TestCase):
    def test_unaccompanied_even_for_one_field(self):
        escort = dict(parts=4, tested=True, left=0, right=0)
        self.assertEqual(score(escort, (0, 71, 0, 0, 34)), (0, 71, 1))
        self.assertEqual(score(dict(escort, right=197), (0, 203, 0, 0, 57)), (197, 203, 0))
        self.assertEqual(score(escort, (0, 0, 17, 97, 80)), (0, 0, 0))
        self.assertEqual(score(dict(parts=0, tested=False), (3, 0, 0, 0, 4)), (0, 3, 1))

    def test_centre_only_escort_is_visible(self):
        actor = dict(parts=3, tested=True, left=0, mid=456, right=0)
        self.assertEqual(score(actor, (0, 42, 300, 0, 5)), (456, 42, 0))

    def test_body_on_other_side_is_not_an_owner_here(self):
        escort = dict(parts=4, tested=True, left=155, right=0)
        self.assertEqual(score(escort, (0, 3, 0, 0, 5)), (155, 3, 1))

    def test_missing_owner_and_central_skips_do_not_pass(self):
        for owner in (None, dict(parts=1, tested=False, x=2102)):
            with self.assertRaisesRegex(ValueError, "unmeasured"):
                score(owner, (0, 0, 0, 0, 0))

    def setUp(self):
        self.roots = b"485,5,4,81,-1,-1,196,7,99\n486,5,4,81,-1,-1,196,7,99\n487,5,4,82,-1,-1,196,8,99\n"
        self.key = (5, 4, 712, 35, 129)
        self.poses = {self.key: [SimpleNamespace(field=f, clock=t) for f, t in [(485, 81), (486, 81), (487, 82)]]}
        self.ground = [SimpleNamespace(kind=130, field=f, offset=21) for f in (485, 486, 487)]

    def fields(self):
        return select(self.roots, self.poses, self.ground, 4, 21, 35, 81, 82)

    def test_repeated_clock_keeps_both_submitted_fields(self):
        self.assertEqual([(f, t, n) for f, (t, n, _) in self.fields().items()],
                         [(485, 81, 712), (486, 81, 712), (487, 82, 712)])

    def test_wrong_instance_fails(self):
        self.poses[5, 4, 713, 35, 129] = self.poses[self.key][:1]
        with self.assertRaisesRegex(ValueError, "ambiguous escort"):
            self.fields()

    def test_missing_submission_fails(self):
        self.ground.pop()
        with self.assertRaisesRegex(ValueError, "missing ground submission"):
            self.fields()

    def test_wrong_camera_fails(self):
        self.roots = self.roots.replace(b"487,5,4", b"487,5,0")
        with self.assertRaisesRegex(ValueError, "missing TRI clocks"):
            self.fields()
