"""Stage timing fixtures independent of game files and C++ compilation."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from baked_stage_timing import (PROFILES, adjusted_header, comparison, fields,
                                observed_fields, timing_environment)


class StageTiming(TestCase):
    def test_clean_environment_for_each_trial(self):
        original = dict(VOICE_LAG="3", BAKED_LOAD_DELAYS="1")
        self.assertEqual(timing_environment(original, PROFILES[0]), original)
        self.assertEqual(len(set(PROFILES)), 5)
        for profile in PROFILES:
            bank, background, voice = profile
            out = timing_environment(original, profile)
            self.assertEqual("TEST_SHORT_BANK" in out, bool(bank))
            self.assertEqual("TEST_SHORT_BG" in out, bool(background))
            self.assertEqual(int(out["VOICE_LAG"]), 3 + voice)
        self.assertEqual(original, dict(VOICE_LAG="3", BAKED_LOAD_DELAYS="1"))

    def test_cannot_carry_over_another_wait(self):
        for key in ("BAKED_NEAR_LAG", "TEST_SHORT_BG", "TEST_SHORT_BANK"):
            with self.assertRaises(ValueError):
                timing_environment({"VOICE_LAG": "0", key: "1"}, PROFILES[0])
        with self.assertRaises(ValueError):
            timing_environment(dict(VOICE_LAG="0"), (0, 0, -2))

    def test_instrument_only_two_known_hooks(self):
        header = Path(__file__).with_name("baked_waits.hpp").read_text()
        trial = adjusted_header(header)
        changed = [(x.strip(), y.strip()) for x, y in zip(header.splitlines(), trial.splitlines(),
                                                           strict=True) if x != y]
        self.assertEqual(len(changed), 2)
        self.assertIn("back &&", changed[0][1])
        self.assertIn("TEST_SHORT_BANK", changed[1][1])
        for incompatible in ("", header + header, trial):
            with self.assertRaises(ValueError):
                adjusted_header(incompatible)

    def test_no_mixing_different_runs_to_claim_a_match(self):
        actual = fields([(50, 9, 0), (51, 9, 0), (52, 9, 1), (53, 9, 1)])
        a = fields([(1, 9, 0), (2, 9, 0), (3, 9, 1)])
        b = fields([(1, 9, 0), (2, 9, 1), (3, 9, 1)])
        self.assertFalse(comparison(a, actual)["complete"])
        self.assertFalse(comparison(b, actual)["complete"])
        self.assertFalse(comparison(actual, a)["complete"])
        self.assertTrue(comparison(actual, actual)["complete"])
        other = fields([(50, 9, 0), (51, 9, 0), (52, 9, 2), (53, 9, 2)])
        wrong = comparison(other, actual)
        self.assertFalse(wrong["complete"])
        self.assertIsNone(wrong["hold_deltas"])

    def test_wrong_stage_formation_or_truncated_log(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            row = dict(edition="original", n=21, weapon="file", size=428)
            data = [[80, 13, 3], [81, 13, 3]]
            record = dict(edition="original", n=21, size=428, sha256="file", address=177, wide=1,
                          first=data[:1], last=data[-1:], turns=[[92, 1]], world_end=True, calls=2)
            (root / "start.ctx").write_bytes(b"three")
            (root / "cursors.json").write_text(json.dumps(data))
            (root / "receipt.json").write_text(json.dumps(record))
            self.assertEqual(observed_fields(root, row, b"three"), fields(data))
            with self.assertRaises(ValueError):
                observed_fields(root, row, b"two")
            (root / "cursors.json").write_text(json.dumps(data[:1]))
            with self.assertRaises(ValueError):
                observed_fields(root, row, b"three")
