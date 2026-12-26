"""Write into the SP battle backgrounds (TBG) which layers go on past their
top or bottom edge in 16:9, and with how many of their lines.

A turned 16:9 view can reach past the backdrop. tbg.cap_layers
says which layer ends it on each side; the band is how many covered lines
(under a quarter clear) follow from that edge inward. Both go into the last
four bytes of the layer's 36-byte header, top then bottom, 16 bits each. They
are 0 on the disc and no code reads them, so 4:3 is what it was and no size
changes. emit_mesh_wide repeats the band there, in mirror image.

Background 80 also gets its sky (add_background_sky.py).

usage: bake_wide_backgrounds.py OUT [SLOT ...]
       (writes decoded members OUT/TBGnnn.bin; game data, keep in work/)
"""

import struct
import sys
from pathlib import Path

from add_background_sky import SKY, SLOT, add_sky
from script_assets import ARCHIVES, Archive
from tbg import EMPTY, Background

START = 48 + 16  # of the map block: count, then a header per layer


def bake(data, slot, bg=None):
    """New bytes of a decoded member, of the same size. bg: its Background."""
    if slot in EMPTY:
        return data
    bg, out = bg or Background(slot, data), bytearray(data)
    for m in bg.layers:
        at = START + m.table - 4
        if out[at : at + 4] != bytes(4):
            raise ValueError(f"background {slot}: the spare bytes are in use")
        struct.pack_into("<2H", out, at, *(bg.band.get((id(m), top), 0) for top in (1, 0)))
    return bytes(out)


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    tbg = Archive("TBG")
    for slot in map(int, sys.argv[2:]) if sys.argv[2:] else range(ARCHIVES["TBG"]):
        data = tbg.read(slot)
        if slot == SLOT:
            data = add_sky(data, SKY.read_bytes())
        (out / f"TBG{slot:03d}.bin").write_bytes(bake(data, slot))


if __name__ == "__main__":
    main()
