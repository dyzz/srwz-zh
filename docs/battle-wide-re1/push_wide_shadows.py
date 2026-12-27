"""Where a unit's shadow that waits past the 4:3 border has to be in 16:9.

The game draws the shadows itself, at tracks of types 130 and 131. In 4:3 such
a track often stops just past the border once the unit is gone, or waits there
for it. Listed is where it rests there for LEAST clocks or more, in the 16:9
picture, with nothing above it. From where its middle passes the 4:3 border it
goes FAR times as fast, so that it rests past the 16:9 border.

    [SRWZ_EDITION=original|best] SRWZ_BAKED=DIR push_wide_shadows.py [--only N ...] [--write]

DIR: the files as bake_wide_library.py --files wrote them, which have the units
and drawings pushed out already. Writes shadow-pushes.csv, which
bake_wide_pieces.py lays into cx and cy of the tracks: from clock `first` to
`last` 16:9 has the shadow x0 to x1 scene units further on. Offline.
"""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import ctypes as ct
import multiprocessing
from tempfile import TemporaryDirectory

import numpy as np

from push_wide_parked import lines
from scan_wide_parked import Parked, script
from script_assets import ARCHIVES, EDITION, sp_numbers
from wide_cases import push_at, shadow_table, unit_pushes
from wide_player import HALF169, archive, instances, tops
from wide_tracks import compiled, native

EDGE, OUT = 320, HALF169 + 150  # GS units: the 4:3 border; where the middle of the widest shadow is out of sight
LEAST, SLOW, WIDTH, SMALL = 8, 4, 70, .3  # clocks; GS units a clock; half a shadow; its least scale
CLOSE, FAR = 345, 7  # nearer in than that 4:3 shows it, too; the most it may gain
FIELDS = "archive", "file", "bank", "sequence", "track", "first", "last", "x0", "x1"


def rests(at):
    """Is it at rest there? For each frame of a stretch past the border."""
    slow = np.append(np.abs(np.diff(at)) <= SLOW, True)
    slow &= np.append(True, slow[:-1])
    seen = slow & (np.abs(at) < HALF169 + WIDTH)
    out = np.zeros(len(at), bool)
    k = np.flatnonzero(seen)
    for part in np.split(k, np.flatnonzero(np.diff(k) > 1) + 1) if len(k) else ():
        out[part] = len(part) >= LEAST
    return out


def covered(xs, above, nodes):
    """In which of these frames in a row does a unit stand above the shadow, or
    a picture that rests there with it? Smoke and streaks just go by."""
    out, stay = np.zeros(len(xs), bool), defaultdict(dict)
    for i, x in enumerate(xs):
        out[i] = any(abs(x - n) < WIDTH for n in nodes[i])
        for who, a, b in above[i]:
            if min(b, x + WIDTH, HALF169) - max(a, x - WIDTH, -HALF169) > 20:
                stay[who][i] = (a + b) / 2 - x
    for at in stay.values():
        if len(at) >= max(LEAST, .3 * len(xs)) and np.ptp(list(at.values())) < .5 * WIDTH:
            out[list(at)] = True
    return out


def one(n):
    b, (d, blocks) = baker, archive("TWP").file(n, own=True)  # whose track numbers the table has
    if not blocks:
        return []
    b.start("TWP", n)
    m, buf, plays = (ct.c_float * 6)(), np.zeros((2048, 8), "<f4"), []
    pushed = unit_pushes().get(("TWP", n), {})
    lib = b.library(d, blocks)
    for key in tops(lib):
        shadows, units = defaultdict(dict), defaultdict(list)
        for k, (_, frame, view) in enumerate(b.play(lib, key)):
            at = instances(frame)
            for r, q in enumerate(frame):
                s = q[5]
                if s["data"] is not lib.data:
                    continue
                for t, kind in enumerate(s["kinds"]):
                    if t and 128 <= kind <= 131:
                        b.sc.c.node_matrix(*at, 1.0, r, t, m)
                        if kind > 129:
                            shadows[q[4], s["bank"], s["index"], t][k] = q[1], m[4] * view[0], abs(m[0]), view[0]
                        elif abs(m[0]) >= SMALL:  # where 16:9 has it
                            units[k].append((m[4] + push_at(pushed.get((s["bank"], s["index"]), {}).get(t, []), q[1])) * view[0])
        if any(abs(q[1]) > CLOSE for at in shadows.values() for q in at.values()):
            plays.append((key, shadows, units))
    if not plays:
        return []
    above, new = {}, b.library(*script("TWP", n))
    for key, _, _ in plays:
        for k, (_, frame, view) in enumerate(b.play(new, key)):
            b.look(view)
            above[key, k] = [((*frame[int(q[0])][4], frame[int(q[0])][5]["index"], int(q[1])), q[4], q[5]) for q in buf[:b.sc.c.all_apart(*instances(frame), buf.ctypes.data, len(buf))].tolist()
                             if q[5] - q[4] < 500]
    b.look()
    asked, held = defaultdict(dict), defaultdict(set)
    for key, shadows, units in plays:
        for (_, *where), at in shadows.items():
            where, ks = tuple(where), np.array(sorted(at))
            t, x, size, zoom = (np.array([at[k][i] for k in ks]) for i in range(4))
            side = np.where(np.abs(x) > EDGE, np.sign(x), 0)
            cuts = np.flatnonzero((np.diff(ks) > 1) | (np.diff(side) != 0)) + 1
            for part in np.split(np.arange(len(ks)), cuts):
                rest = part[rests(x[part]) & (size[part] >= SMALL)] if side[part[0]] else []
                alone = [i for i, no in zip(rest, covered(x[rest], [above[key, ks[i]] for i in rest],
                                                          [units[ks[i]] for i in rest])) if not no] if len(rest) else []
                near = min(np.abs(x[alone]), default=0)
                if len(alone) < LEAST or len(alone) < .7 * len(rest) or near < CLOSE:
                    held[where] |= set(t[part].tolist())
                    continue
                far = min((OUT - EDGE) / (near - EDGE), FAR) - 1
                for i in part:
                    push = (abs(x[i]) - EDGE) * far * side[i] / zoom[i]
                    if abs(push) > abs(asked[where].get(int(t[i]), 0)):
                        asked[where][int(t[i])] = push
    rows = []
    for where, at in sorted(asked.items()):
        both = held[where] & at.keys()
        if len(both) > 2:
            print(f"TWP {n} {where}: it is not alone, or in sight, elsewhere on {len(both)} of {len(at)} clocks")
            continue
        got = lines({t: np.array([p, 0.]) for t, p in at.items()})
        rows += [("TWP", n, where[0], where[1], where[2], first, last, x0, x1) for first, last, x0, _, x1, _ in got]
    return rows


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
    jobs = args.only or [n for n in range(ARCHIVES["TWP"]) if EDITION == "sp" or sp_numbers()["TWP", n][1] == "other"]
    rows = []
    with TemporaryDirectory() as tmp:
        for name in ("wide_parked", "wide_bake", "wide_keys"):
            compiled(tmp, name)
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), begin, (tmp,)) as pool:
            for got in pool.map(one, jobs):
                rows += got
    print(len({r[1] for r in rows}), "files,", len({r[:5] for r in rows}), "shadows,", len(rows), "rows")
    if args.write:
        with shadow_table(EDITION).open("w", newline="") as f:
            csv.writer(f, lineterminator="\n").writerows([FIELDS, *sorted(rows)])
    elif args.only:
        print(*sorted(rows), sep="\n")


if __name__ == "__main__":
    main()
