"""Run the matched SP animation helpers with bounded host inputs."""

import ctypes as ct
import shutil
import struct
import tempfile
import unittest

from test_bindings import native_adapter


class Helpers:
    def __init__(self, folder, opt):
        self.lib = native_adapter(folder, opt, "helper_replay")
        self.lib.replay_hit.restype = None
        self.out = (ct.c_int * 14)()

    def pool(self, header, tags, storage, n, stride):
        if not 2 <= n <= 1280 or not 1 <= stride <= 512:
            raise ValueError("pool bounds")
        result = ct.create_string_buffer(12 * n)
        if self.lib.replay_pool(header, tags, storage, n, stride, result) != n:
            raise ValueError("pool layout")
        return result.raw

    def tile(self, id_, key, wide, cache, before):
        if len(cache) != 2560 or len(before) != 24:
            raise ValueError("tile inputs")
        buf = ct.create_string_buffer(before, 24)
        rc = self.lib.replay_tile(id_, key, wide, cache, buf)
        return rc, buf.raw

    def icon(self, id_, key, mode, cache):
        if len(cache) != 2560:
            raise ValueError("icon cache")
        return self.lib.replay_icon(id_, key, mode, cache)

    def hit(self, values):
        if len(values) != 6:
            raise ValueError("feedback parameters")
        buf = ct.create_string_buffer(24)
        self.lib.replay_hit(*values, buf)
        return buf.raw

    def path(self, raw, flag):
        buf = ct.create_string_buffer(256)
        if self.lib.replay_path(raw, flag, buf) < 0:
            raise ValueError("path")
        return buf.value

    def begin(self, ids, kinds):
        if len(ids) != len(kinds) or len(ids) % 4 or not 4 <= len(ids) <= 48:
            raise ValueError("portrait input")
        rc = self.lib.replay_begin(ids, kinds, len(ids) // 4, self.out)
        return rc, tuple(self.out)

    def advance(self, busy, decoder, token):
        rc = self.lib.replay_advance(int(busy), decoder, token, self.out)
        return rc, tuple(self.out)


@unittest.skipUnless(shutil.which("clang"), "clang is required")
class HelperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.engines = [Helpers(folder.name, opt) for opt in ("-O0", "-O2")]

    def test_free_lists(self):
        for n in (2, 3, 9, 10, 11, 17, 18, 19, 1280):
            for stride in (8, 64, 512):
                for engine in self.engines:
                    data = engine.pool(0x1000, 0x2000, 0x6000, n, stride)
                    for i, (item, prev, nxt) in enumerate(
                        struct.iter_unpack("<III", data)
                    ):
                        self.assertEqual(
                            (item, prev, nxt),
                            (
                                0x6000 + i * stride,
                                0x2000 + 12 * (i - 1) if i else 0x1000,
                                0x2000 + 12 * (i + 1) if i + 1 < n else 0x100C,
                            ),
                        )

    def test_icon_lookup_and_all_slots(self):
        empty = b"\xff" * 2560
        init = b"\x5a" * 24
        for e in self.engines:
            self.assertEqual(e.icon(7, 10, 0, empty), 1)
            self.assertEqual(e.icon(7, 10, 1, empty), 2)
            self.assertEqual(e.tile(7, 10, 0, empty, init), (1, init))
            for i in range(256):
                buf = bytearray(empty)
                pos = 255 - i
                struct.pack_into("<h2xh", buf, pos * 10, 10, i)
                self.assertEqual(e.icon(7, 10, 0, bytes(buf)), 0)
                for wide in (0, 1):
                    w = 32 << wide
                    expect = struct.pack(
                        "<9H6B",
                        0,
                        w,
                        i % 16 * 48,
                        w,
                        48,
                        10 + 4 * wide,
                        6784 + i // 16 * 192,
                        6720 + i // 4,
                        i % 4 * 2,
                        0,
                        2,
                        20,
                        7,
                        10,
                        0x5A,
                    )
                    self.assertEqual(e.tile(7, 10, wide, bytes(buf), init), (0, expect))

    def test_feedback_and_files(self):
        for e in self.engines:
            self.assertEqual(
                e.hit([3, 4, 120, 15, 16, 255]),
                struct.pack(
                    "<4B10h", 255, 120, 255, 120, -1, 15, 16, 3, 4, 1, 15, 16, 3, 4
                ),
            )
            for flag in (-1, 0, 1):
                for name in (b"twp.bin", b"siRb.bin", b"x" * 250):
                    self.assertEqual(e.path(name, flag), b"host:" + name)

    def test_portrait_overlapping_reads(self):
        for e in self.engines:
            for n in range(1, 13):
                ids = struct.pack(f"<{n}i", -1, *range(1, n))
                rc, r = e.begin(ids, bytes(4 * n))
                self.assertEqual((rc, r[:10]), (1, (0, n - 1, n, 1, 0, 0, 0, 0, 0, n)))
                self.assertEqual(e.advance(1, 0, 16)[1][:7], r[:7])
                for i in range(n):
                    rc, r = e.advance(0, 0 if not i else 2, 0x1234 + i)
                    self.assertEqual(
                        (rc, r[0], r[1], r[2], r[11:]),
                        (1, 1, max(n - i - 2, 0), n - i, (1, 0x1234 + i, i)),
                    )
                    if i + 1 < n:
                        self.assertEqual(r[7:10], (i + 1, 0, n - i - 1))
                    self.assertEqual(e.advance(0, 1, 0)[1][:7], r[:7])
                    self.assertEqual(e.advance(1, 2, 0)[1][:7], r[:7])
                rc, r = e.advance(0, 2, 0)
                self.assertEqual((rc, r[1:4], r[10]), (0, (0, 0, 0), 0))
                self.assertEqual(e.advance(0, 2, 0)[0], -1)

    def test_reject_bad_inputs(self):
        e = self.engines[0]
        for f, args in [
            (e.begin, (b"", b"")),
            (e.pool, (1, 2, 3, 1281, 1)),
            (e.path, (b"0" * 251, 0)),
            (e.tile, (0, 0, 0, bytes(2560), b"")),
            (e.icon, (7, 1, 0, b"bad")),
            (e.hit, ([1],)),
        ]:
            with self.assertRaises(ValueError):
                f(*args)


if __name__ == "__main__":
    unittest.main()
