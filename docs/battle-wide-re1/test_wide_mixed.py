"""check_wide_mixed.py and check_wide_shake.py: what they have to tell, and what not."""
from contextlib import nullcontext
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import check_wide_mixed as mixed
import check_wide_shake as shake

CLEAR = np.full((mixed.LOW, mixed.WIDTH, 3), 60.0)


class Mixed(unittest.TestCase):
    def run_play(self, team, alone=None):
        """What play() tells when the finished disc draws these, the source disc CLEAR."""
        made = iter(("finished", "source"))

        def frames(player, members, every, only=None):
            if player == "source":
                return {(0, 0, 30): CLEAR}
            return {(0, 0, 30): team if len(set(members)) == 3 else CLEAR if alone is None else alone}
        with (patch.object(mixed, "Replay", lambda *_: next(made)), patch.object(mixed, "frames", frames),
              patch.object(mixed, "TemporaryDirectory", lambda: nullcontext("x"))):
            return [q[1] for q in mixed.play(([(1, 2, 3)], None, 30, None))]

    def test_cover(self):
        """A piece of one attacker over the others is told, unless it does that alone too."""
        self.assertEqual(self.run_play(CLEAR), [])
        cover = CLEAR.copy()
        cover[40:80, 300:340] = 220
        self.assertEqual(self.run_play(cover), ["inside"])
        self.assertEqual(self.run_play(cover, cover), [])

    def test_line(self):
        """A piece that starts on the 4:3 line is told; one that crosses it is not."""
        past = CLEAR.copy()
        past[40:80, :106] = 220
        self.assertEqual(self.run_play(past), ["left"])
        self.assertEqual(self.run_play(past, past), [])
        through = CLEAR.copy()
        through[40:80, :140] = 62
        self.assertEqual(self.run_play(through), [])

    def test_places(self):
        """Each weapon is once in each place, never beside itself."""
        teams = mixed.teams(list(range(266)))
        for place in range(3):
            self.assertEqual(sorted(t[place] for t in teams), list(range(266)))
        self.assertTrue(all(len(set(t)) == 3 for t in teams))


class Shake(unittest.TestCase):
    def views(self, rows, half=shake.HALF169):
        return np.array([[(-half, y - 112), (half, y - 112), (-half, y + 112), (half, y + 112)] for y in rows], float)

    def test_reach(self):
        """An edge is looked past by what 16:9 sees above the text box; a level view sees as much as 4:3."""
        views = self.views((0, 20, 60))
        np.testing.assert_allclose(shake.reach(views, 112, False), (0, 0, 21), atol=1e-4)
        np.testing.assert_allclose(shake.reach(views, -100, True), (13, 0, 0), atol=1e-4)
        np.testing.assert_allclose(np.abs(shake.narrow(views)[..., 0]), 160, atol=1e-4)
        turned = views.copy()
        turned[:, 1::2, 1] += 60
        self.assertGreater(shake.reach(turned, 112, False)[1], shake.reach(shake.narrow(turned), 112, False)[1])

    def test_shakes(self):
        """What goes back is a shake, a pan is not; 4:3's own black is kept apart."""
        none = np.zeros(8)
        found = lambda far, disc=none: {k: (size, t) for k, size, t in shake.shakes(np.array(far, float), disc) if size}
        self.assertEqual(found([0, 0, 0, 8, 0, 0, 0, 0]), {(0, False): (8.0, 2)})
        self.assertEqual(found([0, 8, 16, 24, 32, 40, 48, 56]), {})
        self.assertEqual(found([0, 30, 0, 0, 0, 0, 0, 0]), {(1, False): (30.0, 0)})
        self.assertEqual(found([0, 0, 0, 8, 0, 0, 0, 0], none + 5), {(0, True): (8.0, 2)})
        slow = np.array([8, 8, 8, 0, 0, 0, 0, 0.0])
        self.assertEqual([q for q in shake.shakes(slow, none, moves=np.full(7, 9.0)) if q[1]], [])
        self.assertEqual([q[1:] for q in shake.shakes(slow, none, moves=np.zeros(7)) if q[1]], [(8.0, 2)])
        cut = [0, 0, 0, 1, 1, 0, 0, 0]
        self.assertEqual([size for _, size, _ in shake.shakes(np.array([0, 0, 0, 8, 0, 0, 0, 0.0]), none, cut) if size], [])


if __name__ == "__main__":
    unittest.main()
