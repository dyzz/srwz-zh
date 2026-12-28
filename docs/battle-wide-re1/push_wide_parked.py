"""Where a drawing that waits past the 4:3 border has to be in 16:9.

What a script draws itself, a robot in flight, a sword, smoke, often stops just
past the 4:3 border, or waits there for its turn. wide-parked.csv lists those
that a look at the pictures of scan_wide_parked.py found out of place; each row
names one picture of the drawing. All that touches it out there goes with it, unless
its row says "alone": a chain that hangs on it, say, that goes on inside 4:3.
From the clock it has left the 4:3 picture it goes on, no slower than it left,
till it is past the 16:9 border; the same backwards before it comes in. What no
frame of the shot has in 4:3 is out all the time.

    [SRWZ_EDITION=original|best] push_wide_parked.py [--only N ...] [--write]

Writes picture-pushes.csv, which bake_wide_pieces.py lays into the scripts: from
clock `first` to `last` of a sequence 16:9 has the picture (x0, y0) to (x1, y1)
scene units further on. 4:3 plays the disc's track as before. Offline.
"""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import multiprocessing
from tempfile import TemporaryDirectory

import numpy as np

from scan_wide_parked import Parked
from script_assets import EDITION
from wide_cases import parked, picture_table
from wide_files import split
from wide_player import HALF169, archive, instances, media, tops
from wide_tracks import compiled, native

# GS units: between parts of one drawing, that they may go apart in a frame, that only a cut does; clocks to be out in; cells that count
MARGIN, APART, JUMP, SOONEST, LEAST = 12, 8, 200, 14, 4
FIELDS = "archive", "file", "bank", "sequence", "track", "first", "last", "x0", "y0", "x1", "y1"
HALF = np.array([HALF169 + 6, 112 + 116])
EDGE, FAREST = 312, 1900  # the 4:3 border, with some to spare; what the GS can still place


def near(a, b):
    return a[4] - MARGIN < b[5] and b[4] - MARGIN < a[5] and a[6] - MARGIN < b[7] and b[6] - MARGIN < a[7]


def drawing(shows, begin):
    """What lies out there and touches these, at first or second hand."""
    out, todo = set(begin), list(begin)
    while todo:
        a = shows[todo.pop()]
        for name, q in shows.items():
            if name not in out and not q[2] and q[5] - q[4] < 500 and (q[4] + q[5]) * (a[4] + a[5]) > 0 and near(a, q):
                out.add(name)
                todo.append(name)
    return out


def middle(rows, names):
    return np.array([[(rows[n][4] + rows[n][5]) / 2, (rows[n][6] + rows[n][7]) / 2] for n in names])


def moved(a, b, names):
    """How far the drawing went between two frames: what most of its parts did."""
    both = [n for n in names if n in a and n in b]
    return np.median(middle(b, both) - middle(a, both), 0) if both else np.zeros(2)


def flashes(a, b):
    """Is one of these over three times the other, both ways? Then it did not go from there to here."""
    (w, h), (x, y) = ((q[5] - q[4] + 1, q[7] - q[6] + 1) for q in (a, b))
    return min(w / x, h / y) > 3 or max(w / x, h / y) < 1 / 3


def together(a, b, names, kept):
    """Those of `names` that go between these two frames as `kept` do."""
    way_ = moved(a, b, kept)
    return {n for n in names if n in kept or not (n in a and n in b) or np.abs(moved(a, b, {n}) - way_).max() < APART}


def same_way(frames, seed, mid, first, last):
    """What lies out there on the same side and came there, or leaves, as the
    seed does: parts of its drawing that touch none of the others in sight."""
    out, side = set(), sum(frames[mid][1][seed][4:6]) > 0
    for at, step in ((first, -1), (last, 1)):
        for k in range(at + 8 * step, at, -step):
            if 0 <= k < len(frames) and seed in frames[k][1]:
                go = moved(frames[k][1], frames[at][1], {seed})
                if 20 < np.abs(go).max() < 3 * JUMP:
                    out |= {n for n, q in frames[mid][1].items() if not q[2] and q[5] - q[4] < 500 and (sum(q[4:6]) > 0) == side
                            and n in frames[k][1] and n in frames[at][1]
                            and np.abs(moved(frames[k][1], frames[at][1], {n}) - go).max() < max(2, np.abs(go).max() * .1)}
                break
    return out


def need(shows, names, u):
    """How far along u all of these are past the 16:9 border."""
    out = 0
    for n in names:
        q, best = shows[n], np.inf
        for axis in (0, 1):
            if abs(u[axis]) > .05:
                edge = HALF[axis] - q[4 + 2 * axis] if u[axis] > 0 else HALF[axis] + q[5 + 2 * axis]
                best = min(best, edge / abs(u[axis]))
        out = max(out, best)
    return out


def way(shows, names, speed, side):
    """The direction it leaves in: its own, unless that is no way out."""
    size = np.hypot(*speed)
    if size > 1:
        u = speed / size
        if u[0] * side > .3 and need(shows, names, u) < 700:
            return u
    return np.array([side, 0.])


def ramp(frames, bodies, ks, speed, side):
    """[push] for the frames ks, from the one next to the 4:3 picture on."""
    first = ks[0]
    u = way(frames[first][1], bodies[first], speed, side)
    far = max(need(frames[k][1], bodies[k], u) for k in ks)
    pace, out, gone, most = max(speed @ u, far / SOONEST), [], 0, 0
    for i, k in enumerate(ks):
        if i:
            gone += moved(frames[ks[i - 1]][1], frames[k][1], bodies[k] & bodies[ks[i - 1]]) @ u
        most = max(most, min(pace * abs(frames[k][0] - frames[first][0]) - gone, far))
        out.append(most * u)
    return np.array(out)


def pushes(frames, seed, first, last, alone=False):
    """{frame: (names, push)} for one drawing in one shot. alone: for the seed only."""
    joined = (lambda shows, begin: set(begin) & {seed}) if alone else drawing
    ks = [k for k, (clock, shows, _) in enumerate(frames) if first <= clock <= last and seed in shows and not shows[seed][2]]
    if not ks:
        return {}
    mid = ks[len(ks) // 2]
    rest = joined(frames[mid][1], {seed})
    for k in ks:  # what only passes by, or changes its shape there, is not of it
        rest = together(frames[mid][1], frames[k][1], rest, {seed})
    if not alone:
        rest |= same_way(frames, seed, mid, ks[0], ks[-1])
    beside = frames[max(mid - 1, 0)][1], frames[min(mid + 1, len(frames) - 1)][1]
    bodies, ends = {mid: together(*beside, joined(frames[mid][1], rest), rest)}, []
    for step in (-1, 1):
        k, how = mid, "cut"
        while 0 <= k + step < len(frames) and abs(frames[k + step][0] - frames[k][0]) <= 4:
            here, there = frames[k][1], frames[k + step][1]
            same = bodies[k] & there.keys()
            if not same or np.abs(moved(here, there, same)).max() > JUMP or seed in same and flashes(here[seed], there[seed]):
                break
            own = {seed} & here.keys() & there.keys()
            go = not own or np.abs(moved(here, there, own)).max() > 1
            came = {n for n in same & rest or same if there[n][2] >= LEAST}
            if own and there[seed][2] >= LEAST or came and (go and np.abs(moved(here, there, came)).max() > 1):  # else it is the dust round it, or only grew less clear
                how = "goes"
                break
            k += step
            same = {n for n in same if not there[n][2]} or same
            bodies[k] = together(here, there, joined(there, same), same)
        ends.append(how)
    ks = sorted(bodies)
    side = 1 if sum(sum(frames[mid][1][n][4:6]) for n in bodies[mid]) > 0 else -1
    legs = []
    for how, order, step in ((ends[0], ks, -1), (ends[1], ks[::-1], 1)):
        if how == "cut":
            continue
        k = order[0]
        clocks = abs(frames[k + step][0] - frames[k][0]) or 1
        speed = moved(frames[k + step][1], frames[k][1], bodies[k]) / clocks
        leg = ramp(frames, bodies, order, speed, side)
        legs.append(leg if step < 0 else leg[::-1])
    if not legs:
        u = np.array([side, 0.])
        far = max(need(frames[k][1], bodies[k], u) for k in ks)
        legs = [np.tile(far * u, (len(ks), 1))]
    if len(legs) == 2:
        size = np.hypot(*np.moveaxis(np.array(legs), 2, 0))
        t = np.linspace(0, 1, len(ks))[:, None]
        way_ = [leg / np.maximum(s, 1)[:, None] for leg, s in zip(legs, size)]
        turn = [w[np.argmax(s)] for w, s in zip(way_, size)]
        legs = [size.min(0)[:, None] * (turn[0] * (1 - t) + turn[1] * t)]
    return {k: (bodies[k], legs[0][i]) for i, k in enumerate(ks)}


def lines(at):
    """{clock: push} as the fewest straight lines within 2 units of it."""
    out, clocks = [], sorted(at)
    while clocks:
        n = 1
        while n < len(clocks) and clocks[n] - clocks[n - 1] == 1:
            n += 1
        run, clocks = clocks[:n], clocks[n:]
        while run:
            n = len(run)
            while n > 2:
                a, b = at[run[0]], at[run[n - 1]]
                if all(np.abs(a + (b - a) * i / (n - 1) - at[run[i]]).max() <= 2 for i in range(n)):
                    break
                n -= 1
            out.append((run[0], run[n - 1], *np.round(at[run[0]]).astype(int).tolist(), *np.round(at[run[n - 1]]).astype(int).tolist()))
            run = run[n:]
    return out


def seen(box):
    """Does 16:9 show anything there? Its border is HALF, with some to spare."""
    return box[0] < HALF[0] and box[1] > -HALF[0] and box[2] < HALF[1] and box[3] > -HALF[1]


def astray(box, push):
    """Does the push show a picture where it is not? One from the left going
    right through the 4:3 picture, or what is out of sight coming into it. And
    too far out the GS wraps it round."""
    to = box + np.repeat(push, 2)
    out = box[0] >= EDGE or box[1] <= -EDGE
    return seen(to) and (not seen(box) or out and (to[0] < EDGE and to[1] > -EDGE or box[0] * push[0] < 0)) or np.abs(to[:2]).max() > FAREST


def one(name, n, seeds):
    b, (d, blocks) = baker, media(name, n)
    b.start(name, n)
    if b.case.split:
        d = split(d, blocks, b.case.split)
        blocks = list(archive(name).resources(n, d))
    lib, buf = b.library(d, blocks), np.zeros((2048, 8), "<f4")
    asked, told, met = defaultdict(list), [], set()
    for key in tops(lib, b.place):
        frames = []
        for clock, frame, view in b.play(lib, key):
            b.look(view)
            rows = buf[:b.sc.c.all_apart(*instances(frame), buf.ctypes.data, len(buf))].tolist()
            shows = {}
            for q in rows:
                i = frame[int(q[0])]
                if abs(q[4] + q[5]) < 2 * EDGE and abs(q[6] + q[7]) < 2 * 224:  # faint or covered, but in the picture
                    q[2] = max(q[2], LEAST)
                shows[i[4], i[5]["bank"], i[5]["index"], int(q[1])] = q
            frames.append((clock, shows, (frame, view[0])))
        found = {}  # {frame: {picture: push}}
        for bank, index, track, first, last, alone in seeds:
            for seed in {q for _, shows, _ in frames for q in shows if q[1:] == (bank, index, track)}:
                for k, (names, far) in pushes(frames, seed, first, last, alone).items():
                    met.add((bank, index, track, first))
                    for q in names:
                        if astray(np.array(frames[k][1][q][4:]), far):  # the other side's drawing met it
                            continue
                        old = found.setdefault(k, {}).get(q)
                        if old is None or np.hypot(*far) > np.hypot(*old):
                            found[k][q] = far
        for k, (clock, shows, (frame, zoom)) in enumerate(frames):
            for q, row in shows.items():
                inst = frame[int(row[0])]
                if inst[5]["data"] is lib.data:
                    asked[q[1:]].append((inst[1], found.get(k, {}).get(q, np.zeros(2)) / zoom, row[2], np.array(row[4:]), zoom))
    b.look()
    rows = []
    for where, plays in sorted(asked.items()):
        at, held = {}, {t for t, far, inside, *_ in plays if inside and not np.any(far)}
        for t, far, *_ in plays:  # where one play has it out there unpushed, the other's push is as good
            if np.hypot(*far) > np.hypot(*at.get(t, (0, 0))):
                at[t] = far
        sight = {t for t, _, _, box, _ in plays if seen(box)}
        at = {t: far for t, far in at.items() if t in sight}  # else 16:9 does not show it out there either
        if not at:
            continue
        if held & at.keys():
            told.append(f"{name} {n} {where}: 4:3 shows it elsewhere on {len(held & at.keys())} of {len(at)} clocks")
            continue
        wrong = {t for t, _, _, box, zoom in plays if t in at and astray(box, at[t] * zoom)}
        if wrong:
            told.append(f"{name} {n} {where}: the push shows it where it is not, on {len(wrong)} of {len(at)} clocks: {min(wrong)}-{max(wrong)}")
            continue
        rows += [(name, n, *where, *line) for line in lines(at)]
    told += [f"{name} {n}: {q} not met" for q in {tuple(s[:4]) for s in seeds} - met]
    return rows, told


def begin(folder):
    global baker
    native(folder)
    baker = Parked(folder)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--only", type=int, nargs="+")
    p.add_argument("--write", action="store_true")
    p.add_argument("--workers", type=int, default=8)
    args = p.parse_args()
    jobs = {k: v for k, v in parked().items() if not args.only or k[1] in args.only}
    rows = []
    with TemporaryDirectory() as tmp:
        for name in ("wide_parked", "wide_bake", "wide_keys"):
            compiled(tmp, name)
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), begin, (tmp,)) as pool:
            for job in [pool.submit(one, *key, seeds) for key, seeds in jobs.items()]:
                got, told = job.result()
                rows += got
                print(*told, sep="\n", end="\n" if told else "")
    print(len({r[:2] for r in rows}), "files,", len({r[:5] for r in rows}), "pictures,", len(rows), "rows")
    if args.write:
        table = picture_table(EDITION)
        if args.only and table.exists():  # the others' stay
            with table.open(newline="") as f:
                rows += [(r[0], *map(int, r[1:])) for r in list(csv.reader(f))[1:] if int(r[1]) not in args.only]
        with table.open("w", newline="") as f:
            csv.writer(f, lineterminator="\n").writerows([FIELDS, *sorted(rows)])


if __name__ == "__main__":
    main()
