"""Mounted positions from old keys, with and without an explicit intermediate key."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np

from baked_key_positions import curve, preview_members


def x_positions(times, coords, stop=None, slide=True):
    steps = np.asarray(times, dtype=np.int32)
    xy = np.array([(x, 40) for x in coords], dtype=np.int32)
    active = np.full(len(times), slide, dtype=bool)
    values = curve(steps, xy, active, stop or times[-1] + 1)
    assert (values[:, 1] == 40).all()
    return values[:, 0].tolist()


class TrialFiles(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.weapon = self.root / "TWP0611.dat"
        self.weapon.write_bytes(b"weapon")

    def test_read_common_files_alongside_weapons(self):
        for filename in ("TRICMN2.dat", "TRICMN0003.dat", "TRICMN4.dat"):
            (self.root / filename).write_bytes(b"common")
        trials = preview_members(self.root)
        self.assertEqual(set(trials), {("TWP", 611), ("TRICMN", 2), ("TRICMN", 3), ("TRICMN", 4)})
        self.assertEqual(trials["TRICMN", 2].name, "TRICMN2.dat")
        self.assertEqual(preview_members(self.root, [611]), {("TWP", 611): self.weapon})
        with self.assertRaisesRegex(ValueError, "no preview"):
            preview_members(self.root, [620])

    def test_do_not_choose_between_two_number_formats(self):
        for filename in ("TRICMN2.dat", "TRICMN0002.dat"):
            (self.root / filename).write_bytes(b"same")
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            preview_members(self.root)

    def test_one_valid_weapon_cannot_mask_a_bad_common_file(self):
        for filename, reason in [("TRICMN5.dat", "unsupported"), ("TRICMNx.dat", "invalid"),
                                 ("TRICMN2.dat", "missing")]:
            p = self.root / filename
            p.touch()
            with self.assertRaisesRegex(ValueError, reason):
                preview_members(self.root)
            p.unlink()


class PositionDrift(unittest.TestCase):
    def test_39_and_42_last_clock_before_exit(self):
        reference = x_positions([142, 148], [138, 264])
        self.assertEqual(reference, [138, 159, 180, 201, 222, 242, 264])
        rounded = x_positions(range(142, 149), range(138, 265, 21))
        self.assertEqual([142 + t for t, (a, b) in enumerate(zip(reference, rounded)) if a != b], [147])

    def test_296_drift_after_target(self):
        old = x_positions([149, 159], [117, 357])
        self.assertEqual([old[5], old[7], old[9]], [237, 284, 332])
        self.assertEqual(x_positions([149, 159], [-117, -357]), [-p for p in old])
        self.assertEqual(x_positions(range(149, 160), old), old)

    def test_hold_and_final_key(self):
        self.assertEqual(x_positions([4, 9], [19, 11], stop=12, slide=False), [19] * 5 + [11] * 3)
        self.assertEqual(x_positions([0], [21], stop=3), [21] * 3)
        self.assertEqual(x_positions([0, 1], [6, 0]), [6, 0])

    def test_do_not_interpolate_repeated_clocks(self):
        with self.assertRaises((ValueError, RuntimeError, AssertionError)):
            x_positions([0, 0], [1, 2])
