"""Did a push of push_wide_parked.py harm what the 16:9 picture shows inside 4:3?

Draws the frames in which a drawing is pushed twice, from the disc's file and
from the baked one, and counts the cells inside the 4:3 border that differ. A
part torn off a robot, or one that goes right through the picture to the other
side, shows here. What a continued background changes there is listed as well:
look at the pictures.

And did it tear one apart? `torn`: what of the disc's drawing goes on from
inside 4:3 past its border ends there in 16:9, for its far part was pushed out.

    [SRWZ_EDITION=original|best] SRWZ_BAKED=DIR check_wide_parked.py [--only N ...] [--workers 8]
"""
import argparse
import ctypes as ct
import csv
import multiprocessing
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from tempfile import TemporaryDirectory

import numpy as np

from bake_wide_pieces import Baker
from script_assets import EDITION
from wide_cases import picture_table
from wide_player import HALF169, archive, instances, tops

W, H, SEEN, CELLS = 160, 56, 40, 5  # the picture; a cell that differs; that many count
GROUND = (ct.c_float * 3)(70, 70, 90)


def pictures(b, d, n, pushed):
    """{(bank, sequence, clock): picture} of every other frame with a push."""
    out, lib = {}, b.library(d, list(archive("TWP").resources(n, d)))
    for key in tops(lib):
        for clock, frame, view in b.play(lib, key):
            at = (*key[:2], clock)
            if clock % 2 or at in out or not any(q[1] in pushed.get((q[5]["bank"], q[5]["index"]), ()) for q in frame):
                continue
            b.look(view)
            rgb = np.zeros((H, W, 3), "<f4")
            b.sc.c.shot_frame(*instances(frame), 1.0, 1, HALF169, W, H, GROUND, rgb.ctypes.data)
            out[at] = rgb.clip(0, 255).astype("<i2")
    return out


def torn(disc, baked):
    """How many cells past the 4:3 border are gone that hang on what is there still and comes from inside it."""
    old, new = (np.abs(p - GROUND[:]).max(2) > SEEN for p in (disc, baked))
    out = 0
    for side in (slice(None), slice(None, None, -1)):
        was, now = old[:, side][:, W * 5 // 8:], new[:, side][:, W * 5 // 8:]  # the last three eighths
        inside = W // 4 + 1  # 4:3's part of them
        kept, lost = was & now, was & ~now
        lost[:, :inside] = False
        held = np.zeros_like(kept)
        held[:, :inside] = kept[:, :inside]
        for x in range(inside, kept.shape[1]):  # what goes on outwards
            for step in range(2):
                near = held[:, x - 1] | (held[:, x] if step else False)
                held[:, x] = kept[:, x] & (near | np.append(near[1:], False) | np.append(False, near[:-1]))
        gone = np.zeros_like(lost)
        for x in range(inside, kept.shape[1]):
            for step in range(2):
                near = held[:, x - 1] | gone[:, x - 1] | (gone[:, x] if step else False)
                gone[:, x] = lost[:, x] & (near | np.append(near[1:], False) | np.append(False, near[:-1]))
        out = max(out, int(gone.sum()))
    return out


def one(n, pushed):
    with TemporaryDirectory() as tmp:
        b = Baker(tmp)
        b.start("TWP", n)
        disc, baked = (pictures(b, archive("TWP").read(n, own=own), n, pushed) for own in (True, False))
    found, apart = defaultdict(list), defaultdict(list)
    for at in disc.keys() & baked.keys():
        cells = int((np.abs(disc[at] - baked[at]).max(2) > SEEN)[:, W // 8 + 2:W * 7 // 8 - 2].sum())
        if cells >= CELLS:
            found[at[:2]].append((cells, at[2]))
        if (cells := torn(disc[at], baked[at])) >= CELLS:
            apart[at[:2]].append((cells, at[2]))
    return [f"{what}TWP {n} {key}: {len(q)} frames, clocks {min(t for _, t in q)}-{max(t for _, t in q)}, most {max(q)[0]} cells at {max(q)[1]}"
            for what, rows in (("", found), ("torn ", apart)) for key, q in sorted(rows.items())]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--only", type=int, nargs="+")
    p.add_argument("--workers", type=int, default=8)
    args = p.parse_args()
    files = defaultdict(lambda: defaultdict(set))
    with picture_table(EDITION).open(newline="") as f:
        for q in csv.DictReader(f):
            if not args.only or int(q["file"]) in args.only:
                files[int(q["file"])][int(q["bank"]), int(q["sequence"])].update(range(int(q["first"]), int(q["last"]) + 1))
    with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn")) as pool:
        for job in [pool.submit(one, n, dict(at)) for n, at in files.items()]:
            for line in job.result():
                print(line)
    print(len(files), "files")


if __name__ == "__main__":
    main()
