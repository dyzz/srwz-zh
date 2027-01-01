"""SP battle backgrounds (TBG): their layers and tiles, their texels, and which
layer ends the backdrop at the top and at the bottom."""

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import struct

import numpy as np

from script_assets import EDITION, Archive
from srwz.tim2 import parse_tim2
from srwz.tim2_writeback import _csm1_palette_offset, unswizzle_psmt8

EMPTY = {88, 117, 139}  # the slots named here and in add_background_sky.py are the same in all editions
# The last row of tiles reads the first words of the grid as its fourth descriptor; SP mended 36.
OVERLAP = {37, 38} if EDITION == "sp" else {36, 37, 38}
HEADER = struct.Struct("<hhffffH6B4B4x")
ENTRY = struct.Struct("<HH4B")


def same(a, b, what):
    if a != b:
        raise ValueError(f"{what}: {a} != {b}")


def word(data, at):
    return struct.unpack_from("<I", data, at)[0]


@dataclass
class Layer:
    x: int
    y: int
    rate: float
    dx: float
    dy: float
    w: int
    h: int
    nx: int
    ny: int
    blend: int
    mask: int
    rgba: tuple
    grid: tuple
    tiles: dict
    table: int
    mapping: int
    count: int


@dataclass
class Maps:
    block: bytes
    headers: bytes
    layers: list
    alias: int

    @property
    def capacity(self):
        return sum((m.nx + 1) * (m.ny + 1) for m in self.layers)


def background(data, index):
    """Interpret the same two chunks that load_background passes to read_maps."""
    same(struct.unpack_from("<4I", data), (2, 32, 0, 16), "TBG directory")
    same(word(data, 24) + 32, len(data), "outer length")
    same(word(data, 20) + 48, len(data), "inner length")
    a, b, c = struct.unpack_from("<3I", data, 32)
    flags = word(data, 48)
    same((a, b), (0, 16), "map start")
    block = data[48 + b : 48 + c]
    if index in EMPTY:
        same((flags, c + 48, any(block)), (1, len(data), False), "empty background")
        # 88 has no map header at all. Do not read a count past the end.
        same(len(block), 0 if index == 88 else 16, "empty map size")
        return Maps(block, b"", [], 0)
    same(flags, 0x101, "single TIM2 bank")
    end = 48 + word(data, 44)
    mt = parse_tim2(data, offset=48 + c, limit=end)
    same((mt.end, end), (len(data), len(data)), "end of textures")
    if not 1 <= len(mt.pictures) <= 8 or not 1 <= block[1] <= 64:
        raise ValueError("texture or layer capacity")
    headers = b"".join(data[p.offset : p.offset + 32] for p in mt.pictures)
    palettes = (mt.pictures[0].clut_color_count + 255) // 256
    if not 1 <= palettes <= 8:
        raise ValueError("palette capacity")
    for p in mt.pictures:
        same((p.image_type, p.width, p.height), (5, 512, 256), "image page size")
    at = 4
    layers = []
    alias = 0
    for i in range(block[1]):
        x, y, rate, _, dx, dy, n, w, h, nx, ny, blend, mask, *color = (
            HEADER.unpack_from(block, at)
        )
        at += HEADER.size
        if min(nx, ny, w, h, n) <= 0 or max(nx * w, ny * h) > 8192:
            raise ValueError("unsafe layer size")
        if (
            min(x, y) < -4096
            or max(x + nx * w, y + ny * h) > 4096
            or mask & 15 not in (1, 2, 4, 8)
        ):
            raise ValueError("unexpected tile extent or pass")
        grid_at = at + n * ENTRY.size
        grid = struct.unpack_from(f"<{nx * ny}H", block, grid_at)
        tiles = {}
        for ident, uses in Counter(grid).items():
            if ident >= n:
                same(
                    (index in OVERLAP, i, n, ident, uses),
                    (True, 0, 3, 3, 8),
                    "descriptor overlap",
                )
                same(grid[24:], (3,) * 8, "last map row")
                same(
                    block[grid_at : grid_at + 8],
                    bytes(8),
                    "overlap with first grid cells",
                )
                alias += uses
            tile = ENTRY.unpack_from(block, at + ident * ENTRY.size)
            u, v, group, picture, palette, extra = tile
            if group or extra or picture >= len(mt.pictures) or palette >= palettes:
                raise ValueError("unknown texture reference")
            p = mt.pictures[picture]
            if u + w > p.width or v + h > p.height:
                raise ValueError("UV outside texture")
            tiles[ident] = tile
        layers.append(
            Layer(
                x,
                y,
                rate,
                dx,
                dy,
                w,
                h,
                nx,
                ny,
                blend,
                mask,
                tuple(color),
                grid,
                tiles,
                at,
                grid_at,
                n,
            )
        )
        at = grid_at + ((nx * ny + 1) // 2) * 4
    if not 0 <= len(block) - at < 16:
        raise ValueError("map padding")
    same(alias, 8 if index in OVERLAP else 0, "overlap count")
    return Maps(block, headers.ljust(256, b"\0"), layers, alias)


SEEN = 72  # the last row above the text box, as WIDE_SEEN in emit_mesh_wide.c


def cap_layers(layers, covers):
    """What bake_wide_backgrounds.py writes: the set of (layer index, top) that get a
    cap. covers(m, top): an opaque backdrop layer whose outer line is under
    a quarter clear. A cap is blocked when a layer drawn under it (the mask-7
    pass behind the mask-8 one, map order within a pass) reaches past its
    edge; the outermost unblocked covered layer of a side caps."""
    def edge(m, top):
        return m.y if top else m.y + m.h * m.ny

    def further(j, i, top):
        a, b = edge(layers[j], top), edge(layers[i], top)
        return a < b if top else a > b

    def under(j, i):
        fj, fi = layers[j].mask & 8, layers[i].mask & 8
        return j < i if fj == fi else bool(fi and not fj)

    def blocked(i, top):
        return any(j != i and further(j, i, top) and under(j, i) for j in range(len(layers)))

    caps = set()
    for top in (1, 0):
        cov = [i for i, m in enumerate(layers) if covers(m, top) and not blocked(i, top)]
        caps |= {(i, top) for i in cov
                 if not any(j != i and further(j, i, top) for j in cov)}
    return caps


def wide_only(m):
    """emit_mesh_wide draws a layer of colour alpha 0 at full alpha."""
    return m.rgba[3] == 0


class Background:
    def __init__(self, slot, data=None):
        data = data or Archive("TBG").read(slot)
        parsed = background(data, slot)
        self.layers, self.block = parsed.layers, parsed.block
        c = struct.unpack_from("<I", data, 40)[0]
        pics = parse_tim2(data, offset=48 + c, limit=len(data)).pictures
        owner = pics[0]
        clut = np.frombuffer(data[owner.offset + owner.header_size + owner.image_size
                                  : owner.offset + owner.total_size], np.uint8).reshape(-1, 4)
        order = np.array([_csm1_palette_offset(k) for k in range(256)])
        self.luts = [clut[p * 256 + order].astype(np.float32) for p in range(len(clut) // 256)]
        self.pixels = {}
        for i, p in enumerate(pics):
            raw = data[p.offset + p.header_size : p.offset + p.header_size + p.image_size]
            self.pixels[i] = np.frombuffer(bytes(unswizzle_psmt8(raw, p.width, p.height)),
                                           np.uint8).reshape(p.height, p.width)
        opaque = [m for m in self.layers if m.blend == 0x44 and (m.rgba[3] >= 128 or wide_only(m))]
        self.top = min(m.y for m in opaque)
        self.bottom = max(m.y + m.h * m.ny for m in opaque)
        # Whether a layer's outer line is under a quarter clear.
        self.covered = {(id(m), top): self.edge_clear(m, top) < 0.25
                        for m in opaque for top in (1, 0)}
        caps = cap_layers(self.layers,
                          lambda m, top: m in opaque and self.covered[id(m), top])
        # One that ends where every battle sees it has others in front of its
        # end: nothing is missing, and drawing it higher moves the part that
        # shows (147: the haze over the wall; 100 is hidden altogether).
        caps = {(i, top) for i, top in caps if top or self.layers[i].y + self.layers[i].h * self.layers[i].ny >= SEEN}
        # In city 131 an opaque wall masks the moving spectrum behind it.
        # Its transparent top four lines defeat the normal outer-line test.
        # For the 88-line extension the stretched clear rim must stay within
        # the 24 lines between the two tops: 4 * (88 + n) <= 24 * n.
        # Leave the sky's own band intact. Only the wall gets a second cap.
        wall = {}
        if slot == 131:
            m = self.layers[9]
            same((m.y, m.dy, m.h, m.ny, m.mask, self.layers[0].y),
                 (-584, 0, 128, 4, 17, -560), "city wall")
            same([self.line_clear(m, y) < 0.25 for y in range(18)],
                 [False] * 4 + [True] * 14, "city wall rim")
            wall[9, 1] = 18
            caps.update(wall)
        self.capped = {(id(self.layers[i]), t) for i, t in caps}
        ends = [[self.layers[i].y if t else self.layers[i].y + self.layers[i].h * self.layers[i].ny
                 for i, t in caps if t == top] for top in (1, 0)]
        self.cap_top, self.cap_bottom = min(ends[0], default=None), max(ends[1], default=None)
        # Covered lines from each capped edge inward. A scroll does not
        # change them: a layer that goes on and drifts up or down is covered
        # throughout (test_wide_caps).
        self.band = {}
        for i, t in caps:
            m, d = self.layers[i], 1
            depth = m.h * m.ny
            while d < depth and (wide_only(m) or self.line_clear(m, d if t else depth - 1 - d) < 0.25):
                d += 1
            self.band[id(m), t] = wall.get((i, t), d)

    def edge_clear(self, m, top):
        return self.line_clear(m, 0 if top else m.h * m.ny - 1)

    @lru_cache(None)
    def shares(self, table, w, h, nx, ny):
        """Per footprint line of a layer, the share of its texels under half
        alpha."""
        m = next(q for q in self.layers if q.table == table)
        rows = []
        for row in range(ny):
            cells = [m.tiles[g] for g in m.grid[row * nx : (row + 1) * nx]]
            rows.append(np.concatenate([
                self.luts[pal][self.pixels[pic][v : v + h, u : u + w]][..., 3]
                for u, v, _, pic, pal, _ in cells], 1) < 0x80)
        return np.concatenate(rows).mean(1)

    def line_clear(self, m, line):
        return float(self.shares(m.table, m.w, m.h, m.nx, m.ny)[line])
