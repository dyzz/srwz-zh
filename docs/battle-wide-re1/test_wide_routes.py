"""Small replay tests for the 16:9 audit. No disc, compiler or runner required."""

import csv
from dataclasses import replace
import struct
import unittest

import check_wide_nodes as scan
import check_wide_routes as live


class WideRouteTests(unittest.TestCase):
    @staticmethod
    def fixture(scene=False):
        pose = bytearray(512)
        struct.pack_into("<f", pose, 176, 2048 + 376)
        if scene:
            pose[270] = pose[430] = 64
        key = bytes(8) + pose[240:292]
        row = scan.Track(2, 5, 8, 128, 0x100, "scene" if scene else "parent", key, True)
        payload = bytes(pose)
        pc = live.cap.POINTS[0 if scene else 1]
        return live.Update(pc, 100, 0x500000, 0x100, 0, payload, payload, payload), row

    def test_matrix_basis_and_control_header(self):
        k0 = self.fixture(False)[1].keys
        k1 = self.fixture(True)[1].keys
        for parent, kind, side, slot, keys, want in [
            (0, 128, 1, 3, k0, "parent"),
            (0, 130, 0, 0, k1, "scene"),
            (0, 130, 0, 0, k0 + k1, "switch"),
            (0, 128, 0, 0, k1 + k0, "switch"),
            (0, 129, 0, 0, k0, "custom"),
            (0, 131, 0, 0, k0, "custom"),
            (1, 128, 0, 0, k0, "nested"),
            (0, 128, 1, 4, k0, "slot"),
        ]:
            header = struct.pack("<BBHBB", parent, kind, len(keys) // 60, side, slot)
            self.assertEqual(scan.classify(header, keys), want)

    def test_strict_side_band(self):
        for sign in (1, -1):
            self.assertFalse(live.wing(sign * 320))
            self.assertTrue(live.wing(sign * 320.01))
            self.assertTrue(live.wing(sign * 426.66))
            self.assertFalse(live.wing(sign * 1280 / 3))

    def test_only_actor_x_can_change_at_return(self):
        u, r = self.fixture()

        def shifted(x, offset=176):
            a = bytearray(u.original)
            struct.pack_into("<f", a, offset, 2048 + x)
            return bytes(a)

        live.check_update(replace(u, output=shifted(432)), r)
        for pos in (344, 512, -432, float("nan")):
            with self.assertRaises(ValueError):
                live.check_update(replace(u, output=shifted(pos)), r)
        with self.assertRaisesRegex(ValueError, "other fields"):
            live.check_update(replace(u, output=shifted(432, 180)), r)
        with self.assertRaisesRegex(ValueError, "matrix branch"):
            live.check_update(replace(u, pc=live.cap.POINTS[0]), r)
        with self.assertRaisesRegex(ValueError, "unexpected correction"):
            live.check_update(
                replace(u, output=shifted(432)), replace(r, category="nested")
            )
        with self.assertRaisesRegex(ValueError, "current key"):
            live.check_update(u, replace(r, keys=bytes(59) + b"\x01"))

    def test_alignment_is_more_than_the_loading_shift(self):
        u, track = self.fixture()
        v = replace(u, frame=101)
        b = [replace(u, frame=102), replace(v, frame=103)]
        left = [u, v]
        self.assertEqual(live.align(1, {256: track}, left, b)[0]["shift"], 2)
        for field, value in [
            ("node", 1234),
            ("pc", u.pc + 4),
            ("original", bytes(512)),
            ("before", bytes(512)),
            ("frame", 105),
        ]:
            with self.assertRaises(ValueError):
                live.align(
                    1, {256: track}, left, [b[0], replace(b[1], **{field: value})]
                )

    def test_branch_totals(self):
        def rows(name):
            with (scan.DOC / f"wide-{name}.csv").open() as f:
                return list(csv.DictReader(f))

        keys = rows("switches")
        self.assertEqual((len(keys), len({r["index"] for r in keys})), (86, 25))
        counts = rows("routes")
        self.assertEqual(
            [
                sum(int(r[k]) for r in counts)
                for k in ("paired", "changed", "wing", "wing_frames", "switches")
            ],
            [16792, 1146, 122, 114, 9],
        )
        self.assertEqual(len(rows("transitions")), 9)
