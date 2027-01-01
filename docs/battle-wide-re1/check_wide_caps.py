"""Find uncapped backdrop faces with a narrow transparent rim on a baked disc.

The usual check for black beyond the mesh misses this: a moving layer
remains visible there. A fixed opaque face drawn over it in the same pass
should keep covering it when both edges are extended. Look for a 1..8
line rim followed by at least 16 covered lines. The lower layer must
already overlap the face before extension. Staggered strips of a floor
are not covering each other at the outer edge (e.g. 49, 68, 71).
Inspect the encoded bands independently of the baker's cap selection.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import struct

from script_assets import Archive, ARCHIVES, EDITION
from tbg import background, Background, EMPTY

# The most that any view looks past an edge, above the text box
# (emit_mesh_wide draws the band higher by what is missing).
PAST = (True, 88), (False, 163)


def candidates(maps):
    def band(m, top):
        return struct.unpack_from("<HH", maps.block, m.table - 4)[not top]

    def edge(m, top):
        return m.y if top else -(m.y + m.ny * m.h)

    for i, face in enumerate(maps.layers):
        if face.dy or face.blend != 0x44 or face.rgba[3] < 128 or face.ny * face.h < 24:
            continue
        for top, past in PAST:
            # Another underlying plane already extends beyond this face.
            # Its exposed rim is an internal transition in the original.
            if any(m.mask == face.mask and edge(m, top) < edge(face, top)
                   for m in maps.layers[:i]):
                continue
            for j, back in enumerate(maps.layers[:i]):
                if back.mask != face.mask or not band(back, top):
                    continue
                gap = edge(back, top) - edge(face, top)
                if 0 < gap < min(past, face.ny * face.h):
                    yield i, j, top, gap, past, band(face, top)


def exposed(slot, data):
    """Read the header bands, not the recomputed cap plan."""
    pairs = list(candidates(background(data, slot)))
    if not pairs:
        return
    bg = Background(slot, data)
    try:
        for i, j, top, gap, past, band in pairs:
            m = bg.layers[i]
            share = bg.shares(m.table, m.w, m.h, m.nx, m.ny)
            inward = share[:24] if top else share[:-25:-1]
            rim = next((k for k, v in enumerate(inward[:9]) if v < 0.25), None)
            if not rim or any(v >= 0.25 for v in inward[rim:rim + 16]):
                continue
            # First opaque line sits rim * (past + band) / band inward
            # from the extended edge. Compare against the other layer's
            # outer limit without rounding source texels to the screen.
            if rim * (past + band) > gap * band:
                yield i, j, "top" if top else "bottom", rim, gap, band
    finally:
        bg.shares.cache_clear()


def one(slot):
    return list(exposed(slot, Archive("TBG").read(slot)))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workers", type=int, choices=range(1, 9), default=1)
    p.add_argument("--only", type=int, nargs="+")
    args = p.parse_args()
    slots = sorted(set(args.only or range(ARCHIVES["TBG"])) - EMPTY)
    hits = 0
    with ProcessPoolExecutor(args.workers) as pool:
        for slot, rows in zip(slots, pool.map(one, slots)):
            for row in rows:
                print(EDITION, "TBG", slot, *row, flush=True)
                hits += 1
    print(EDITION, len(slots), "backgrounds,", hits, "exposed layers")
    raise SystemExit(int(bool(hits)))


if __name__ == "__main__":
    main()
