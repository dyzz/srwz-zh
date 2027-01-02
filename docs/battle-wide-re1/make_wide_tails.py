"""How a chain, a whip or a feeler goes on that stops a little past the 4:3 border.

4:3 never shows that end, so it was drawn no further. wide-tails.csv names the
pictures (those that scan_wide_stumps.py found and a look at them confirmed), and
in `until` the last clock to do it on, where the end itself leaves the picture, or
`first-`, the first one, where a case of wide_cases.py has those before it;
this works out, for every picture they show one after the other, the last piece
of it and how far on that piece has to be laid to go on where it ends:

    [SRWZ_EDITION=original] make_wide_tails.py DISC [--write]

Nothing is enlarged or turned over: the piece is the disc's, at its own size
and as it lies, again and again until it is out of the 16:9 picture. Writes
wide-tails.json, {archive file: [[bank, sequence, track, first, last, x, y, w, h,
dx, dy, count]]}, in lines of the picture from the corner of what the key shows.
bake_wide_pieces.py lays them in. A file that is another one in the original has its own
rows, by its own number, and The Best takes those.
"""
import argparse
from collections import defaultdict
import csv
import json
import os
import sys
from tempfile import TemporaryDirectory

import numpy as np

LONG = 44, 30, 20  # units of the screen that the piece is long: the first that has one way to go
OUT, LOW, TOP = 440, 84, -122  # where it may stop
SEES = 312, 300  # from there on the end is past the 4:3 border; that of a thick limb shows its face before


def spread(solid, here):
    """How many lines each texel is from there, along the picture and not straight."""
    far, step = np.full(solid.shape, 1 << 30), 0
    far[here] = 0
    while here.any():
        step += 1
        grown = here.copy()
        grown[1:] |= here[:-1]
        grown[:-1] |= here[1:]
        grown[:, 1:] |= grown[:, :-1].copy()
        grown[:, :-1] |= grown[:, 1:].copy()
        here = grown & solid & (far == 1 << 30)
        far[here] = step
    return far


def tail(alpha, to_screen, sign, length, other=0, thick=False):
    """(x, y, w, h, dx, dy) of the last piece of a picture, or why there is none.
    other: 1, at the end that is furthest from there; 2, at the one furthest from that,
    which is the end itself where a chain hangs straight down and its outermost line is a link's side."""
    ys, xs = np.nonzero(alpha >= 64)
    if not len(xs):
        return "no paint"
    at = to_screen(np.stack([xs, ys], 1) + 0.5)
    solid = alpha >= 64
    for k in np.argsort(-sign * at[:, 0], kind="stable").tolist():
        if not solid[ys[k], xs[k]]:
            continue
        here = np.zeros_like(solid)
        here[ys[k], xs[k]] = True
        far = spread(solid, here)
        hangs = far < 1 << 30
        if hangs.sum() >= 0.02 * len(xs):
            break
        solid = solid & ~hangs  # a speck beside the limb
    for _ in range(other):
        at = np.where(far < 1 << 30, far, -1)
        far = spread(solid, at == at.max())
    if thick:  # from the whole of the face it is cut off at, not from that one's corner
        y, x = np.nonzero(far <= max(1.5 * length, 50))
        lie = np.stack([x, y], 1) - np.array([x.mean(), y.mean()])
        way = np.linalg.svd(lie, full_matrices=False)[2][0]
        way = way if (np.array([xs[k] - x.mean(), ys[k] - y.mean()]) @ way) > 0 else -way
        on = lie @ way
        here = np.zeros_like(solid)
        here[y[on > on.max() - 3], x[on > on.max() - 3]] = True
        far = spread(solid, here)
    def middle(a, b):
        y, x = np.nonzero((far >= a) & (far <= b))
        return np.array([x.mean(), y.mean()]), max(np.ptp(x), np.ptp(y)) + 1
    end, wide = middle(0, 3)
    most = int(far[far < 1 << 30].max())
    length = min(int(length), most - 2)
    if length < 9:
        return f"only {length} lines of {most} that hang together"
    back, span = middle(length - 1, length + 2)
    half, wide = middle(length // 2 - 1, length // 2 + 1)
    if max(span, wide) > max(18, 0.9 * length):
        return "two ways from there: no end"
    y, x = np.nonzero(far <= length + 2)
    x0, y0, x1, y1 = x.min(), y.min(), x.max() + 1, y.max() + 1
    other = solid[y0:y1, x0:x1] & (far[y0:y1, x0:x1] == 1 << 30)
    if other.sum() > 0.05 * len(x):
        return "something else lies there"
    if thick and length < 30:  # too short a piece to tell the way from its middles
        end, back = way * length, 0
    way = tuple(int(round(q)) for q in end - back)
    return (int(x0), int(y0), int(x1 - x0), int(y1 - y0), *way)


def below(alpha, length=20):
    """The same of a limb that the picture's lower edge cuts straight across."""
    def middle(y):
        return np.flatnonzero(alpha[y] >= 64).mean()
    h = int(np.flatnonzero((alpha >= 64).sum(1) >= 4)[-1]) + 1
    xs = np.flatnonzero((alpha[h - length:h] >= 64).any(0))
    return int(xs.min()), h - length, int(np.ptp(xs)) + 1, length, int(round(middle(h - 1) - middle(h - length))), length


def beside(alpha, left, length=16):
    """The same of a thick rope that the picture's own left or right edge cuts off upright."""
    solid = alpha >= 64
    xs = np.flatnonzero(solid.sum(0) >= 4)
    x = int(xs[0]) if left else int(xs[-1]) + 1 - length
    def middle(x):
        return np.flatnonzero(solid[:, x]).mean()
    ys = np.flatnonzero(solid[:, x:x + length].any(1))
    way = int(round(middle(x) - middle(x + length - 1)))
    return x, int(ys.min()), length, int(np.ptp(ys)) + 1, -length if left else length, way if left else -way


def follows_side(kind, sign, go):
    """An outer end must travel outwards after the camera has posed it.

    The outermost pixels of a curve can be the side of a bend. Repeating
    them mostly up or down ladders the bend along the rim (Finger Net).
    Chains with a real hanging end and limbs cut below can be vertical.
    """
    return kind != "outer" or sign * go[0] * 2 >= abs(go[1])


def main():
    from bake_wide_pieces import Sequence
    from check_wide_picture import Checker, archive
    from script_assets import DOC, EDITION
    from wide_player import instances, media, tops
    from wide_textures import Textures
    from wide_tracks import EXPLICIT, FLIP, HIDDEN, SOLID
    args = argparse.ArgumentParser()
    args.add_argument("disc")
    args.add_argument("--write", action="store_true")
    args.add_argument("--only", type=int, nargs="+")
    args = args.parse_args()
    want = defaultdict(set)
    with (DOC / "wide-tails.csv").open() as f:
        for r in csv.DictReader(f):
            if r["edition"] == EDITION and (not args.only or int(r["file"]) in args.only):
                want[r["archive"], int(r["file"])].add((int(r["bank"]), int(r["sequence"]), int(r["track"]), r["side"], r["ends"], *map(int, r["until"][:-1].split() + ["9999"] if r["until"].endswith("-") else ["0", r["until"] or "9999"])))
    out = {}
    with TemporaryDirectory() as t:
        b = Checker(t)
        c, corners = b.sc.c, np.empty((4096, 11), "<f4")
        for (name, n), rows in sorted(want.items()):
            data, _ = media(name, n)
            b.start(name)
            b.member, b.numbers, b.places = n, {}, {}
            b.c.check_start()
            lib = b.library(data, list(archive(name).resources(n, data)))
            disc = b.original_data(name, n)
            sheets, cels, got, why = Textures(disc), {}, {}, defaultdict(set)
            bends = set()
            sides, twice, since, until = ({r[:3]: r[k] for r in rows} for k in (3, 4, 5, 6))
            def of(frame, q):
                seq = frame[int(q[8])][5]
                return seq["bank"], seq["index"], b.script_track(seq, int(q[9]))

            def paint(frame, q):
                """(alpha as it lies, width, height) of a picture, or None of one not read so."""
                _, at, *_, seq = frame[int(q[8])]
                where = seq["handle"], int(q[9])
                if where not in cels:
                    cels[where] = Sequence(c, seq).sample(int(q[9]))
                s = cels[where][int(at)]
                flags = int(s["b"])
                if flags & (HIDDEN | EXPLICIT | SOLID):
                    return None
                x, y, w, h = int(s["du"]) & 511, int(s["dv"]) & 511, int(s["u"]), int(s["v"])
                kind, sheet, palette = 4 if int(s["m"][3]) & 3 else 5, int(s["m"][3]) >> 2 & 15, int(s["m"][2])
                cel = x, y, w, h, kind, sheet, palette, flags & (FLIP[0] | FLIP[1])
                if cel not in cels:
                    colours = sheets.colours(kind, palette) if w and h and kind in sheets.packs and sheet < len(sheets.packs[kind][1]) else None
                    if colours is None:
                        cels[cel] = None
                    else:
                        a = np.array([[colours[sheets.index(kind, sheet, x + i, y + j)][3] for i in range(w)] for j in range(h)])
                        cels[cel] = a[::-1 if flags & FLIP[1] else 1, ::-1 if flags & FLIP[0] else 1]
                return None if cels[cel] is None else (cels[cel], w, h, (kind, sheet) if s["color"][3] >= 64 else None)

            def lies(frame, q, at, like):
                """Whether that picture has paint there, and is off that sheet, no shadow of it."""
                p = np.array(q[:8]).reshape(4, 2)
                if not ((p.min(0) < at) & (at < p.max(0))).all() or np.ptp(p[:, 0]) > 560 or not (got := paint(frame, q)):
                    return False
                try:
                    u, v = np.linalg.solve(np.stack([p[1] - p[0], p[2] - p[0]], 1), at - p[0])
                except np.linalg.LinAlgError:
                    return False
                alpha, w, h, art = got
                if art != like:
                    return False
                i, j = int(u * w), int(v * h)
                return 0 <= u < 1 and 0 <= v < 1 and (alpha[max(0, j - 2):j + 3, max(0, i - 2):i + 3] >= 64).any()

            for key in tops(lib, b.place):
                for clock, frame, _ in b.play(lib, key):
                    size = c.shot_corners(*instances(frame), 1., corners.ctypes.data, len(corners))
                    shown = [q for q in corners[:size].tolist() if q[10] and frame[int(q[8])][5]["data"] is lib.data]
                    for q in shown:
                        track = of(frame, q)
                        if track not in sides:
                            continue
                        at = int(frame[int(q[8])][1])
                        if not since[track] <= at <= until[track]:  # its own end has left the picture
                            continue
                        read = paint(frame, q)
                        if read is None:
                            why[track].add((at, "hidden or explicit"))
                            continue
                        alpha, w, h, art = read
                        p = np.array(q[:8]).reshape(4, 2)
                        ex, ey = (p[1] - p[0]) / w, (p[2] - p[0]) / h
                        sign = 1 if sides[track] == "right" else -1
                        scale = np.hypot(*ex)
                        ys, xs = np.nonzero(alpha >= 64)
                        for other in (False, True)[:1 + (twice[track] == "both")]:
                            for length, way in ((length, way) for way in ((1,) if other else (0,) if twice[track] == "outer" else (0, 2)) for length in LONG):
                                made = tail(alpha, lambda a: p[0] + a[:, :1] * ex + a[:, 1:] * ey, sign, length / scale, way, twice[track] == "thick")
                                if not isinstance(made, str):
                                    break
                            if twice[track] == "below":
                                made = below(alpha)
                            if twice[track] in ("beside", "flaring") and (alpha >= 64).any():  # the last grows thicker to its end
                                made = beside(alpha, sign * ex[0] < 0, 16 if twice[track] == "beside" else 5)
                            if isinstance(made, str):
                                why[track].add((at, made))
                                continue
                            x, y, w, h, dx, dy = made
                            go = dx * ex + dy * ey
                            near = (xs >= x) & (xs < x + w) & (ys >= y) & (ys < y + h)
                            ends = p[0] + xs[near, None] * ex + ys[near, None] * ey
                            end = ends[np.argmax(ends @ go)]
                            count = 0
                            if any(lies(frame, o, end + go / np.hypot(*go) * far, art) for far in (5, 9, 13) for o in shown if o is not q):
                                why[track].add((at, "another goes on there"))
                                continue
                            while SEES[twice[track] == "thick"] < sign * end[0] < OUT and TOP < end[1] < LOW and count < 8:
                                end = end + go
                                count += 1
                            if count:
                                if not follows_side(twice[track], sign, go):
                                    why[track].add((at, "side of a bend"))
                                    bends.add((track, at, other))
                                    continue
                                was = got.setdefault((track, at, other), (*made, 0))
                                got[track, at, other] = (*made, max(count, was[6]))
            # Several cameras can share a child track. A valid projection
            # elsewhere would put the same tiles back into the bad view.
            for bend in bends:
                got.pop(bend, None)
            lines = []
            for (track, at, other), made in sorted(got.items(), key=lambda q: (q[0][0], q[0][2], q[0][1])):
                if lines and lines[-1][:3] == list(track) and lines[-1][4] == at - 1 and lines[-1][5:] == list(made):
                    lines[-1][4] = at
                else:
                    lines.append([*track, at, at, *made])
            out[f"{name}{n}" if EDITION == "sp" else f"{EDITION}:{name}{n}"] = lines
            print(name, n, len(lines), "rows")
            for track in sorted(sides):
                clocks = sorted(at for tr, at, _ in got if tr == track)
                print("  ", *track, sides[track], "clocks", f"{clocks[0]}-{clocks[-1]} ({len(clocks)})" if clocks else "none", "| not:", sorted(why[track])[:4])
    if args.write:
        path = DOC / "wide-tails.json"
        known = json.loads(path.read_text()) if path.exists() else {}
        path.write_text("{\n" + ",\n".join(f'"{k}": {json.dumps(v)}' for k, v in sorted((known | out).items())) + "\n}\n")


if __name__ == "__main__":
    os.environ.setdefault("SRWZ_DISC", sys.argv[1])
    main()
