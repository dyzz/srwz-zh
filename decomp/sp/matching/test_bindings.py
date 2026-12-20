"""Native tests for scene command 24 and animation child binding. No game required."""

import ctypes as ct
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from test_turns import HERE

PART_FIXED = 516
KEY_BYTES = 76
NODE_BYTES = 160
CUE_BYTES = 3348
CUE_OUT = 276


def native_adapter(folder, opt, name):
    output = Path(folder).resolve() / (name + opt + ".so")
    subprocess.run(
        [
            "clang",
            "-std=c11",
            "-I.",
            "-Ibattle",
            opt,
            "-fPIC",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-shared",
            "-Wno-sign-compare",
            "-Wno-unused-parameter",
            "-Wno-int-to-pointer-cast",
            "-fno-strict-aliasing",
            "-ffp-contract=off",
            "tests/" + name + ".c",
            "-o",
            str(output),
        ],
        cwd=HERE,
        check=True,
    )
    return ct.CDLL(str(output))


class BindingReplay:
    def __init__(self, folder, opt):
        self.lib = native_adapter(folder, opt, "binding_replay")
        for fn in (self.lib.replay_part, self.lib.replay_cues):
            fn.argtypes = [ct.c_char_p, ct.c_int, ct.c_void_p, ct.c_int]
            fn.restype = ct.c_int

    def part(self, packet):
        if len(packet) < PART_FIXED or len(packet) != PART_FIXED + KEY_BYTES * (
            packet[0] + 1
        ):
            raise ValueError("part input length")
        n = packet[0]
        out = ct.create_string_buffer(NODE_BYTES * (n + 1))
        if self.lib.replay_part(bytes(packet), len(packet), out, len(out)) != n:
            raise ValueError("part input")
        return out.raw

    def cues(self, packet):
        if len(packet) != CUE_BYTES:
            raise ValueError("cue input length")
        out = ct.create_string_buffer(CUE_OUT)
        count = self.lib.replay_cues(bytes(packet), len(packet), out, len(out))
        if count <= 0 or count >= 16 or count != out.raw[49]:
            raise ValueError("cue input")
        return out.raw


def key_stream(parent=0, kind=0, args=b"", time=0, commands=0, mask=0, values=b""):
    b = struct.pack("<BBH", parent, kind, 1) + args
    b += struct.pack("<HBBI", time, commands, 0, mask) + values
    if len(b) > KEY_BYTES:
        raise ValueError("key stream")
    return b.ljust(KEY_BYTES, b"\0")


def part_input(side, child):
    b = bytearray(PART_FIXED)
    b[:5] = bytes([2, 1, 0, 9, side])
    b[8:16] = bytes([2, 5, 0, 0, 1, 6, 7, 8])
    # The first shot refers to source slot 1 and opposing slot 3.
    struct.pack_into("<i", b, 32, 1)
    struct.pack_into("<I", b, 32 + 116, 1)
    struct.pack_into("<i", b, 32 + 120, 3)
    struct.pack_into("<I", b, 32 + 220, 1)
    for i in range(8):
        struct.pack_into("<HH", b, 484 + 4 * i, 101 + i, 30 + i)
    return (
        b
        + key_stream()
        + key_stream(255)
        + key_stream(
            0, child[0], child[1], 17, 4, 9, struct.pack("<4h", 40, -30, -17, 33)
        )
    )


def cue_input(lock=0, mode=0, triple=0):
    b = bytearray(CUE_BYTES)
    b[:4] = bytes([255, lock, 0, 1])
    struct.pack_into("<II", b, 28 + 264, 3 if triple else 1, 1)
    struct.pack_into("<I", b, 28 + 280, mode)
    b[28 + 285] = triple
    s = 332 + 468 + 16
    struct.pack_into("<I", b, s + 116, 3 if triple else 1)
    struct.pack_into("<I", b, s + 220, 1)
    b[3220 + 12] = 3
    b[3236 + 4 : 3236 + 10] = bytes([1, 2, 3, 4, 5, 6])
    return b


def requests(out):
    return [tuple(out[i : i + 14]) for i in range(52, 52 + 14 * out[49], 14)]


@unittest.skipUnless(shutil.which("clang"), "Clang required for host replay")
class BindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = tempfile.TemporaryDirectory()
        cls.addClassCleanup(d.cleanup)
        cls.engines = [BindingReplay(d.name, level) for level in ("-O0", "-O2")]

    def part(self, b):
        a, c = [p.part(b) for p in self.engines]
        self.assertEqual(a, c)
        return a

    def cues(self, b):
        a, c = [p.cues(b) for p in self.engines]
        self.assertEqual(a, c)
        self.assertEqual(a[48], 0)
        return requests(a)

    def test_camera_override_and_signed_coordinates(self):
        for side in (0, 1):
            for other in (0, 1):
                b = part_input(
                    side, (129, struct.pack("<BBhhh", other, 0, -19, -230, 37))
                )
                out = self.part(b)
                self.assertEqual(out[:8], b[8:16])
                self.assertEqual(out[160:168], b[8:14] + bytes([9, 8]))
                child = out[320:]
                facing = side ^ other
                self.assertEqual(
                    child[:8], bytes([3 if other else 1, 0, 0, facing, other, 6, 9, 8])
                )
                self.assertEqual(child[8:15], bytes([0, 12, 16, 0, 17, 0, 4]))
                self.assertEqual(
                    struct.unpack_from("<3f", child, 68),
                    (230 if facing else -230, 37, -19),
                )
                self.assertEqual(struct.unpack_from("<2h", child, 16), (-17, 33))
                self.assertEqual(struct.unpack_from("<2f", child, 24), (40, -30))

    def test_shadows_and_unsupported_index(self):
        for side in (0, 1):
            b = part_input(side, (130, bytes([1, 0, 0, 0])))
            child = self.part(b)[320:]
            self.assertEqual(child[80], 10)
            self.assertEqual(child[88:96], child[:8])
            self.assertEqual(
                struct.unpack_from("<HHh", child, 82),
                (104 + 4 * (side ^ 1), 33 + 4 * (side ^ 1), 0),
            )
            b = part_input(side, (131, struct.pack("<HH", 340, 45)))
            child = self.part(b)[320:]
            self.assertEqual(child[9], 8)
            self.assertEqual(struct.unpack_from("<HHh", child, 82), (340, 45, 0))
            self.assertEqual(struct.unpack_from("<2f", child, 104), (10880, 1440))
            for kind in (128, 129, 130):
                arg = bytes([1, 3]) + bytes(6 if kind == 129 else 2)
                child = self.part(part_input(side, (kind, arg)))[320:]
                self.assertEqual(child[:8], bytes([2, 3, 0, 0, 1, 6, 9, 8]))
                self.assertEqual(child[68:81], bytes(13))

    def test_no_camera_and_default_type(self):
        for kind in (0, 1, 2, 3, 38, 132, 133, 186, 255):
            b = part_input(0, (kind, b""))
            b[1] = b[3] = 0
            out = self.part(b)
            self.assertEqual(out[:160], bytes(160))
            self.assertEqual(out[320:328], b[8:16])
            self.assertEqual(out[329], 4)

    def test_cue_modes_and_fallback(self):
        for lock, extra in ((0, 0), (4, 24), (5, 23), (6, 22)):
            for mode in range(4):
                for kind in range(8):
                    b = cue_input(lock, mode)
                    b[3317] = kind
                    b[3316] = b[3318] = 1
                    rows = self.cues(b)
                    if lock:
                        prefix = [extra, 21]
                    elif mode in (2, 3):
                        prefix = [41, mode]
                    elif kind > 3:
                        prefix = [41, mode, 0]
                    else:
                        prefix = [41] + ([kind + 6] if kind else [])
                    self.assertEqual([r[1] for r in rows], prefix + [25, 10])
                    self.assertEqual(rows[-1][7:13], (1, 2, 3, 4, 6, 5))

    def test_triple_and_hit_variants(self):
        for flag in (0, 1, 2):
            for attr in range(4):
                b = cue_input(triple=1)
                b[3316::2] = bytes([1] * 16)
                b[3236 + 17] = flag
                b[3236 + 25] = b[3236 + 12] = b[3236 + 11] = 1
                b[332 + 468 + 16 + 148] = attr
                rows = self.cues(b)
                self.assertEqual(
                    [r[1] for r in rows[:8]], [27, 26, 29, 28, 29, 28, 41, 25]
                )
                self.assertEqual([r[4] for r in rows[:7]], [0, 0, 1, 1, 2, 2, 3])
                end = [[10], [11], [14, 12], [14, 13]][attr]
                self.assertEqual(
                    [r[1] for r in rows[8:]], [end, [20, 15], [16, 15]][flag]
                )

    def test_bad_inputs_are_rejected_before_indexing(self):
        part = part_input(1, (129, bytes(8)))
        for index in (
            2,
            4,
            10,
            PART_FIXED + 2 * KEY_BYTES,
            PART_FIXED + 2 * KEY_BYTES + 4,
        ):
            b = part.copy()
            b[index] = 255
            with self.assertRaises(ValueError):
                self.part(b)
        for index in (
            3,
            28 + 264,
            332 + 468 + 16 + 112,
            332 + 468 + 16 + 216,
            3236 + 17,
        ):
            b = cue_input()
            b[index] = 255
            with self.assertRaises(ValueError):
                self.cues(b)
