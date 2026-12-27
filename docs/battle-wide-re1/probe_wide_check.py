"""How much check_wide_picture.py misses: faults made on purpose.

    SRWZ_BAKED=DIR probe_wide_check.py [FILES] [--seed N] [--workers N]

In each of FILES files taken at random, tracks are shown as the disc has them,
without the pieces for 16:9, until that changes 20 rows or more just past the
4:3 border. Then the checker is asked. A line per fault it does not report: look
at those, for a piece may also have changed the colour only, and left no break.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import ctypes as ct
import multiprocessing
import random
from tempfile import TemporaryDirectory

import numpy as np

import check_wide_picture as check
from bake_wide_pieces import Sequence
from script_assets import ARCHIVES
from wide_player import archive, instances, media
from wide_tracks import HIDDEN, WIDE, compiled

LEAST, STEP = 20, 6     # rows; clocks


def pieces(c, seq):
    """[[a track of the disc, the tracks for 16:9 made from it]]"""
    q, out = Sequence(c, seq), []
    for k, has in enumerate(seq["cmds"][:1024]):
        b = q.sample(k)["b"] if has else np.zeros(0, "<u4")
        b = b[[t for t in q.times(k) if t < len(b)]]
        if len(b) and (b & np.uint32(HIDDEN)).all() and (b & np.uint32(WIDE)).any():
            if out:
                out[-1].append(k)
        else:
            out.append([k])
    return [t for t in out if len(t) > 1]


def probe(name, n, seed, data=None):
    """(file, sequence, rows, contrast, margin, top, clock, whether it is reported) or None"""
    me, rng = check.checker, random.Random(seed)
    c, much = me.c, ct.c_float()
    c.check_hole.argtypes = [ct.c_void_p, ct.c_int, ct.c_int, ct.c_void_p]
    dropped, drop = ct.c_int.in_dll(c, "dropped"), (ct.c_ubyte * 1024).in_dll(c, "drop")
    dropped.value = 0
    before = me.check(name, n, data)
    me.start(name, n)
    lib = me.library(data, list(archive(name).resources(n, data))) if data else me.library(*media(name, n))
    frames = [f for f in me.frames(lib, STEP) if f[3] == check.ALL]
    one, every = [], []
    for s in lib.seqs.values():
        own = pieces(c, s)
        one += [(s, t) for t in own]
        every += [(s, sum(own, []))] if own else []
    rng.shuffle(one)
    rng.shuffle(every)
    try:
        for s, tracks in one[:12] + every[:6]:
            ct.memset(drop, 0, 1024)
            for k in tracks:
                drop[k] = 1
            dropped.value = s["handle"] + 1
            seen = [(c.check_hole(*instances(f), right, ct.byref(much)), round(much.value), right, top[:2], clock)
                    for top, clock, f, _ in frames if any(q[0] == s["handle"] for q in f) for right in (0, 1)]
            rows, step, right, top, clock = max(seen, default=(0,) * 5)
            if rows < LEAST:
                continue
            margin, key = "right" if right else "left", (s["bank"], s["index"])
            fresh = [r for r in me.check(name, n, data) if r not in before]
            return (f"{name}:{n}", key, rows, step, margin, top, clock,
                    any(r[5] == margin and (r[1:3] == key or r[6:8] == top) for r in fresh))
    finally:
        dropped.value = 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", type=int, nargs="?", default=300)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--workers", type=int, default=8)
    args = p.parse_args()
    files = random.Random(args.seed).sample([(a, n) for a in ("TWP", "TCI") for n in range(ARCHIVES[a])], args.files)
    with TemporaryDirectory() as tmp:
        for name in ("wide_check", "wide_keys"):
            compiled(tmp, name)
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), check.begin, (tmp, "", {})) as pool:
            made = [r for r in pool.map(probe, *zip(*files), [args.seed] * len(files)) if r]
    for r in made:
        if not r[-1]:
            print("not reported", *r[:-1])
    print(f"{len(made)} faults made, {sum(r[-1] for r in made)} reported")


if __name__ == "__main__":
    main()
