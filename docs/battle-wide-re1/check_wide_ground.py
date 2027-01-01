"""Does the ground or the sky that 4:3 shows stay where the disc has it in 16:9?

Where the picture looks past the last line of a backdrop, its lines next to
that edge are drawn higher (emit_mesh_wide). When nothing is missing there,
that only moves what shows, and it moves with every shake of the camera: the
ground of 35, which ends behind the text box (to v0.5.3), and the sky of 147,
which ends behind a wall. Every background, from the bands that the finished
disc has, drawn by emit_mesh and by emit_mesh_wide for a level camera at
HEIGHTS, the last as far as a hit shakes it: within 4:3 and above the text
box not SHARE of a picture may differ where the disc draws something.
The bands are the disc's, the program is this tree's: v0.5.3 needs its own
emit_mesh_wide.c beside it, and then 108 of 152 are told.

    SRWZ_DISC=DISC [SRWZ_EDITION=original] check_wide_ground.py [--workers 8]
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import struct
from tempfile import TemporaryDirectory

import numpy as np

import render_wide_caps as draw
from add_background_sky import SLOT
from script_assets import ARCHIVES, Archive, EDITION
from tbg import EMPTY, SEEN, Background
from test_mesh_wide import HALF169, Mesh, camera

HEIGHTS = 0, 20
SHARE = 0.002
TOLD = 10  # of a colour's 255
DRAWN = {SLOT: 0.05}  # its sky is drawn in (add_background_sky.py), behind clouds that end half clear


def moved(slot, data=None, bands=None):
    """{height: share of the picture within 4:3 that differs}. bands: {(layer, top): lines}, else those of its bytes."""
    data = data or Archive("TBG").read(slot)
    bg = Background(slot, data)
    got = bands if bands is not None else {
        (i, top): struct.unpack_from("<2H", bg.block, m.table - 4)[not top] for i, m in enumerate(bg.layers) for top in (1, 0)}
    bg.band = {(id(bg.layers[i]), top): lines for (i, top), lines in got.items() if lines}  # 0: no lines
    out = {}
    with TemporaryDirectory() as tmp:
        lib = Mesh(tmp).lib
        for y in HEIGHTS:
            view = [a for v in (-112 + y, 112 + y) for a in (-HALF169, v, HALF169, v)]
            disc, wide = (draw.render(lib, bg, camera(0, 0, y), 0.0, view, half)[0] for half in (0.0, HALF169))
            left, low = (disc.shape[1] - 320 * draw.SCALE) // 2, (112 + SEEN) * draw.SCALE
            a, b = (p[:low, left:left + 320 * draw.SCALE].astype(int) for p in (disc, wide))
            out[y] = float(((np.abs(a - b).max(2) > TOLD) & (a.max(2) > 0)).mean())
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--workers", type=int, choices=range(1, 9), default=8)
    p.add_argument("--only", type=int, nargs="+")
    args = p.parse_args()
    slots = sorted(set(args.only or range(ARCHIVES["TBG"])) - EMPTY)
    bad = 0
    with ProcessPoolExecutor(args.workers) as pool:
        for slot, rows in zip(slots, pool.map(moved, slots)):
            if max(rows.values()) > DRAWN.get(slot, SHARE):
                bad += 1
                print(EDITION, "TBG", slot, *(f"{y}:{share:.1%}" for y, share in rows.items()), flush=True)
    print(EDITION, len(slots), "backgrounds,", bad, "move within 4:3")
    raise SystemExit(int(bool(bad)))


if __name__ == "__main__":
    main()
