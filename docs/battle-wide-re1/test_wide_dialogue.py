"""Pause detection and the individual child poses missed by a camera-only check."""
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from bake_wide_pieces import Baker
from check_wide_dialogue import Dialogue, DialogueTimeline, independent, pauses
from script_assets import EDITION
from wide_holds import DIALOGUE, held_frames
from wide_player import archive, media, shot


class Pauses(unittest.TestCase):
    def test_wait_cue(self):
        seq = {"kinds": [133, 132], "cmds": [
            [(1, [b"\x09\0\x80"]), (2, [b"\x09\0\x01"]),
             (3, [b"\x08\0\x80"]), (4, [b"\x09"])],
            [(5, [b"\x09\0\x80"])]]}
        self.assertEqual(pauses(seq), {1})

    def test_loop_and_ambiguous_child(self):
        root = (1, 17, -1, 0, (), {"bank": 2, "index": 0})
        part = {"bank": 3, "index": 15, "live": [], "length": 4}
        row = (2, 1, 0, 7, (), part)
        f = [root, row]
        self.assertEqual(independent(f), (3, 15))
        self.assertEqual([x[1][1] for x in held_frames(f, (3, 15))], [0, 2, 3])
        self.assertEqual(f[1][1], 1)
        for other in ([root], [root, row, row]):
            self.assertIsNone(independent(other))
            with self.assertRaises(ValueError):
                list(held_frames(other, (3, 15)))
        part["live"] = [4]
        self.assertIsNone(independent(f))
        with self.assertRaises(ValueError):
            list(held_frames(f, (3, 15)))


@unittest.skipUnless(EDITION == "sp", "SP animation numbers")
class WaitingCameras(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.checker, cls.baker = Dialogue(tmp.name), Baker(tmp.name)

    def test_inherited_bank(self):
        c = self.checker
        c.start("TWP")
        c.c.check_start()
        lib = c.library(*media("TWP", 303))
        top = lib.seq(2, 0)
        samples = [[(2, 0, 90, t)] for t in range(90)]
        wait = [(2, 0, 90, 89), (3, 16, 105, 85), (3, 13, 32, 21), (3, 12, 52, 43)]
        samples.extend([wait, wait])
        poses = list(DialogueTimeline(lib).scheduled(top, samples))
        self.assertEqual(len(poses), 91)
        before, after = poses[-2:]
        self.assertEqual(before[0], after[0])
        self.assertEqual([r[1] for r in before[1]], [89, 84, 20, 42])
        self.assertEqual([(s["bank"], s["index"], s["length"], t)
                          for handle, t, *_, s in after[1]], wait)

    def loop(self, data):
        b = self.baker
        b.start("TWP", 680)
        lib = b.library(data, list(archive("TWP").resources(680, data)))
        for t, f, view in b.play(lib, (2, 0)):
            if t == 17:
                b.look(view)
                self.assertEqual(f[1][1], 1)
                for tick in range(f[1][-1]["length"]):
                    frame = f.copy()
                    frame[1] = (f[1][0], tick, *f[1][2:])
                    yield (shot(b.sc, frame, 0, 320, 480, 224).copy(),
                           shot(b.sc, frame, 1).copy())
                return
        self.fail("missing portrait")

    def test_portrait_full_loop(self):
        n = 680
        base = archive("TWP").read(n)
        first, = self.checker.check(n, base)[2]
        self.assertEqual(first[:8], (680, 2, 0, 17, 3, 15, 6, "left"))
        self.assertEqual(first[-2:], (31, 31))
        with patch.dict(DIALOGUE, {}, clear=True):
            partial, _ = self.baker.bake("TWP", n)
        rest, = self.checker.check(n, partial)[2]
        self.assertEqual(rest[-2:], (29, 31))
        complete, stats = self.baker.bake("TWP", n)
        self.assertFalse(stats["too large"])
        self.assertEqual(self.checker.check(n, complete)[2], [])
        seen = 0
        # Bake and compare separately. The player instance owns a native view.
        old = list(self.loop(base))
        for (plain, wide), (now, new) in zip(old, self.loop(complete), strict=True):
            np.testing.assert_array_equal(plain, now)
            np.testing.assert_array_equal(wide[:, 54:], new[:, 54:])
            self.assertFalse(np.array_equal(wide[:, :54], new[:, :54]))
            seen += 1
        self.assertEqual(seen, 31)

