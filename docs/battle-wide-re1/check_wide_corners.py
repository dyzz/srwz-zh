"""Survey cut-in silhouettes that end exactly at a texture boundary.

    SRWZ_DISC=disc.iso python check_wide_corners.py --csv edges.csv [--only 35 37] [--joins]

A cropped sleeve can leave an empty corner *between* two strips of ink or
stop at an opaque edge. Project the source texels and test for a visible
jump into the background, including beneath the message window. Remove
one layer and render again. An edge hidden by a neighbour, or continued
by a matching extension, should not count. An intentional straight edge
can still pass this test. Review the sequence before acting on a hit.
--joins also looks at the edges of the wide-only pieces and at narrow
bands of shading. A flat extension can cover a gradient underneath.
"""
import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

import numpy as np

from check_wide_extensions import Extensions
from script_assets import ARCHIVES, Archive, DISC, require
from wide_player import Sequence, instances, shot, tops
from wide_textures import Textures
from wide_tracks import EXPLICIT, FLIP, HIDDEN, SOLID

FIELDS = ("member camera clock bank sequence at track u v width height kind "
          "side length contrast x y").split()


class Cell(NamedTuple):
    x: int
    y: int
    w: int
    h: int
    kind: int
    sheet: int
    palette: int
    flip_x: bool
    flip_y: bool


def source(s, minimum=24):
    flags = int(s["b"])
    w, h = int(s["u"]), int(s["v"])
    # shot_corners already applied WIDE_SHOWS. A hidden wide replacement
    # can carry the *whole* cel with one corner still cut.
    if flags & (EXPLICIT | SOLID) or min(w, h) < minimum or max(w, h) > 512:
        return
    m = int(s["m"][3])
    return Cell(int(s["du"]) & 511, int(s["dv"]) & 511, w, h, 4 if m & 3 else 5,
                m >> 2 & 15, int(s["m"][2]), bool(flags & FLIP[0]), bool(flags & FLIP[1]))


def ink(tex, cell):
    if cell.kind not in tex.packs or cell.sheet >= len(tex.packs[cell.kind][1]):
        return
    colours = tex.colours(cell.kind, cell.palette)
    if not colours:
        return

    def sample(i, j):
        x = cell.x + (cell.w - 1 - i if cell.flip_x else i)
        y = cell.y + (cell.h - 1 - j if cell.flip_y else j)
        return colours[tex.index(cell.kind, cell.sheet, x, y)]

    return sample


def tips(sample, w, h):
    """Transparent corner with two open ends that would meet outside it."""
    for corner in range(4):
        def has(i, j):
            return sample(w - 1 - i if corner & 1 else i, h - 1 - j if corner & 2 else j)[3] >= 64

        if has(0, 0) or has(3, 3):
            continue
        dx = next((t for t in range(min(64, w // 2)) if has(t, 0)), 0)
        if dx < 7:
            continue
        dy = next((t for t in range(min(64, h // 2)) if has(0, t)), 0)
        if dy >= 7 and has(round(.8 * dx), round(.8 * dy)):
            yield corner, dx, dy


def opaque(sample, w, h, side):
    """Flat paint crossing the last texel, without a drawn outline there."""
    def line(t, depth):
        edge = (h if side >= 2 else w) - 1 - depth if side & 1 else depth
        return sample(t, edge) if side >= 2 else sample(edge, t)

    out = []
    for pos in range(w if side >= 2 else h):
        a = line(pos, 0)
        if a[3] < 64:
            out.append(False)
        else:
            b = line(pos, 3)
            out.append(b[3] >= 64 and max(abs(int(a[i]) - int(b[i])) for i in range(3)) <= 28)
    return np.array(out, bool)


def diagonal(q, cell, tip):
    """Five parallel rays inwards from a transparent corner."""
    corner, dx, dy = tip
    start = q[corner]
    along = (q[corner ^ 1] - start) * dx / cell.w
    down = (q[corner ^ 2] - start) * dy / cell.h
    if np.linalg.norm(along - down) < 14:
        return
    return (start + np.arange(-.18, .98, .045)[None, :, None] * (along + down)
            + np.linspace(-.2, .2, 5)[:, None, None] * (along - down))


def edge_rays(q, side):
    """Inside and outside samples along one projected texture edge."""
    first = (0, 1, 0, 2)[side]
    along = q[first ^ (2 if side < 2 else 1)] - q[first]
    normal = np.array([-along[1], along[0]])
    length = np.linalg.norm(normal)
    if length < 5 or length > 4096:
        return
    toward = q[first ^ (1 if side < 2 else 2)] - q[first]
    cross = normal.dot(toward)
    if abs(cross) < 5 * length:
        return
    normal *= np.sign(cross) / length
    t = np.arange(.5, length, 1.) / length
    points = q[first] + t[:, None] * along
    rays = points[:, None, :] + np.array([-2., -.8, 1., 2.5, 4.])[None, :, None] * normal
    return rays, t


def read_points(points):
    x, y = np.floor(points).astype("i4").transpose(2, 0, 1)
    valid = (x >= 0) & (x < 640) & (y >= 0) & (y < 224)
    return x.clip(0, 639), y.clip(0, 223), valid


def tip_jump(pixels, difference, valid):
    gaps = []
    changed = (difference >= 12) & valid
    for line, hits, ok in zip(pixels, changed, valid):
        if hits.sum() < 4 or not ok[5] or hits[5]:
            continue
        pos = hits.argmax()
        if pos < 8 or pos > 20:
            continue
        inside = line[pos + 1:pos + 5][ok[pos + 1:pos + 5]]
        outside = line[pos - 5:pos - 2][ok[pos - 5:pos - 2]]
        if len(inside) < 2 or len(outside) < 2:
            continue
        step = int(np.abs(inside[:, None] - outside).max(2).min())
        if step > 18:
            gaps.append(step)
    if len(gaps) >= 2:
        return len(gaps), max(gaps)


def flat_jump(pixels, difference, valid, *, shade=False):
    """Return the longest coherent run. A single hot texel is not a cut."""
    jump = np.abs(pixels[:, 3] - pixels[:, 0]).max(1)
    depth = np.abs(pixels[:, 4] - pixels[:, 2]).max(1)
    exposed = valid & (jump >= (14 if shade else 24)) & (depth <= 28)
    exposed &= (difference[:, 3] >= (11 if shade else 18)) & (difference[:, 0] < 10)
    runs = np.flatnonzero(np.diff(np.pad(exposed, 1).astype(int))).reshape(-1, 2)
    if not len(runs):
        return
    a, b = max(runs, key=lambda p: p[1] - p[0])
    if b - a >= 5:
        return int(b - a), int(np.median(jump[a:b])), int((a + b) // 2)


def ramp_jump(pixels, difference, valid):
    """A seam that starts flush, then opens as two shades diverge.

    A step test alone misses a shallow ramp near the bottom of the frame.
    Removing the strip must restore continuity with the adjacent surface.
    Require a progressive change, so a crossing outline or a constant
    contrast boundary cannot act as a failed fade.
    """
    span = 7
    if len(pixels) < span:
        return
    step = np.abs(pixels[:, 3] - pixels[:, 0]).max(1)
    if step[valid].max(initial=0) < 14:
        return
    same = valid & (difference[:, 0] <= 5) & (np.abs(difference[:, 3] - step) <= 7)
    same &= np.abs(pixels[:, 4] - pixels[:, 2]).max(1) <= 7
    for direction in (1, -1):
        values = step[::direction]
        starts = (values[:1 - span] <= 7) & (values[span - 1:] >= 14)
        for i in np.flatnonzero(starts):
            if not same[::direction][i:i + span].all():
                continue
            jumps = np.diff(values[i:i + span])
            if jumps.min() < -1 or jumps.max() > 9 or (jumps >= 2).sum() < 4 or jumps.sum() < 12:
                continue
            last = i + span - 1
            return span, int(values[last]), int(last if direction == 1 else len(step) - 1 - last)


def scan(player, data, blocks, *, edges=True, joins=False, count=None, observed=None):
    tex = Textures(data)
    lib = player.library(data, blocks)
    c = player.sc.c
    cache, seen = {}, {}
    buf = np.empty((4096, 11), "<f4")
    for key in tops(lib, True):
        for time, frame in player.timeline(lib).play(lib.seq(*key)):
            if count is not None:
                count[0] += 1
            if observed is not None:
                observed.add((key, time))
            at = instances(frame)
            size = c.shot_corners(*at, 1., buf.ctypes.data, len(buf))
            require(0 <= size < len(buf), "too many projected cut-in tracks")
            shapes = buf[:size, :8].reshape(-1, 4, 2)
            possible = (np.abs(shapes[:, :, 0]) > 300) & (np.abs(shapes[:, :, 0]) < 540)
            possible &= np.abs(shapes[:, :, 1]) <= 168
            rgb = None
            for ix in np.flatnonzero(possible.any(1)):
                j, k = map(int, buf[ix, 8:10])
                seq, ts = frame[j][5], int(frame[j][1])
                if seq["data"] is not data:
                    continue
                handle = seq["handle"]
                if handle not in seen:
                    seen[handle] = Sequence(c, seq)
                sprite = seen[handle].sample(k)[ts]
                cell = source(sprite, 8 if joins else 24)
                if not cell:
                    continue
                if cell not in cache:
                    s = ink(tex, cell)
                    cache[cell] = (s, list(tips(s, cell.w, cell.h)) if s and min(cell.w, cell.h) >= 24 else [], {})
                sample, corners, strips = cache[cell]
                if not sample:
                    continue
                q = shapes[ix] * [.75, 1.] + [320, 112]
                tests = []
                for tip in corners:
                    points = diagonal(q, cell, tip)
                    if points is None:
                        continue
                    x, y, ok = read_points(points)
                    if (ok & ((x < 80) | (x >= 560))).any():
                        tests.append(("corner", tip[0], x, y, ok))
                added = bool(int(sprite["b"]) & HIDDEN)
                kind = "join" if added else "band" if min(cell.w, cell.h) < 24 else "edge"
                for side in range(4) if edges and (joins or not added) else ():
                    rays = edge_rays(q, side)
                    if rays is None:
                        continue
                    points, t = rays
                    x, y, ok = read_points(points)
                    # A join can sit a few pixels inside 4:3 while its
                    # extension covers the entire remaining margin.
                    pad = 8 if kind == "join" else 0
                    take = ok.all(1) & ((x[:, 2] < 80 + pad) | (x[:, 2] >= 560 - pad))
                    if take.sum() < 5:
                        continue
                    if side not in strips:
                        strips[side] = opaque(sample, cell.w, cell.h, side)
                    line = strips[side]
                    take &= line[(t * len(line)).astype(int)]
                    if take.sum() >= 5:
                        tests.append((kind, side, x, y, take))
                if not tests:
                    continue
                if rgb is None:
                    rgb = shot(player.sc, frame, 1).clip(0, 255).astype("i2")
                require(c.edge_without(*at, j, k, player.bg, player.blank.ctypes.data) >= 0,
                        "cannot draw without the source sprite")
                for kind, side, x, y, ok in tests:
                    line = rgb[y, x]
                    difference = np.abs(player.blank[y, x].clip(0, 255) - line).max(2)
                    if kind == "join":
                        fade = ramp_jump(line, difference, ok)
                        if fade:
                            length, step, mid = fade
                            yield (key, time, seq["bank"], seq["index"], ts, k, *cell[:4],
                                   "fade", side, length, step, x[mid, 2], y[mid, 2]), frame
                    if kind == "corner":
                        result = tip_jump(line, difference, ok)
                        if not result:
                            continue
                        length, step = result
                        bx, by = np.rint(q[side]).astype(int)
                    else:
                        result = flat_jump(line, difference, ok, shade=kind in ("join", "band"))
                        if not result:
                            continue
                        length, step, mid = result
                        bx, by = x[mid, 2], y[mid, 2]
                    yield (key, time, seq["bank"], seq["index"], ts, k, *cell[:4],
                           kind, side, length, step, bx, by), frame


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", type=int, nargs="+", metavar="N")
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--images", type=Path)
    parser.add_argument("--tips-only", action="store_true")
    parser.add_argument("--joins", action="store_true", help="include wide-only seams and narrow bands")
    args = parser.parse_args()
    files = list(range(ARCHIVES["TCI"])) if args.only is None else sorted(set(args.only))
    if any(n < 0 or n >= ARCHIVES["TCI"] for n in files):
        parser.error("unknown TCI member")
    if args.images:
        from PIL import Image
        args.images.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp, args.csv.open("w") as f:
        player = Extensions(tmp, DISC)
        player.start("TCI")
        archive = Archive("TCI", DISC)
        out = csv.writer(f, lineterminator="\n")
        out.writerow(FIELDS)
        total, hits = [0], 0
        last_image = None
        for i, n in enumerate(files, 1):
            visits = {}
            for record, frame in scan(player, *archive.file(n, True), edges=not args.tips_only,
                                      joins=args.joins, count=total):
                key, clock, *rest = record
                camera = "/".join(map(str, key))
                out.writerow([n, camera, clock, *rest])
                hits += 1
                if args.images and last_image != total[0]:
                    # Several edges of a single pose may trigger. A repeated
                    # clock in the same camera can be a different pose.
                    last_image = total[0]
                    pos = key, clock
                    visits[pos] = visits.get(pos, 0) + 1
                    suffix = "" if visits[pos] == 1 else f"-visit{visits[pos]}"
                    name = f"TCI{n}-{camera.replace('/', '-')}-{clock}{suffix}.png"
                    image = shot(player.sc, frame, 1).clip(0, 255).astype("u1")
                    Image.fromarray(image).save(args.images / name, compress_level=1)
            if i % 10 == 0 or i == len(files):
                print(i, "of", len(files), "files,", total[0], "poses,", hits, "candidates", flush=True)
                f.flush()


if __name__ == "__main__":
    main()
