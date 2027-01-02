"""Does a shaking camera make parts of the ground or the sky slide in 16:9?

emit_mesh_wide draws the lines next to a backdrop's edge higher, by as much as
the picture looks past it. When the camera shakes, that amount changes with
every clock, and those lines slide against the layers that end elsewhere
(TBG "air 3", under the rocket punch of Coronca Plus). So it is kept through a
shake (hold in emit_mesh_wide.c); what is measured here is what is left. check_wide_ground.py has
level cameras; here they are the weapons' own.

What moves the edge is the camera alone, so no battle has to be played: every
clock of every camera in TWP and the TRI stages (TRICMN 2 to 4), for both
sides, gives how far the picture looks past each edge that the disc's
backgrounds have. Of the pairs of clocks of a shake (it goes back within
BACK clocks; a cut is none) the one that changes it most, within each of SIZES, is drawn for
each background, before and after, on the map: there nothing may move. Told is the share of the
4:3 picture above the text box that differs by more than TOLD of 255 where both
clocks show the map and the disc has a picture at both. Shakes at which 4:3
too looks past the edge, and shows black there, are looked at apart ("disc"):
they are in the list, but only the others, new with 16:9, make the check fail.

    SRWZ_DISC=DISC [SRWZ_EDITION=original] check_wide_shake.py [--workers 2]
        [--raw] [--only SLOT...] [--csv FILE] [--pictures DIR]
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import ctypes as ct
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

import render_wide_caps as draw
from check_wide_picture import Checker
from script_assets import ARCHIVES, Archive, EDITION
from tbg import EMPTY, SEEN, Background
from test_mesh_wide import HALF169, Mesh, Sprite
from wide_player import TRIPLE, media, tops

BACK = 4  # clocks
WIDTH = 160  # map units to either side of the middle that are drawn
STILL = 1.5  # map units between two clocks: a camera at rest
SIZES = (4, 12), (12, 999)  # map units that an edge's reach changes by: a tremble, a blow; what is kept goes back by less
TOLD, SHARE = 24, 0.01
PARTS = 8


def edges(slot, data=None):
    """{(top, row): lines} of the edges that go on past themselves, as the disc has them."""
    bg = Background(slot, data or Archive("TBG").read(slot))
    out = {}
    for m in bg.layers:
        for top, lines in zip((1, 0), struct.unpack_from("<2H", bg.block, m.table - 4)):
            if lines:
                out[top, m.y if top else m.y + m.ny * m.h] = lines
    return out


def reach(views, row, top):
    """How far each clock's 16:9 picture looks past a row of the map, above the text box."""
    first, last = views[:, :2, 1], views[:, 2:, 1]
    low = first + (last - first) * (112 + SEEN) / 224
    both = np.concatenate([first, low], 1)
    return np.maximum(0, 1 + (row - both.min(1) if top else both.max(1) - row))


def narrow(views):
    """The corners of 4:3 within those of 16:9."""
    left, right = views[:, 0::2], views[:, 1::2]
    middle, half = (left + right) / 2, (right - left) / 2 * (160 / HALF169)
    return np.stack([middle - half, middle + half], 2).reshape(-1, 4, 2)


def shakes(far, disc, cuts=None, moves=None):
    """((size, by the disc), change, clock) of the largest step to the next clock within each of SIZES that is
    taken back soon. disc: how far 4:3 looks past the edge at each clock. cuts: the clocks that begin a new
    view. moves: how far each step takes the camera; while it is at rest, a step need not be taken back to show."""
    step = np.diff(far)
    if cuts is not None:
        step[np.asarray(cuts[1:], bool)] = 0
    back = np.zeros(len(step))
    for k in range(1, BACK + 1):
        later = np.zeros(len(step))
        later[:-k or None] = np.clip(-np.sign(step[:-k]) * step[k:], 0, None) if len(step) > k else 0
        back = np.maximum(back, later)
    size = np.minimum(np.abs(step), 2 * back)
    if moves is not None:
        size = np.where(moves < STILL, np.abs(step), size)
    black = np.maximum(disc[:-1], disc[1:]) > 1
    for n, (low, high) in enumerate(SIZES):
        for past in (False, True):
            some = np.where((size >= low) & (np.abs(step) < high) & (black == past), size, 0)
            yield (n, past), float(some.max()), int(some.argmax())


def past(seen, row, top):
    """reach, of what hold leaves."""
    return np.maximum(0, 1 + (row - seen[:, 0] if top else seen[:, 1] - row))


def cameras(part, parts, rows, hold=True):
    """{(edge, size): (change, where, face, two cameras, two views)} of a share of the files."""
    best = {}
    with TemporaryDirectory() as tmp, TemporaryDirectory() as other:
        player, mesh = Checker(tmp), Mesh(other)
        c = player.sc.c
        player.start("TWP")
        for n in range(part, ARCHIVES["TWP"], parts):
            data, blocks = media("TWP", n)
            if not data:
                continue
            lib = player.library(data, blocks)
            keys = list(tops(lib, player.place))
            if n == part:
                keys += [(TRIPLE + s, i) for s in range(3) for i in range(16)]
            for key in keys:
                seq = lib.seq(*key[:2])
                if seq is None or seq["length"] < 2:
                    continue
                length = seq["length"]
                for face in (1.0, -1.0):  # as scene_pose measures them
                    buf = (ct.c_float * (8 * length))()
                    c.view_seq(seq["handle"], length, ct.c_float(face), ct.c_float(HALF169), buf)
                    views = np.array(buf, "f4").reshape(length, 4, 2)
                    inner = narrow(views)
                    if all(np.ptp(reach(views, row, top)) < SIZES[0][0] for top, row in rows):
                        continue
                    shot = [Sprite() for _ in range(length)]
                    for k, cam in enumerate(shot):
                        c.seq_camera(seq["handle"], k, ct.byref(cam))
                    seen = np.array(mesh.hold(shot, face), float)
                    moves = np.abs(np.diff(views, axis=0)).max((1, 2))
                    for top, row in rows:
                        for size, change, t in shakes(past(seen, row, top) if hold else reach(views, row, top), reach(inner, row, top), seen[:, 2], moves):
                            if change <= best.get(((top, row), size), (0,))[0]:
                                continue
                            two = [(bytes(shot[k]), *(map(int, seen[k][:2]) if hold else (0, 0))) for k in (t, t + 1)]
                            name = f"TWP {n}" if key[0] < TRIPLE else f"TRICMN {key[0] - TRIPLE + 2}"
                            best[(top, row), size] = change, f"{name} {key[0]}.{key[1]} clock {t}", face, two, views[t:t + 2].reshape(2, 8).tolist()
    return best


def canvases(lib, bg, pair, half, origin, size):
    """That piece of the map as each of the two clocks draws it."""
    x0, y0 = origin
    x1, y1 = x0 + size[1] / draw.SCALE, y0 + size[0] / draw.SCALE
    _, _, face, cams, _ = pair
    for raw, *kept in cams:
        lib.mesh_kept(any(kept), *kept)
        canvas = np.zeros((*size, 4), np.float32)
        for m in bg.layers:
            rects = [q for q in draw.tiles(lib, bg, m, Sprite.from_buffer_copy(raw), face, half)
                     if q[0] < x1 and q[2] > x0 and q[1] < y1 and q[3] > y0]
            draw.paint(canvas, bg, m, rects, origin, half > 0)
        yield canvas
    lib.mesh_kept(0, 0, 0)


def slides(slot, pairs, pictures=None, data=None, bands=None):
    """[(edge, by the disc, change, where, share)] of one background. bands: as check_wide_ground.moved."""
    data = data or Archive("TBG").read(slot)
    bg = Background(slot, data)
    got = bands if bands is not None else {
        (i, top): struct.unpack_from("<2H", bg.block, m.table - 4)[not top] for i, m in enumerate(bg.layers) for top in (1, 0)}
    bg.band = {(id(bg.layers[i]), top): lines for (i, top), lines in got.items() if lines}
    out = []
    with TemporaryDirectory() as tmp:
        lib = Mesh(tmp).lib
        for edge in sorted({(top, bg.layers[i].y if top else bg.layers[i].y + bg.layers[i].ny * bg.layers[i].h)
                            for (i, top), lines in got.items() if lines}):
            for n in [(k, past) for past in (False, True) for k in range(len(SIZES))]:
                pair = pairs.get((edge, n))
                if pair is None:
                    continue
                views = np.array(pair[4]).reshape(2, 4, 2)
                lo, hi = np.floor(views.min((0, 1))).astype(int) - 2, np.ceil(views.max((0, 1))).astype(int) + 2
                full = hi[0] - lo[0]
                v = views[0]
                whole = abs(np.linalg.det([(v[1] - v[0]) * 320 / (2 * HALF169), (v[2] - v[0]) * (112 + SEEN) / 224]))
                middle = (lo[0] + hi[0]) // 2  # only lines past the innermost band go higher, and the rows are alike along the map
                lo[0], hi[0] = max(lo[0], middle - WIDTH), min(hi[0], middle + WIDTH)
                lines = max(v for (i, top), v in got.items() if v and top == edge[0])
                lo[1], hi[1] = (lo[1], min(hi[1], edge[1] + lines)) if edge[0] else (max(lo[1], edge[1] - lines), hi[1])
                if hi[1] <= lo[1]:
                    continue
                size = tuple(((hi - lo) * draw.SCALE)[::-1])
                a, b = canvases(lib, bg, pair, HALF169, lo, size)
                at = np.moveaxis(np.indices(size)[::-1], 0, 2) / draw.SCALE + lo
                seen = np.ones(size, bool)
                for v in views:  # within 4:3 and above the text box
                    across, down = (v[1] - v[0]) / (2 * HALF169), (v[2] - v[0]) / 224
                    x, y = np.moveaxis((at - v[0]) @ np.linalg.inv(np.array([across, down])), 2, 0)
                    seen &= (np.abs(x - HALF169) < 160) & (y > 0) & (y < 112 + SEEN)
                differ = seen & (np.abs(a - b)[..., :3].max(2) > TOLD)
                part = full / (hi[0] - lo[0]) / draw.SCALE ** 2 / whole  # of the 4:3 picture, for each dot of the strip
                if differ.sum() * part > SHARE:
                    c, d = canvases(lib, bg, pair, 0.0, lo, size)
                    seen &= (c[..., :3].max(2) > 0) & (d[..., :3].max(2) > 0)
                    differ &= seen & (np.abs(c - d)[..., :3].max(2) <= TOLD)
                share = float(differ.sum() * part)
                out.append((edge, n[1], pair[0], pair[1], share))
                if pictures and share > SHARE:
                    mark = a[..., :3].copy()
                    mark[differ] = 255, 0, 0
                    Image.fromarray(np.concatenate([a[..., :3], b[..., :3], mark], 1).clip(0, 255).astype("u1")).save(
                        pictures / f"{EDITION}-TBG{slot}-{'top' if edge[0] else 'bottom'}{edge[1]}-{pair[1].replace(' ', '_')}.png")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--workers", type=int, choices=range(1, 9), default=2)
    p.add_argument("--only", type=int, nargs="+")
    p.add_argument("--raw", action="store_true", help="as if nothing were kept through a shake (to v0.5.4's RC31)")
    p.add_argument("--csv", type=Path)
    p.add_argument("--pictures", type=Path)
    args = p.parse_args()
    if args.pictures:
        args.pictures.mkdir(parents=True, exist_ok=True)
    slots = sorted(set(args.only or range(ARCHIVES["TBG"])) - EMPTY)
    table, pairs, bad, black = [], {}, 0, 0
    with ProcessPoolExecutor(args.workers) as pool:
        rows = sorted({e for got in pool.map(edges, slots, chunksize=8) for e in got})
        for best in pool.map(cameras, range(PARTS), [PARTS] * PARTS, [rows] * PARTS, [not args.raw] * PARTS):
            for edge, pair in best.items():
                pairs[edge] = max(pairs.get(edge, (0,)), pair, key=lambda q: q[0])
        for slot, got in zip(slots, pool.map(slides, slots, [pairs] * len(slots), [args.pictures] * len(slots))):
            told = set()
            for (top, row), past, change, where, share in got:
                table.append((slot, "top" if top else "bottom", row, "disc" if past else "new", f"{change:.1f}", where, f"{share:.4f}"))
                if share > SHARE:
                    told.add(past)
                    print(EDITION, "TBG", slot, *table[-1][1:], flush=True)
            bad += False in told
            black += True in told and False not in told
    if args.csv:
        with args.csv.open("w") as f:
            csv.writer(f, lineterminator="\n").writerows([("slot", "edge", "row", "kind", "change", "camera", "share"), *table])
    print(EDITION, len(slots), "backgrounds,", len(pairs), "shakes of", len(rows), "edges,", bad, "slide within 4:3,", black, "more where 4:3 shows black")
    raise SystemExit(int(bool(bad)))


if __name__ == "__main__":
    main()
