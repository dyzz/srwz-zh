"""Where a unit's shadow that waits past the 4:3 border has to be in 16:9.

The game draws the shadows itself, at tracks of types 130 and 131. In 4:3 such
a track often stops just past the border once the unit is gone, or waits there
for it. Listed is where it rests there for LEAST clocks or more, in the 16:9
picture, with nothing above it. From where its middle passes the 4:3 border it
goes FAR times as fast, so that it rests past the 16:9 border.

    [SRWZ_EDITION=original|best] SRWZ_BAKED=DIR push_wide_shadows.py [--only N ...] [--write]
    [SRWZ_EDITION=original|best] SRWZ_DISC=ISO push_wide_shadows.py --check ISO [--seen FILE]

DIR: the files as bake_wide_library.py --files wrote them, which have the units
and drawings pushed out already. Writes shadow-pushes.csv, which
bake_wide_pieces.py lays into cx and cy of the tracks: from clock `first` to
`last` 16:9 has the shadow x0 to x1 scene units further on. Offline.

--check: does the table still fit a finished disc? SRWZ_DISC is the one it was
made from. A drawing that is pushed out, or a unit that goes elsewhere, leaves a
shadow behind that had none before. FILE keeps the answers, by the bytes of the
member and of this program.
"""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import ctypes as ct
from hashlib import sha256
import json
import multiprocessing
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

from check_wide_picture import program
from push_wide_parked import lines
from scan_wide_parked import Parked, script
from script_assets import ARCHIVES, Archive, EDITION, sp_numbers
from wide_cases import push_at, shadow_table, unit_pushes
from wide_player import HALF169, archive, instances, tops
from wide_tracks import compiled, native

EDGE, OUT = 320, HALF169 + 150  # GS units: the 4:3 border; where the middle of the widest shadow is out of sight
LEAST, SLOW, WIDTH, SMALL = 8, 4, 70, .3  # clocks; GS units a clock; half a shadow; its least scale
CLOSE, FAR = 345, 7  # nearer in than that 4:3 shows it, too; the most it may gain
TALL = 190  # lines, of 224: what is as high as the picture is a background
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
    corners = np.zeros((2048, 11), "<f4")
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
                        elif abs(m[0]) >= SMALL and any(c for _, c in s["cmds"][t]):  # something is mounted there: where 16:9 has it
                            units[k].append((m[4] + push_at(pushed.get((s["bank"], s["index"]), {}).get(t, []), q[1])) * view[0])
        if any(abs(q[1]) > CLOSE for at in shadows.values() for q in at.values()):
            plays.append((key, shadows, units))
    if not plays:
        return []
    above, new = {}, b.library(*(script("TWP", n) if finished is None else finished.file(n, own=True)))
    for key, _, _ in plays:
        for k, (_, frame, view) in enumerate(b.play(new, key)):
            b.look(view)
            count = b.sc.c.all_apart(*instances(frame), buf.ctypes.data, len(buf))
            added = b.sc.c.shot_corners(*instances(frame), 1.0, corners.ctypes.data, len(corners))
            added = {(int(i), int(t)) for i, t, own in corners[:added, 8:] if not own}  # by the bake: nothing with a shadow
            above[key, k] = [((*frame[int(i)][4], frame[int(i)][5]["index"], int(t)), a, b)
                             for i, t, inner, outer, a, b, top, low in buf[:count].tolist()
                             if b - a < 500 and inner + outer and low - top < TALL and (i, t) not in added]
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
                past = [i for i in alone if abs(x[i]) >= CLOSE]  # the rest of them drifts in, or out
                near = min(np.abs(x[past]), default=0)
                if len(past) < LEAST or len(alone) < .7 * len(rest) or len(past) < .7 * len(alone):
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


def looked(n, code, past):
    """The answer for one file of a finished disc, with what identifies its bytes."""
    key = sha256(repr((code, n)).encode())
    for data in (archive("TWP").read(n), finished.read(n), *(archive("TRICMN").read(k) for k in range(ARCHIVES["TRICMN"]))):
        key.update(sha256(data).digest())
    key = key.hexdigest()
    return n, key, past[key] if key in past else one(n)


def begin(folder, disc=None):
    global baker, finished
    native(folder)
    baker, finished = Parked(folder), disc and Archive("TWP", disc)


def differs(rows):
    """Prints the shadows for which the table has something else than `rows`, and says whether there are any."""
    with shadow_table(EDITION).open() as f:
        table = defaultdict(set)
        for r in csv.DictReader(f):
            table[r["archive"], *(int(r[k]) for k in FIELDS[1:5])].add(tuple(int(r[k]) for k in FIELDS[5:]))
    now = defaultdict(set)
    for r in rows:
        now[tuple(r[:5])].add(tuple(r[5:]))
    wrong = [k for k in sorted(now.keys() | table.keys()) if now[k] != table[k]]
    for k in wrong:
        print("shadow", *k, "waits in sight" if not table[k] else "is pushed, and need not be" if not now[k] else "has to go otherwise")
    print(len(now), "shadows,", len(wrong), "not as the table has them")
    return bool(wrong)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--only", type=int, nargs="+")
    p.add_argument("--write", action="store_true")
    p.add_argument("--check", type=Path, metavar="ISO")
    p.add_argument("--seen", type=Path, metavar="FILE")
    p.add_argument("--workers", type=int, default=8)
    args = p.parse_args()
    jobs = args.only or [n for n in range(ARCHIVES["TWP"]) if EDITION == "sp" or sp_numbers()["TWP", n][1] == "other"]
    rows = []
    with TemporaryDirectory() as tmp:
        for name in ("wide_parked", "wide_bake", "wide_keys"):
            compiled(tmp, name)
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), begin, (tmp, args.check)) as pool:
            if args.check:
                code = sha256((program(("wide_parked", "wide_bake", "wide_keys")) + repr(sorted(unit_pushes().items()))).encode()).hexdigest()
                past = json.loads(args.seen.read_text()) if args.seen and args.seen.exists() else {}
                past = {e: q for e, q in past.items() if q["program"] == code or e != EDITION}
                kept = past.get(EDITION, {"found": {}})["found"]
                for job in [pool.submit(looked, n, code, kept) for n in jobs]:
                    _, key, got = job.result()
                    rows += got
                    kept[key] = got
                if args.seen:
                    args.seen.parent.mkdir(parents=True, exist_ok=True)
                    args.seen.write_text(json.dumps(past | {EDITION: {"program": code, "found": kept}}))
            else:
                for got in pool.map(one, jobs):
                    rows += got
    if args.check:
        return differs(rows)
    print(len({r[1] for r in rows}), "files,", len({r[:5] for r in rows}), "shadows,", len(rows), "rows")
    if args.write:
        if args.only:  # the others' stay
            with shadow_table(EDITION).open(newline="") as f:
                rows += [(r[0], *map(int, r[1:])) for r in list(csv.reader(f))[1:] if int(r[1]) not in args.only]
        with shadow_table(EDITION).open("w", newline="") as f:
            csv.writer(f, lineterminator="\n").writerows([FIELDS, *sorted(rows)])
    elif args.only:
        print(*sorted(rows), sep="\n")


if __name__ == "__main__":
    sys.exit(main())
