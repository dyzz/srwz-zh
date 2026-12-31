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

import scan_wide_units as scan
from bake_wide_pieces import Baker
from script_assets import ARCHIVES, EDITION, sp_numbers
from wide_player import archive, media
from wide_tracks import compiled, native
from scan_wide_waits import SEEN, runs, waits

FIELDS = "kind", "archive", "member", "bank", "sequence", "track", "top_bank", "top", "first", "last", "side", "cells", "seen", "x0", "x1", "y0", "y1", "before", "after"


class Parked(Baker):
    code = "wide_parked"

    def __init__(self, tmp):
        super().__init__(tmp)
        p, i = ct.c_void_p, ct.c_int
        self.sc.c.all_apart.argtypes = [p, i, p, i]
        self.sc.c.apart_at.argtypes = [p, i, p, i, p]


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
    if blocks:
        b.start(name, n)
        for kind, *row in waits(b, b.library(d, blocks), every_end=every_end):
            yield kind, name, n, *row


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
