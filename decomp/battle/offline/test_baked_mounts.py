"""Attribution tests use synthetic actor traces, without a disc or an emulator."""
from dataclasses import replace
import struct
import unittest

from baked_mounts import Raster, inspect, Pose, Window, classify, intervals, selected, verify


def bits(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def sequence(num, x=-430, first=45):
    return [Pose(i, first + i // 2, x, 16, 1) for i in range(num)]


class MountTiming(unittest.TestCase):
    def test_held_across_advancing_script(self):
        points = [replace(v, x=v.x + v.field % 8) for v in sequence(88)]
        start, stop, jump = tuple(intervals(points, 6))[0]
        self.assertEqual((start.clock, stop.clock, jump), (45, 88, 0))
        item = Window(1, 2, 3, 4, 128, start, stop, jump)
        self.assertEqual(item.picks(), [0, 3, 43, 84, 87])
        self.assertEqual(list(item.picks(True)), list(range(88)))

    def test_wide_target_and_walk(self):
        points = [replace(v, scale=2.8) for v in sequence(8, 900)]
        self.assertEqual(len(list(intervals(points, 6))), 1)
        self.assertFalse(list(intervals(sequence(9, -3400), 6)))
        slide = [replace(v, x=-370 - v.field * 20) for v in sequence(12)]
        self.assertFalse(list(intervals(slide, 6)))

    def test_clock_reset_and_gap(self):
        points = sequence(6) + [replace(p, field=p.field + 6) for p in sequence(6)]
        self.assertEqual(len(list(intervals(points, 6))), 2)
        points = sequence(13)
        del points[6]
        self.assertEqual(len(list(intervals(points, 6))), 2)

    def test_flash_and_nearby_motion(self):
        points = sequence(3, 0)
        points[1] = replace(points[1], x=433)
        one, = intervals(points, 6)
        self.assertEqual(one[0].field, 1)
        self.assertEqual(one[1].field, 1)
        self.assertEqual(one[2], 433)

    def test_track_instance_camera_and_float(self):
        # Same relative header, two instances, two cameras plus a shadow.
        roots = b"".join(f"{t},3,{t // 6},{t % 6},-1,-1\n".encode() for t in range(12))
        positions = b"".join(
            f"{t},776,{node},{kind},0,0,0,{bits(2048+x)},{bits(2048)},{bits(1)},0,0\n".encode()
            for t in range(12) for node, kind, x in ((30, 128, -440), (34, 128, 441), (38, 130, -440)))
        found = list(selected(roots, positions, 6))
        self.assertEqual(len(found), 4)
        self.assertEqual({(v.camera, v.node, v.start.x) for v in found},
                         {(j, n, x) for j in [0, 1] for n, x in [(30, -440), (34, 441)]})
        with self.assertRaises(ValueError):
            list(selected(roots, positions.replace(str(bits(1608)).encode(), b"2143289344"), 6))


class RasterEvidence(unittest.TestCase):
    def setUp(self):
        poses = sequence(8, -480)
        self.window = Window(3, 1, 30, 776, 128, poses[0], poses[-1], 0)
        self.items = {(f, 30, 776, 128): dict(t=f, slot=4, parts=14, tested=1,
                                              x=2048 - 596, left=0, right=0, mid=0)
                      for f in range(8)}

    def test_actual_not_reference_position(self):
        self.items[3, 30, 776, 128]["left"] = 6
        r = classify(self.window, self.items)
        self.assertEqual((r["state"], r["reference"], r["rendered"], r["visible"]), ("edge", -480, -596, 1))
        self.items[3, 30, 776, 128]["mid"] = 3
        self.assertEqual(classify(self.window, self.items)["state"], "overlap")

    def test_dense_and_sampled(self):
        self.items[2, 30, 776, 128]["right"] = 1
        self.assertEqual(classify(self.window, self.items)["visible"], 0)
        self.assertEqual(classify(self.window, self.items, dense=True)["visible"], 1)

    def test_missing_and_occluded(self):
        self.assertEqual(classify(replace(self.window, node=34), self.items)["state"], "missing")
        for r in self.items.values():
            r.update(tested=0, left=100)
        self.assertEqual(classify(self.window, self.items)["state"], "outside")
        for r in self.items.values():
            r["parts"] = 0
        self.assertEqual(classify(self.window, self.items)["state"], "empty")

    def test_unmeasured_centre_cannot_clear_a_window(self):
        held = self.items[0, 30, 776, 128]
        held.update(x=2048 - 215, tested=0, parts=2, left=40)
        row = classify(self.window, self.items)
        self.assertEqual((row["state"], row["visible"], row["missing"]), ("missing", 0, 1))
        self.items[3, 30, 776, 128]["right"] = 39
        row = classify(self.window, self.items)
        self.assertEqual((row["state"], row["visible"], row["missing"]), ("edge", 1, 1))

    def test_cached_trace_preserves_empty_and_missing(self):
        # Empty input is legitimate for a camera without mounts. No replay is
        # needed to scan an intact primary receipt in this case.
        args = (None, {}, None, (b"route", b""), {"mounts": 0}, 6, False)
        self.assertEqual(inspect(*args, b""), ([], 0, 0))
        with self.assertRaisesRegex(ValueError, "truncated actor trace"):
            inspect(*args, b"1,2,3\n")

    def test_recycled_node_needs_matching_evidence(self):
        old = 0, 30, 776, 128
        new = 0, 30, 991, 2
        data = Raster()
        data.update(self.items)
        del data[old]
        data[new] = dict(parts=0, tested=0)
        for new_id, kind, count, children, depth in [(990, 2, 1, 0, 0), (991, 129, 1, 0, 0),
                                                      (991, 2, 2, 0, 0), (991, 2, 1, 1, 0),
                                                      (991, 2, 1, 0, 1)]:
            row = f"mount lifetime 1\n0,30,776,128,{new_id},{kind},{count},{children},{depth}\n"
            data.retire({old}, row.encode())
            self.assertEqual(classify(self.window, data)["missing"], 1)
        witness = b"mount lifetime 1\n0,30,776,128,991,2,1,0,0\n"
        data[new]["parts"] = 1
        data.retire({old}, witness)
        self.assertFalse(data.retired)
        data[new]["parts"] = 0
        data.retire({old}, witness)
        after = classify(self.window, data)
        self.assertEqual((after["missing"], after["retired"], after["tested"]), (0, 1, after["samples"] - 1))
        self.assertNotIn(old, data)

    def test_timing_must_match(self):
        good = dict(calls=7), b"r", b"s", b""
        verify((b"r", b"s"), dict(calls=7), good)
        with self.assertRaisesRegex(ValueError, "route or camera"):
            verify((b"r", b"cut"), dict(calls=7), good)
        with self.assertRaisesRegex(ValueError, "execution"):
            verify((b"r", b"s"), dict(calls=6), good)


if __name__ == "__main__":
    unittest.main()
