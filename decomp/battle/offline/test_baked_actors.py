"""A negative regression must fail even with no visible or tested field."""
from dataclasses import replace
import struct
import unittest
from unittest.mock import Mock, patch

from baked_actors import Item, choose, remaining, resolve, result
from wide_mount_holds import Hold


class ReviewedActors(unittest.TestCase):
    def setUp(self):
        self.item = Item(513, 1, 25, 29, 38, 900, 128)

    def test_displacement_uses_original_actor_number(self):
        h = Hold(513, 1, 25, 29, 29, 38, 38, -112)
        original = [(20, 300, 129), (25, 500, 128)]
        baked = [(26, 350, 129), (40, 900, 128)]
        with patch("baked_actors.actor_ids", side_effect=[original, baked]):
            self.assertEqual(list(resolve(513, [h], Mock(), b"")), [self.item])
        with patch("baked_actors.actor_ids", side_effect=[original, baked[1:]]):
            with self.assertRaisesRegex(ValueError, "changed TWP"):
                list(resolve(513, [h], Mock(), b""))

    def test_exact_camera_and_interval(self):
        roots, records = [], []
        x, = struct.unpack("<I", struct.pack("<f", 2048.))
        for frame, (camera, clock, tag) in enumerate([(1, 28, 900), (1, 29, 900), (1, 29, 900),
                                                         (1, 38, 900), (1, 39, 900), (0, 30, 900), (1, 36, 450)]):
            roots.append(f"{frame},2,{camera},{clock},-1,-1")
            records.append(f"{frame},{tag},26,128,0,0,0,{x},{x},1065353216,0,0")
        # Do not drop centre positions from a known hold. The movement might be missing.
        requests = choose([self.item], "\n".join(roots).encode(), "\n".join(records).encode())
        self.assertEqual(requests[self.item], {(1, 26, 29), (2, 26, 29), (3, 26, 38)})

    def test_one_visible_field_counts(self):
        matched = {(1, 20, 29), (2, 20, 29)}
        rows = {(i, 20, 900, 128): dict(tested=1, left=i-1, right=0) for i in [1, 2]}
        self.assertEqual(result(self.item, matched, rows),
                         dict(fields=2, tested=2, retired=0, missing=0, visible=1, pixels=1, field=2))

    def test_preliminary_counts_are_not_raster_evidence(self):
        rows = {(1, 20, 900, 128): dict(tested=0, left=57, right=0, parts=20, x=2048-655),
                (2, 20, 900, 128): dict(tested=0, left=57, right=0, parts=20, x=2048-80),
                (3, 20, 900, 128): dict(tested=0, left=0, right=0, parts=0, x=2048)}
        # The centre skip and the absent fourth instance need investigation.
        stats = result(self.item, {(i, 20, 29) for i in range(1, 5)}, rows)
        self.assertEqual((stats["visible"], stats["missing"], stats["tested"]), (0, 2, 0))

    def test_an_unreached_hold_stays_open(self):
        other = replace(self.item, camera=2, last=29)
        coverage = {self.item: set(range(29, 39)) - {37}}
        self.assertEqual(remaining([self.item, other], coverage), {other: [29], self.item: [37]})
        self.assertFalse(remaining([self.item], {self.item: set(range(29, 39))}))


if __name__ == "__main__":
    unittest.main()
