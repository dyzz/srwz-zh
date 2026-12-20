"""Rebuild type-0 sprite packets independently from the packed GS fields."""

import ctypes as ct
import functools
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_tiles import empty_pages, oracle
from test_turns import HERE


class SpriteReplay:
    """Run only the recovered source, with fixed-size, pointer-free inputs."""

    def __init__(self, folder, level):
        path = Path(folder) / ("sprites" + level + ".so")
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
                "-frounding-math",
                "tests/sprite_replay.c",
                "-o",
                str(path),
            ],
            cwd=HERE,
            check=True,
        )
        self.lib = ct.CDLL(str(path))
        self.lib.play_sprite.argtypes = [
            ct.c_char_p,
            ct.c_int,
            ct.c_void_p,
            ct.c_int,
            ct.c_int,
        ]

    def play(self, icon, pose, pages, picture, *, chop=True):
        if tuple(map(len, (icon, pose, pages, picture))) != (64, 192, 516, 32):
            raise ValueError("incomplete draw")
        if not icon[29] & 64:
            page_result(icon, pages, picture)
        data = icon + pose + pages + picture
        result = ct.create_string_buffer(1108)
        n = self.lib.play_sprite(data, len(data), result, len(result), chop)
        if not 0 < n <= 512 or n % 16:
            raise ValueError("invalid sprite size")
        b = result.raw
        return b[:64], b[64:580], b[580:596], b[596 : 596 + n]


@functools.lru_cache(maxsize=1024)
def lookup(pages, key):
    slot, table = oracle(pages, key)
    base = slot * 8
    path = key + bytes((slot, table[base + 6])) + table[base : base + 2]
    # Upload takes place after a miss, before the actual draw.
    return table[: base + 6] + b"\x01" + table[base + 7 :], path


def page_result(icon, pages, picture):
    if icon[29] & 64:
        return pages, bytes(16)
    bank = int.from_bytes(icon[60:64], "little")
    group, image = icon[47] & 3, (icon[47] >> 2) & 15
    if bank >= 19 or group >= 2 or image >= 8:
        raise ValueError("texture outside the bank")
    fmt, w, h = struct.unpack_from("<BHH", picture, 19)
    size = (w // 256) * (h // 256) * (2 if fmt == 5 else 1)
    a, ka = lookup(pages[:258], bytes((bank, group, image, size)))
    b, kb = lookup(pages[258:], bytes((bank, group, icon[46] & 7, 2)))
    return a + b, ka + kb


# The first instruction at each packet writer, in the order half 1, half 2,
# full strip and (where available) rectangle. Keys are textured, gradient axis.
WRITERS = {
    (False, "x"): (0x2F6628, 0x2F6940, 0x2F6C58),
    (False, "y"): (0x2F6D40, 0x2F7058, 0x2F7370),
    (False, "-"): (0x2F7BD8, 0x2F7EB0, 0x2F8188),
    (True, "x"): (0x2F93D8, 0x2F9788, 0x2F9B38),
    (True, "y"): (0x2FA020, 0x2FA3D0, 0x2FA780),
    (True, "-"): (0x2FB0E0, 0x2FB450, 0x2FB868, 0x2FB7C0),
}
VU = (0x2F6C58, 0x2FB868, 0x2FB7C0)


def path(icon, vertices):
    surface, shape = icon[29:31]
    textured = not surface & 64
    axis = ("x" if surface & 4 else "y") if surface & 3 == 2 else "-"
    half = (shape >> 2) & 3
    rectangle = (
        textured
        and axis == "-"
        and (half == 3 or (not half and vertices[0] == vertices[8]))
    )
    which = 3 if rectangle else {1: 0, 2: 1}.get(half, 2)
    return WRITERS[textured, axis][which]


def gs_packet(icon, pose, vertices, picture, keys):
    """GIFtag, A+D, vertex registers and per-draw state. No EE code as input."""
    tfx, surface, shape, flags = icon[28:32]
    writer = path(icon, vertices)
    solid = bool(surface & 64)
    gradient = surface & 3 == 2
    along_x = gradient and surface & 4
    mode = (shape >> 2) & 3
    rectangle = writer == 0x2FB7C0
    vu = writer in VU
    # AD pairs in the first GIF packet.
    state = [(0, 63)]
    if not solid:
        width, height, x, y = struct.unpack_from("<4h", icon, 32)
        x, y = x & 511, y & 511
        if flags & 16:
            right, bottom = struct.unpack_from("<HH", icon, 52)
            us, vs = (x, right), (y, bottom)
        else:
            right, bottom = (x + width) & 65535, (y + height) & 65535
            us = (right, x) if shape & 32 else (x, right)
            vs = (bottom, y) if shape & 16 else (y, bottom)
        uv = [(u << 4) + (v << 36) for v in vs for u in us]
        img, pal = struct.unpack_from("<H6xH", keys, 6)
        tex = int.from_bytes(picture[24:], "little")
        word = (
            img
            | (tex & 0x00F80003FC0FC000)
            | (0x13 << 20)
            | (1 << 34)
            | ((tfx & 3) << 35)
            | (pal << 37)
            | (1 << 61)
        )
        state.append((word, 6))
        if not surface & 16:
            state.append(
                ((tex & 0x00F8001FFFFFFFFF) | (pal << 37) | ((icon[46] >> 3) << 56), 22)
            )
        state.append((96 if surface & 32 else 0, 20))
        wrap = 10
        if surface & 3 == 1:
            a, b, c, d = icon[48:52]
            if surface & 4:
                wrap |= 1
                x, right = (a - 1) & 255, b
            else:
                x, right = (x + a) & 65535, (right - b) & 65535
            if surface & 8:
                wrap |= 4
                y, bottom = (c - 1) & 255, d
            else:
                y, bottom = (y + c) & 65535, (bottom - d) & 65535
        else:
            right -= 1
            bottom -= 1
        state.append(
            (
                (wrap | x << 4 | right << 14 | y << 24 | bottom << 34)
                & ((1 << 64) - 1),
                8,
            )
        )
    state.extend(
        [
            (surface >> 7, 73),
            (icon[44] | (icon[45] << 32), 66),
            (14 | (1 - (shape & 1)) | (1 << 16) | ((1 if shape & 2 else 2) << 17), 71),
        ]
    )
    packet = bytearray(struct.pack("<QQ", (1 << 60) | len(state), 14))
    for value, reg in state:
        packet.extend(struct.pack("<QQ", value, reg))

    # Packed RGBAQ, optional UV and XYZ2 registers for each corner.
    z, dz = struct.unpack_from("<hh", icon, 4)
    depth = 32768 + struct.unpack_from("<f", pose, 152)[0] + dz
    if flags & 32:
        depth += z
    rgba = struct.unpack_from("<4f", pose, 160)
    primary = icon[20:24] if flags & 64 and (solid or not gradient) else [128] * 4
    colors = [primary, icon[48:52]]
    if gradient and not surface & 8:
        colors.reverse()
    order = [0, 2, 1, 3] if along_x else [0, 1, 2, 3]
    if rectangle:
        order = [0, 3]
    elif mode == 1:
        order = order[:3]
    elif mode == 2:
        order = order[1:]
    regs = []
    previous = -1
    for vertex in order:
        group = (vertex % 2 if along_x else vertex // 2) if gradient else 0
        if group != previous:
            regs.append(
                (
                    1,
                    struct.pack(
                        "<4I", *(int(x * y) for x, y in zip(rgba, colors[group]))
                    ),
                )
            )
            previous = group
        if not solid:
            regs.append((3, struct.pack("<QQ", uv[vertex], 0)))
        x, y, _, w = vertices[4 * vertex : 4 * vertex + 4]
        regs.append(
            (
                4,
                struct.pack(
                    "<4I",
                    int(x * 16) & 0xFFFFFFFF,
                    int(y * 16) & 0xFFFFFFFF,
                    int(depth * 16) if vu else int(depth) * 16,
                    int(w * 16) if vu else 0,
                ),
            )
        )
    prim = (
        (6 if rectangle else 4)
        | (gradient << 3)
        | ((not solid) << 4)
        | (1 << 6)
        | (1 << 8)
    )
    tag = (len(regs) << 60) | (prim << 47) | (1 << 46) | (1 << 15) | 1
    mask = sum(reg << (i * 4) for i, (reg, _) in enumerate(regs))
    packet.extend(struct.pack("<QQ", tag, mask))
    for _, packed in regs:
        packet.extend(packed)
    return bytes(packet)


def fixture(surface, shape, flags, turned=False):
    """Dyadic transforms keep the oracle independent of host rounding."""
    icon = bytearray(64)
    struct.pack_into("<hh", icon, 4, 17, -7)
    icon[20:24] = bytes((80, 120, 136, 100))
    icon[28:32] = bytes(((surface ^ shape) & 3, surface, shape, flags))
    struct.pack_into("<6h", icon, 32, 96, 40, 546, 529, -48, -20)
    icon[44:52] = bytes((68, 96, 0x35, 13, 4, 9, 7, 12))
    struct.pack_into("<HH", icon, 52, 189, 92)
    icon[60] = 8
    pose = bytearray(192)
    ax, ay, bx, by = (0, 1, -2, 0) if turned else (2, 0, 0, 1)
    struct.pack_into(
        "<16f",
        pose,
        96,
        ax,
        ay,
        0,
        0,
        bx,
        by,
        0,
        0,
        0,
        0,
        1,
        0,
        2048.5,
        2048.25,
        4.375,
        1,
    )
    struct.pack_into("<4f", pose, 160, 1, 0.5, 0.25, 0.75)
    corners = [
        (2048.5 + ax * x + bx * y, 2048.25 + ay * x + by * y, 4.375, 1)
        for y in (-20, 20)
        for x in (-48, 48)
    ]
    vertices = struct.pack("<16f", *(v for corner in corners for v in corner))
    pages = empty_pages(256, 32) + empty_pages(4352, 2)
    pic = bytes(19) + struct.pack(
        "<BHHQ", 4 if flags & 64 else 5, 512, 256, 0x35678A3713573987
    )
    return (bytes(icon), bytes(pose), pages, pic), vertices


def compare_draw(engines, args, corners):
    icon, pose, pages, pic = args
    tables, keys = page_result(icon, pages, pic)
    vs = struct.unpack("<16f", corners)
    packet = gs_packet(icon, pose, vs, pic, keys)
    for engine in engines:
        actual = engine.play(*args)
        if actual != (corners, tables, keys, packet):
            for name, a, b in zip(
                ("corner", "page", "key", "packet"),
                actual,
                (corners, tables, keys, packet),
            ):
                if a != b:
                    i = next(
                        (i for i, (x, y) in enumerate(zip(a, b)) if x != y),
                        min(len(a), len(b)),
                    )
                    raise ValueError(
                        (
                            icon[28:32].hex(),
                            name,
                            i,
                            a[i : i + 12].hex(),
                            b[i : i + 12].hex(),
                        )
                    )
    return path(icon, vs), packet


@unittest.skipUnless(shutil.which("clang"), "Clang required for native draws")
class SpriteTests(unittest.TestCase):
    def test_nearly_vertical_edge(self):
        # Reuse only the position and axis coefficients of ST19 at 4766.
        # The synthetic inputs deliberately place the two X values on a
        # binary32 rounding boundary. No captured vertex is fed to the model.
        (icon, pose, pages, pic), _ = fixture(32, 33, 0)
        m = bytearray(pose)
        struct.pack_into(
            "<4f", m, 96, -1.5834016799926758, -1.5273690223693848e-06, 0, 0
        )
        struct.pack_into(
            "<4f", m, 112, 1.0207295417785645e-06, -0.2637714445590973, 0, 0
        )
        struct.pack_into("<2f", m, 144, 2960.76953125, 1833.3270263671875)
        with tempfile.TemporaryDirectory() as out:
            for lvl in ("-O0", "-O2"):
                engine = SpriteReplay(out, lvl)
                for chop, expected in ((False, 304), (True, 240), (False, 304)):
                    v, _, _, packet = engine.play(icon, bytes(m), pages, pic, chop=chop)
                    xs = struct.unpack("<16f", v)[::4]
                    self.assertEqual(xs[0], 3036.772705078125)
                    self.assertEqual(xs[2] - xs[0], 0 if chop else 2**-12)
                    self.assertEqual(len(packet), expected)

    def test_writers_and_rounding(self):
        with tempfile.TemporaryDirectory() as out:
            engines = [SpriteReplay(out, lvl) for lvl in ("-O0", "-O2")]
            writers = set()
            for surface in (
                0,
                1,
                2,
                5,
                6,
                9,
                10,
                13,
                14,
                0x40,
                0x42,
                0x46,
                0x4A,
                0x4E,
                0xBF,
                0xFF,
            ):
                for half in range(4):
                    for rotated in (False, True):
                        args, corners = fixture(
                            surface, half << 2 | (0x31 if rotated else 2), 0x60, rotated
                        )
                        writers.add(compare_draw(engines, args, corners)[0])
            self.assertEqual(writers, {p for group in WRITERS.values() for p in group})
            for engine in engines:
                icon, pose, pages, pic = args
                with self.assertRaises(ValueError):
                    engine.play(icon[:-1], pose, pages, pic)
                with self.assertRaises(ValueError):
                    engine.play(
                        icon[:29] + bytes(1) + icon[30:60] + bytes([19, 0, 0, 0]),
                        pose,
                        pages,
                        pic,
                    )
