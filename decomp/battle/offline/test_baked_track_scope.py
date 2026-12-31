"""Regression checks for relocation and shared camera tracks. No disc or emulator required."""
import struct
import unittest

from baked_track_scope import allow, compare, resolved


def fixture():
    # Second camera's child points to the first camera's only shadow.
    head = bytes((0, 0, 2, 0)) + bytes(4) + struct.pack("<III", 0, 7, 12)
    first = struct.pack("<IIII", 2, 0, 1, 3) + bytes(4) + bytes((0, 130)) + bytes(6)
    second = struct.pack("<IIII", 2, 0, (-6) & 0x3fffffff, 1) + bytes(4)
    return bytearray(head + first + second)


class Archive:
    def resources(self, n, buf):
        yield 2, 0, len(buf)


class TestResolved(unittest.TestCase):
    def test_shared_track(self):
        arc = Archive()
        first = fixture()
        last = first.copy()
        last[44] = 1
        with self.assertRaisesRegex(ValueError, "edited other tracks"):
            allow(arc, 1, first, last, {(2, 0, 1)})
        result = allow(arc, 1, first, last, {(2, 0, 1), (2, 1, 1)})
        self.assertEqual(result["raw"], [(2, 0)])
        self.assertEqual(result["actual"], [(2, 0, 1), (2, 1, 1)])

    def test_changed_group(self):
        a = fixture()
        b = a.copy()
        b[0] = 4
        with self.assertRaisesRegex(ValueError, "sequence or allocation"):
            compare(resolved(Archive(), 1, a), resolved(Archive(), 1, b))

    def test_upper_parent(self):
        x = resolved(Archive(), 1, fixture())
        y = resolved(Archive(), 1, fixture())
        up, _, h = y[2, 1][1][1]
        y[2, 1][1][1] = (up, 1, h)
        with self.assertRaisesRegex(ValueError, "parent changed"):
            compare(x, y)

    def test_missing_track(self):
        a = fixture()
        with self.assertRaisesRegex(ValueError, "missing"):
            allow(Archive(), 1, a, a, {(2, 0, 1)})

    def test_changed_camera(self):
        a = fixture()
        b = a.copy()
        b[22] ^= 1
        with self.assertRaisesRegex(ValueError, "sequence or allocation"):
            allow(Archive(), 1, a, b, {(2, 0, 1)})


if __name__ == "__main__":
    unittest.main()
