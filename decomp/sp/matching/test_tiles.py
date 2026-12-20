"""Native page and background checks. No ROM is needed for the synthetic cases."""

import ctypes as ct
import random
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_turns import HERE

PAGE_SIZE = 258
PICTURES = 256
MATRIX = 192
STATE = 560


def empty_pages(base, stride):
    return b"".join(struct.pack("<H6x", base + stride * i) for i in range(32)) + b"\0\0"


def oracle(pages, key):
    """Model the 32-slot search separately, including its second cursor."""
    bank, group, picture, step = key
    if step not in (1, 2, 4, 8, 16, 32):
        raise ValueError("unsafe page span")
    rows = [list(struct.unpack_from("<H6B", pages, i * 8)) for i in range(32)]
    current, last = pages[-2:]
    if max(current, last) >= 32:
        raise ValueError("bad cursor")

    def after(at):
        width = max(step, rows[at][4])
        following = at - at % width + width
        return following if following < 32 else 0

    def hit(at):
        return rows[at][5] == 1 and bytes(rows[at][1:4]) == key[:3]

    if not hit(last):
        start = after(last)
        found = next(
            (j for d in range(0, 32, step) if hit(j := (d + start) % 32)), None
        )
        if found is None:
            current = last = after(current)
            if last + step > 32:
                raise ValueError("page allocation crosses end")
            rows[last][1:6] = [bank, group, picture, step, 0]
            for more in rows[last + 1 : last + step]:
                more[1] = bank
                more[5] = 2
        else:
            last = found
    return last, b"".join(struct.pack("<H6B", *r) for r in rows) + bytes(
        (current, last)
    )


class TileReplay:
    def __init__(self, folder, level):
        path = Path(folder) / ("tiles" + level + ".so")
        subprocess.run(
            [
                "clang",
                "-std=c11",
                level,
                "-I.",
                "-Ibattle",
                "-Icandidates",
                "-shared",
                "-fPIC",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-Wno-unused-parameter",
                "-Wno-sign-compare",
                "-Wno-int-to-pointer-cast",
                "-ffp-contract=off",
                "-fno-strict-aliasing",
                "tests/tile_replay.c",
                "-o",
                str(path),
            ],
            cwd=HERE,
            check=True,
        )
        self.lib = ct.CDLL(str(path))
        self.lib.one_page.argtypes = [ct.c_void_p, ct.c_char_p]
        self.lib.play_tiles.argtypes = [ct.c_char_p, ct.c_int, ct.c_void_p, ct.c_int]

    def page(self, pages, key):
        # Check prerequisites before handing the fixed-size buffer to C.
        if len(pages) != PAGE_SIZE or len(key) != 4:
            raise ValueError("bad page input")
        oracle(pages, key)
        data = ct.create_string_buffer(bytes(pages), PAGE_SIZE)
        index = self.lib.one_page(data, key)
        return index, data.raw

    def play(self, state, sprite, matrix, pages, pictures, block, capacity):
        if (len(state), len(sprite), len(matrix), len(pages), len(pictures)) != (
            STATE,
            40,
            MATRIX,
            PAGE_SIZE * 2,
            PICTURES,
        ) or not 1 <= capacity <= 16384:
            raise ValueError("bad tile inputs")
        data = state + sprite + matrix + pages + pictures + block
        out = ct.create_string_buffer(520 + 320 * capacity)
        size = self.lib.play_tiles(data, len(data), out, capacity)
        n = struct.unpack_from("<I", out, 516)[0]
        if not (0 <= size <= 304 * capacity and n <= 2 * capacity and n % 2 == 0):
            raise ValueError("bad tile output")
        pos = 520 + n * 8
        return out[:516], out[520:pos], out[pos : pos + size]


def fixture(bounds, *, rotated=False, shift=(0, 0), mask=15, depth=-500):
    """Construct a controlled view. An exact quarter turn avoids trig rounding."""
    state = bytearray(STATE)
    for i in range(64):
        struct.pack_into("<ff", state, i * 8, *shift)
    struct.pack_into(
        "<IIffIII4hiff", state, 512, 0, 1, 1.0, 1.0, 0, 17, 1, *bounds, 0, 0.5, 0.5
    )
    sprite = bytearray(40)
    struct.pack_into("<h", sprite, 4, depth)
    struct.pack_into("<4BIII", sprite, 20, 128, 128, 128, 128, 1, 0, 0)
    struct.pack_into("<I", sprite, 36, mask)
    pose = bytearray(MATRIX)
    axes = (0, 1, -1, 0) if rotated else (1, 0, 0, 1)
    for offset in (0, 96):
        struct.pack_into("<ff8xff", pose, offset, *axes)
        struct.pack_into("<f", pose, offset + 40, 1)
        struct.pack_into("<4f", pose, offset + 48, 8192, 8192, 0, 1)
    return (
        bytes(state),
        bytes(sprite),
        bytes(pose),
        empty_pages(0x2000, 64) + empty_pages(0x3000, 4),
    )


@unittest.skipUnless(shutil.which("clang"), "Clang required for tile replay")
class TileTests(unittest.TestCase):
    def test_page_cursors(self):
        with tempfile.TemporaryDirectory() as tmp:
            for level in ("-O0", "-O2"):
                engine = TileReplay(tmp, level)
                rng = random.Random(0x2FE1A0)
                pages = empty_pages(0x3000, 4)
                last = None
                for i in range(4096):
                    key = bytes(
                        (
                            rng.randrange(3),
                            rng.randrange(2),
                            rng.randrange(8),
                            1 << rng.randrange(6),
                        )
                    )
                    if not i % 5 and last is not None:
                        key = last
                    slot, expected = oracle(pages, key)
                    self.assertEqual(engine.page(pages, key), (slot, expected))
                    pages = bytearray(expected)
                    pages[slot * 8 + 6] = 1
                    last = key

    def test_tile_split(self):
        block = struct.pack(
            "<4BhhffffH6B4B4xHH4BHH",
            0,
            1,
            0,
            0,
            -64,
            -32,
            0,
            0,
            1,
            -1,
            1,
            64,
            64,
            2,
            1,
            68,
            17,
            128,
            128,
            128,
            128,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
        )
        tex = bytearray(PICTURES)
        struct.pack_into("<BHH", tex, 19, 5, 512, 256)
        with tempfile.TemporaryDirectory() as tmp:
            for level in ("-O0", "-O2"):
                engine = TileReplay(tmp, level)
                for rotated in (False, True):
                    for shift in (-129, -64, -1, 0, 1, 64, 129):
                        cfg = fixture(
                            (-200, 200, -120, 120), rotated=rotated, shift=(shift, 0)
                        )
                        state, keys, data = engine.play(*cfg, bytes(tex), block, 6)
                        self.assertEqual(
                            struct.unpack_from("<ff", state), (shift + 1, -1)
                        )
                        self.assertEqual(struct.unpack_from("<I", state, 512)[0], 1)
                        count = 2 + int(shift % 64 != 0)
                        size = 288 if rotated else 224
                        self.assertEqual(len(data), count * size)
                        self.assertEqual(len(keys), count * 16)
                        self.assertEqual(
                            [keys[j] for j in range(5, len(keys), 8)],
                            [0, 0] + [1, 1] * (count - 1),
                        )
                        self.assertEqual(
                            struct.unpack_from("<Q", data, 160)[0], (shift % 64) << 4
                        )
                for left, count in ((-64, 2), (0, 2), (1, 1), (64, 1), (65, 0)):
                    cfg = fixture((left, 200, -120, 120))
                    _, _, data = engine.play(*cfg, bytes(tex), block, 6)
                    self.assertEqual(len(data), count * 224)
