"""Put Codex's sky behind background 80, whose own pictures end at y = -78.

Takes the decoded TBG member and returns it with one more layer, drawn before
the others: 3 tiles of 128 x 128 from (-576, -184), repeated sideways like
every layer. Its texels go into an unused corner of picture 0, so no picture
is added. Its colour alpha is 0, which draws nothing in 4:3; emit_mesh_wide
draws such a layer at full alpha (WIDE_ONLY in emit_mesh.c).

usage: add_background_sky.py OUT.bin     (decoded member; game data, keep in work/)
"""
import struct
import sys
from pathlib import Path

import numpy as np

from script_assets import ROOT, Archive
from tbg import ENTRY, HEADER, background
from srwz.tim2 import parse_tim2
from srwz.tim2_writeback import swizzle_psmt8, unswizzle_psmt8

SLOT, SKY = 80, ROOT / "work/codex-handoff/final/background-0080.idx"
PICTURE, PALETTE, U, V = 0, 2, 128, 0  # where the texels go
SIDE, TILES = 128, 3
X, Y = -576, -184
RATE = -0.125  # scrolls with the farthest clouds (layer 2)


def add_sky(data, sky):
    old = background(data, SLOT)
    start, c, end = 48, *struct.unpack_from("<2I", data, 40)
    if end + start != len(data) or old.layers[2].rate != RATE:
        raise ValueError("not the original background 80")
    for m in old.layers:
        for u, v, _, picture, *_ in m.tiles.values():
            if picture == PICTURE and u + m.w > U and v < V + SIDE:
                raise ValueError("the corner is in use")
    layer = HEADER.pack(X, Y, RATE, 0, 0, 0, TILES, SIDE, SIDE, TILES, 1,
                        0x44, old.layers[0].mask, 128, 128, 128, 0)
    layer += b"".join(ENTRY.pack(U + SIDE * k, V, 0, PICTURE, PALETTE, 0) for k in range(TILES))
    layer += struct.pack("<4H", *range(TILES), 0)
    used = old.layers[-1]
    used = used.mapping + (used.nx * used.ny + 1) // 2 * 4
    block = bytearray(old.block[:4] + layer + old.block[4:used])
    block[1] += 1
    block += bytes(-len(block) % 16)
    tail = bytearray(data[start + c:])
    p = parse_tim2(bytes(tail), offset=0, limit=len(tail)).pictures[PICTURE]
    at = p.offset + p.header_size
    texels = np.frombuffer(unswizzle_psmt8(bytes(tail[at:at + p.image_size]), p.width, p.height),
                           np.uint8).reshape(p.height, p.width).copy()
    texels[V:V + SIDE, U:U + SIDE * TILES] = np.frombuffer(sky, np.uint8).reshape(SIDE, -1)
    tail[at:at + p.image_size] = swizzle_psmt8(texels.tobytes(), p.width, p.height)
    grown = 16 + len(block) - c
    out = bytearray(data[:start + 16] + block + tail)
    for where in (20, 24, 40, 44):  # inner and outer length, end of maps, end of textures
        struct.pack_into("<I", out, where, struct.unpack_from("<I", out, where)[0] + grown)
    out = bytes(out)
    new = background(out, SLOT)
    if [m.grid for m in new.layers[1:]] != [m.grid for m in old.layers]:
        raise ValueError("the other layers changed")
    return out


def main():
    data = Archive("TBG").read(SLOT)
    out = add_sky(data, SKY.read_bytes())
    Path(sys.argv[1]).write_bytes(out)
    print(f"{len(data):,} -> {len(out):,} bytes")


if __name__ == "__main__":
    main()
