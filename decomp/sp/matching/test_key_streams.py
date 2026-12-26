"""Verify command strides and the key decoder's retained state on the host."""

import ctypes as ct
import shutil
import struct
import tempfile
import unittest

from test_bindings import native_adapter


class KeyReplay:
    def __init__(self, folder, opt):
        self.lib = native_adapter(folder, opt, "key_replay")
        self.lib.replay_items.argtypes = [
            ct.c_char_p,
            ct.c_uint,
            ct.c_void_p,
            ct.c_uint,
        ]
        self.lib.replay_tracks.argtypes = [
            ct.c_char_p,
            ct.c_uint,
            ct.c_char_p,
            ct.c_uint,
            ct.c_void_p,
            ct.c_uint,
        ]

    def items(self, data, count):
        if count < 0 or count > 255:
            raise ValueError("item count")
        out = ct.create_string_buffer(count * 8)
        n = self.lib.replay_items(data, len(data), out, len(out))
        if n != len(out):
            raise ValueError("item replay")
        return out.raw

    def keys(self, data, table, count):
        if (
            len(table) % 12
            or not 0 <= count <= len(data) // 8
            or len(data) > 16 * 1024 * 1024
        ):
            raise ValueError("key replay length")
        out = ct.create_string_buffer(count * 60)
        n = self.lib.replay_tracks(
            data, len(data), bytes(table), len(table) // 12, out, len(out)
        )
        if n != len(out):
            raise ValueError(f"key replay {n}")
        return out.raw


def stream(data, start, end, out, commands):
    """Independent little-endian model of one track. Each field consumes one word."""
    sprite = bytearray(52)
    struct.pack_into("<ff", sprite, 8, 4096, 4096)
    sprite[20:24] = b"\x80" * 4
    sprite[32] = sprite[34] = 8
    sprite[44] = 68
    pos = start
    while pos < end:
        time, n, reserved, mask = struct.unpack_from("<HBBI", data, pos)
        if mask & ~0xFDF or reserved or n > 127:
            raise ValueError("unexpected key fields")
        pos += 8
        if mask & 1:
            struct.pack_into("<ff", sprite, 8, *struct.unpack_from("<hh", data, pos))
            pos += 4
        if mask & 2:
            struct.pack_into("<f", sprite, 16, struct.unpack_from("<i", data, pos)[0])
            pos += 4
        for bit, offset in (
            (4, 20),
            (8, 0),
            (16, 4),
            (64, 40),
            (128, 32),
            (256, 36),
            (512, 44),
            (1024, 48),
            (2048, 28),
        ):
            if mask & bit:
                sprite[offset : offset + 4] = data[pos : pos + 4]
                pos += 4
        for _ in range(n):
            if pos + 4 > end:
                raise ValueError("command header")
            commands[data[pos]] += 1
            pos += 4 + data[pos + 1] * 4
        if pos > end:
            raise ValueError("command or key crosses track end")
        out.extend(struct.pack("<HBBI", time, n, 0, pos))
        out.extend(sprite)
    if pos != end:
        raise ValueError("key end")


@unittest.skipUnless(shutil.which("clang"), "Clang required for native replay")
class KeyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = tempfile.TemporaryDirectory()
        cls.addClassCleanup(d.cleanup)
        cls.engines = [KeyReplay(d.name, opt) for opt in ("-O0", "-O2")]

    def test_every_supported_field_combination(self):
        body = bytearray()
        for w in range(2048):
            mask = (w & 31) | ((w & ~31) << 1)
            body.extend(struct.pack("<HBBI", w, 1, 0, mask))
            body.extend(bytes([w & 255, w >> 4, 244, 255]) * bin(w).count("1"))
            body.extend(bytes([5, 2, 0, 0, 4, 255, 2, 3, 0, 0, 0, 0]))
        data = struct.pack("<BBH", 255, 0, 2048) + body
        expected = bytearray()
        counts = [0] * 256
        stream(data, 4, len(data), expected, counts)
        self.assertEqual(sum(counts), 2048)
        rows = struct.pack("<III", 0, 4, len(data))
        for engine in self.engines:
            self.assertEqual(engine.keys(data, rows, 2048), expected)
            for broken in (
                data[:-4],
                data[:2] + b"\xff\xff" + data[4:],
                data[:8] + b"\x20" + data[9:],
            ):
                with self.assertRaises(ValueError):
                    engine.keys(broken, rows, 2048)

    def test_nonempty_group_references(self):
        data = bytes(
            [0, 3, 1, 2, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 2, 0, 0, 0, 0, 0, 0, 3]
        )
        data += struct.pack("<III", 0, 1, 0)
        expected = struct.pack("<4BI4BI", 0, 0, 0, 1, 32, 2, 0, 0, 3, 32)
        for engine in self.engines:
            self.assertEqual(engine.items(data, 2), expected)
            for invalid in (data[:32], data[:20] + b"\x01" + data[21:]):
                with self.assertRaises(ValueError):
                    engine.items(invalid, 2)

    def test_long_command_list_uses_only_the_reader(self):
        # The reader can walk a signed count of ten. This deliberately
        # does not call the separate fixed-size child dispatch routine.
        data = struct.pack("<BBHHBBI", 0, 1, 1, 65, 10, 0, 0)
        data += b"".join(bytes([12, 0, i, 0]) for i in range(10))
        table = struct.pack("<III", 0, 4, len(data))
        expected, counts = bytearray(), [0] * 256
        stream(data, 4, len(data), expected, counts)
        self.assertEqual(counts[12], 10)
        for engine in self.engines:
            self.assertEqual(engine.keys(data, table, 1), expected)
            with self.assertRaises(ValueError):
                engine.keys(data[:-3] + bytes([1, 0, 0]), table, 1)
