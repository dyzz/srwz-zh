"""Tight bounds for the measured disappearance and the subsequent return."""
from dataclasses import replace
import hashlib
import unittest
from reviewed_returns import reviews, table
from shadow_waits import waits


class ReviewedReturns(unittest.TestCase):
    def setUp(self):
        self.review = next(r for r in reviews("sp", 675) if r.scene == 3)
        self.stop = waits("sp")[675]
        self.right = ("waits", 2, 3, 43, "", "right", 2, 3, 186, 3, 14, 0, 347)

    def test_changed_resources_require_new_evidence(self):
        digest = lambda x: hashlib.sha256(x).hexdigest()
        item = replace(self.review, original=digest(b"base"), baked=digest(b"new"))
        self.assertTrue(item.matches(b"base", b"new"))
        self.assertFalse(item.matches(b"old", b"new"))
        self.assertFalse(item.matches(b"base", b"later"))

    def test_picture_match_is_exact(self):
        self.assertTrue(self.review.entering(self.right))
        for i, value in enumerate(self.right):
            alt = 1 + value if isinstance(value, int) else "other"
            self.assertFalse(self.review.entering(self.right[:i] + (alt,) + self.right[i+1:]))
        self.assertFalse(self.review.entering(self.right[:-1]))
        self.assertFalse(replace(self.review, tip=0).entering(self.right))

    def test_ground_must_remain_in_one_verified_span(self):
        accept = self.review.hidden
        key = (2, 3, 4)
        self.assertTrue(accept(self.stop, key, range(100, 156)))
        self.assertTrue(accept(self.stop, key, [100, 185]))
        for times in ([], [99, 100], [100, 186], [132, 140], [0, 10], [185, 186]):
            self.assertFalse(accept(self.stop, key, times))
        self.assertFalse(accept((), key, [100, 185]))
        self.assertFalse(accept(self.stop, (2, 3, 5), [100, 185]))
        self.assertFalse(accept(self.stop, (1, 3, 4), [100, 185]))

    def test_distinct_cameras_and_editions(self):
        for edition, first, second in (("sp", 675, 684), ("original", 658, 667), ("best", 658, 667)):
            self.assertEqual({r.scene for r in reviews(edition, first)}, {3, 4, 13, 14})
            self.assertEqual({r.scene for r in reviews(edition, second)}, {3})
            self.assertFalse(reviews(edition, 48))
            self.assertEqual(sum(r.tip > 0 for r in reviews(edition, first)), 3)
            self.assertFalse(any(r.scene == 4 and r.tip for r in reviews(edition, first)))
        self.assertNotEqual(reviews("sp", 675)[0].baked, reviews("original", 658)[0].baked)
        self.assertEqual(reviews("original", 658), reviews("best", 658))
        self.assertTrue(table())
