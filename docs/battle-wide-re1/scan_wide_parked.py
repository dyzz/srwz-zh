"""What waits past the 4:3 border, where only 16:9 sees it: a picture or a unit
that stays put there and never comes into the 4:3 picture meanwhile.

Of the pictures only those that give it away while the shot goes on: `before`
and `after` say what they do at either end of that time: "cut" (another shot),
"pops" (from nothing, or to nothing, at once), "fades", "goes" (off, or comes to
rest). Those with a cut, a fade or a slow drift at both ends only with --all.

    [SRWZ_EDITION=original|best] [SRWZ_BAKED=DIR] scan_wide_parked.py pictures OUT.csv [--all] [--only N ...] [--workers 8]
    [SRWZ_EDITION=original|best] SRWZ_BAKED=DIR scan_wide_parked.py units OUT.csv ...

Offline. Of the disc's own files, or of the baked ones in DIR, as
bake_wide_library.py --files wrote it, which have both pushed out already where
unit-pushes.csv and picture-pushes.csv say so (tracks are the baked file's).
A row per run of LEAST clocks or more: how many cells of 5.3 x 4 GS units it
shows and where; `seen`: how many of them nothing else covers, in the middle of
the run.
"""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
import ctypes as ct
import multiprocessing
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

import scan_wide_units as scan
from bake_wide_pieces import Baker
from script_assets import ARCHIVES, EDITION, sp_numbers
from wide_player import archive, instances, media, tops
from wide_tracks import compiled, native

LONE = np.dtype([(k, "<i4") for k in "inst track bank inside left right x0 x1 y0 y1".split()])
LEAST, SEEN, STEP, LEAPS = 12, 6, 0.6, 2  # clocks; cells it shows; cells a clock a unit may move; a picture has to, to go
FIELDS = "kind", "archive", "member", "bank", "sequence", "track", "top_bank", "top", "first", "last", "side", "cells", "seen", "x0", "x1", "y0", "y1", "before", "after"


class Parked(Baker):
    code = "wide_parked"

    def __init__(self, tmp):
        super().__init__(tmp)
        p, i = ct.c_void_p, ct.c_int
        self.sc.c.lone_pictures.argtypes = [p, i, i, p, i]
        self.sc.c.all_shown.argtypes = [p, i, p, i]
        self.sc.c.lone_seen.argtypes = [p, i, i, i]
        self.sc.c.all_apart.argtypes = [p, i, p, i]


def runs(rows, step=STEP):
    """[(first index, last, its box)] of {index: (left, right, x0, x1, y0, y1)}
    where it moves no faster than that on the whole."""
    keys, out = sorted(rows), []
    for part in np.split(keys, np.flatnonzero(np.diff(keys) > 1) + 1) if keys else ():
        a = 0
        box = np.array([rows[k] for k in part])
        mid = (box[:, 2:4].sum(1) + box[:, 4:6].sum(1) * 1j) / 2
        still = np.append(np.abs(np.diff(mid)) <= 3, False)
        while a < len(part):  # as long as it goes no faster on the whole
            b = a
            while b + 1 < len(part) and still[b] and abs(mid[b + 1] - mid[a]) <= max(4 if step else 3, step * (b + 1 - a)):
                b += 1
            if b - a + 1 >= LEAST:
                out.append((int(part[a]), int(part[b]), box[(a + b) // 2]))
            a = b + 1
    return out


def beside(rows, frames, own, at, step):
    """What a picture does past the end `at` of its run."""
    k = at + step
    if not 0 <= k < len(frames):
        return "cut"
    here, there = ({(q[4], q[3], q[5]["bank"], q[5]["index"]) for q in frames[i][1]} for i in (at, k))
    if len(here & there) * 2 < len(here | there) or abs(frames[k][0] - frames[at][0]) > 4:
        return "cut"
    if k in rows:  # its box: did it go on at its own slow pace?
        a, b = (np.array(rows[i][2:6], float).reshape(2, 2).mean(1) for i in (at, k))
        return "goes" if np.abs(a - b).max() >= LEAPS else "drifts"
    if k in own:
        return "goes"
    sizes = [sum(rows[i][:2]) for i in range(at, at - 6 * step, -step) if i in rows]
    return "pops" if sizes[0] * 2 > max(sizes) else "fades"


def script(name, n):
    """The baked file, if there is a folder of them, or the disc's."""
    d, blocks = media(name, n)
    path = Path(os.environ["SRWZ_BAKED"]) / f"{name}{n:04d}.dat" if "SRWZ_BAKED" in os.environ else None
    if blocks and path and path.exists():
        d = path.read_bytes()
        blocks = list(archive(name).resources(n, d))
    return d, blocks


def pictures(b, name, n, every_end=False):
    d, blocks = script(name, n)
    if not blocks:
        return
    b.start(name, n)
    lib, buf, showing = b.library(d, blocks), np.zeros(256, LONE), np.zeros((2048, 2), "<i4")
    for key in tops(lib, b.place):
        found, frames, every = defaultdict(dict), [], defaultdict(set)
        for k, (clock, frame, _) in enumerate(b.play(lib, key)):
            frames.append((clock, frame))
            at = instances(frame)
            for h, t in showing[:b.sc.c.all_shown(*at, showing.ctypes.data, len(showing))].tolist():
                every[tuple(frame[h][4]), frame[h][5]["bank"], frame[h][5]["index"], t].add(k)
            for q in buf[:b.sc.c.lone_pictures(*at, SEEN, buf.ctypes.data, len(buf))].tolist():
                s = frame[q[0]][5]
                if s["bank"] > 1:
                    found[tuple(frame[q[0]][4]), s["bank"], s["index"], q[1], s["data"] is lib.data][k] = (*q[4:], q[0])
        for (path, bank, index, track, own), rows in found.items():
            for lo, hi, box in runs({k: v[:6] for k, v in rows.items()}, 0):
                mid = (lo + hi) // 2
                ends = [beside(rows, frames, every[path, bank, index, track], at, step) for at, step in ((lo, -1), (hi, 1))]
                if not every_end and not {"pops", "goes"} & set(ends):
                    continue
                seen = b.sc.c.lone_seen(*instances(frames[mid][1]), rows[mid][6], track)
                if seen >= SEEN:
                    yield ("picture" if own else "common", name, n, bank, index, track, *key[:2], frames[lo][0], frames[hi][0],
                           "right" if box[1] > box[0] else "left", int(box[:2].sum()), seen, *map(int, box[2:]), *ends)


def units(n):
    done = set()
    for target in scan.TARGETS[:2]:
        lib = scan.library(n, target)
        if not lib:
            return
        for key, play in scan.shots(lib):
            cache, found, clocks = {}, defaultdict(dict), []
            for k, (clock, frame) in enumerate(play):
                clocks.append(clock)
                for who, (r, inside, cells, x0, x1, y0, y1, _) in scan.boxes(frame, cache, (0, 1)).items():
                    if cells >= SEEN // 2 and not inside:
                        s = frame[frame[r][2]][5]
                        found[who, s["bank"], s["index"], who[1]][k] = (cells * (x1 <= 20), cells * (x0 >= 140), x0, x1, 2 * y0, 2 * y1)
            for (who, bank, index, track), rows in found.items():
                for lo, hi, box in runs(rows):
                    row = ("unit" if who[0] == 0 else "target", "TWP", n, bank, index, track, *key[:2], clocks[lo], clocks[hi],
                           "right" if box[1] > box[0] else "left", int(box[:2].sum()) * 2, int(box[:2].sum()) * 2, *map(int, box[2:]), "", "")
                    if row[:10] not in done:
                        done.add(row[:10])
                        yield row


def begin(folder, owners):
    global baker
    native(folder)
    baker = Parked(folder)
    scan.start(owners, folder)


def work(kind, name, n, every_end):
    return list(units(n) if kind == "units" else pictures(baker, name, n, every_end))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("kind", choices=("units", "pictures"))
    p.add_argument("out")
    p.add_argument("--all", action="store_true")
    p.add_argument("--only", type=int, nargs="+")
    p.add_argument("--workers", type=int, default=8)
    args = p.parse_args()
    jobs = [(args.kind, name, n, args.all) for name in ("TWP", "TCI") for n in range(ARCHIVES[name])
            if (args.kind == "pictures" or name == "TWP") and (n in args.only if args.only else EDITION == "sp" or sp_numbers()[name, n][1] != "same")]
    rows = []
    with TemporaryDirectory() as tmp:
        for name in ("wide_parked", "wide_bake", "wide_keys"):
            compiled(tmp, name)
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), begin, (tmp, scan.attackers())) as pool:
            for job in as_completed([pool.submit(work, *j) for j in jobs]):
                rows += job.result()
    with open(args.out, "w") as f:
        csv.writer(f, lineterminator="\n").writerows([FIELDS, *sorted(rows)])
    print(len(rows), "rows")


if __name__ == "__main__":
    main()
