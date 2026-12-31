"""Lossless key reduction for the long opening holds of TWP 660 and 646."""
import unittest

import numpy as np

from bake_wide_pieces import compact_holds


class CompactHolds(unittest.TestCase):
    def test_compact_only_the_sp_leader_shadow(self):
        from script_assets import EDITION
        from wide_cases import CASES
        case = CASES["TWP", 660]
        self.assertTrue(case.compact_holds)
        self.assertEqual(case.compact_ground, EDITION == "sp")

    def test_sp_shadow_does_not_change_unrelated_sequences(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from dataclasses import replace
        from unittest.mock import patch

        from bake_wide_pieces import Baker
        from script_assets import Archive, DISC, EDITION, resource
        from wide_cases import CASES
        from wide_tracks import native
        if EDITION != "sp":
            self.skipTest("SP only")

        def contents(buf):
            arc = Archive("TWP", DISC)
            out = {}
            for bank, lo, hi in arc.resources(660, buf):
                offsets = resource(buf, lo, hi).table
                for j, (a, b) in enumerate(zip(offsets, offsets[1:])):
                    self.assertNotIn((bank, j), out)
                    out[bank, j] = buf[a:b]
            return out

        # With one key per clock the new holds cross the allocation by 1776
        # bytes. The smaller bake changes pictures even before the attack.
        key = ("TWP", 660)
        with TemporaryDirectory() as tmp:
            native(Path(tmp))
            baker = Baker(Path(tmp))
            final, stats = baker.bake(*key)
            self.assertFalse(stats["too large"])
            self.assertTrue(baker.small)
            self.assertEqual(set(baker.motion.pop(key)), {(2, j) for j in range(5, 9)})
            old = replace(CASES[key], compact_ground=False)
            with patch.dict(CASES, {key: old}):
                original, _ = baker.bake(*key)
        before, after = contents(original), contents(final)
        self.assertEqual(before.keys(), after.keys())
        self.assertEqual({k for k in before if before[k] != after[k]},
                         {(2, j) for j in range(5, 9)})


    def test_no_motion_or_commands_lost(self):
        samples = np.zeros(176, dtype=[("x", "<i4"), ("cx", "<i4"), ("b", "<u4")])
        samples["x"] = -480
        samples["cx"][96:104] = -np.arange(1, 9) * 10
        samples["cx"][104:175] = -80
        samples["b"][96:175] = 1
        samples["x"][175] = -320
        keys = compact_holds(set(range(176)), {0: [], 42: [b"command"], 175: []}, samples)
        self.assertEqual(keys, [0, 42, 95, *range(96, 104), 174, 175])
        for a, b in zip(keys, keys[1:]):
            if b - a > 1:
                self.assertTrue((samples[a:b + 1] == samples[a]).all())

    def test_boundaries_and_missing_neighbors(self):
        data = np.zeros((9, 2), dtype="<f4")
        self.assertEqual(compact_holds({1, 2, 3, 5, 6, 7}, {}, data), [1, 3, 5, 7])
        data[2, 1] = -0.
        self.assertEqual(compact_holds({1, 2, 3}, {}, data), [1, 2, 3])
        self.assertEqual(compact_holds({0}, {}, data), [0])
        self.assertEqual(compact_holds(set(), {}, data), [])
