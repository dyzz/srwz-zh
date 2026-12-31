"""Write into the SP battle backgrounds (TBG) which layers go on past their
top or bottom edge in 16:9, and with how many of their lines.

A turned 16:9 view can reach past the backdrop. tbg.cap_layers
says which layer ends it on each side; the band is how many covered lines
(under a quarter clear) follow from that edge inward, MOST at most. Both go into the last
four bytes of the layer's 36-byte header, top then bottom, 16 bits each.
The wall in 131 also covers a lower layer despite four clear lines at the
top. Its band includes those lines (see tbg.Background). The spare bytes
are 0 on the disc and no code reads them, so 4:3 is what it was and no size
changes. emit_mesh_wide draws the band higher there.

Background 80 also gets its sky (add_background_sky.py).

usage: bake_wide_backgrounds.py OUT [SLOT ...] [--workers 8] [--but CSV]
       (writes decoded members OUT/TBGnnn.bin and lists them in OUT.csv, as
       bake_wide_library.py does; game data, keep in work/)
--but: leaves out those that CSV has, baked from the same bytes.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from hashlib import sha256
import multiprocessing
import struct
from pathlib import Path

from add_background_sky import SKY, SLOT, add_sky
from bake_wide_library import row, write_table
from script_assets import ARCHIVES, Archive, read_table
from tbg import EMPTY, Background

MOST = {1: 176, 0: 112}  # twice what emit_mesh_wide fills with them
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
        struct.pack_into("<2H", out, at, *(min(bg.band.get((id(m), top), 0), MOST[top]) for top in (1, 0)))
    return bytes(out)


def work(out, known, slot):
    old = Archive("TBG").read(slot)
    if known.get(("TBG", slot), {}).get("old_sha256") == sha256(old).hexdigest():
        return None
    new = bake(add_sky(old, SKY.read_bytes()) if slot == SLOT else old, slot)
    (out / f"TBG{slot:03d}.bin").write_bytes(new)
    return row("TBG", slot, old, new)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("out", type=Path)
    p.add_argument("slots", type=int, nargs="*")
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--but", type=Path, metavar="CSV")
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    known = read_table(args.but) if args.but else {}
    with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn")) as pool:
        rows = list(pool.map(partial(work, args.out, known), args.slots or range(ARCHIVES["TBG"])))
    rows = [r for r in rows if r]
    write_table(f"{args.out}.csv", rows)
    print(len(rows), "backgrounds,", sum(r[4] for r in rows), "changed")


if __name__ == "__main__":
    main()
