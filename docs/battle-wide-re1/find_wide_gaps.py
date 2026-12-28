"""Pieces for 16:9 that drop out for a clock or two, for the picture's own edge
or corner peeps into 4:3 then and the rules leave such an edge alone.

    [SRWZ_EDITION=original|best] find_wide_gaps.py [TWP:187 ...] [--workers 6]

Bakes each such file twice, as it is and with those holes filled, and tells
where a margin is unlike the clocks before and after it, and would not be if
they were: file, sequence, clock, cells of 5 units, clocks. Look at the pictures;
what is one is mended by `Ends` in wide_cases.py. About two minutes for all.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
import multiprocessing
from tempfile import TemporaryDirectory

import numpy as np

from bake_wide_pieces import SHOWN, WANT, Baker
from script_assets import ARCHIVES, sp_number
from wide_cases import CASES, DRAWN, Case, Ends
from wide_player import HALF169, archive, shot, tops

MOST = 2             # clocks of a hole
UNLIKE, LIKE = 20, 14  # of 255
CELLS = 10
W, H, LOW, MARGIN = 140, 56, 46, 17  # the picture; its rows above the message window; columns past 4:3


class Gaps(Baker):
    def asks(self, lib):
        """Keeps in gaps {(bank, sequence, track): (sides, clocks of the holes, those and all it goes on at)}."""
        recs, views = super().asks(lib)
        self.gaps, where = {}, {s["handle"]: (s["bank"], s["index"]) for s in lib.seqs.values()}
        key = recs["handle"].astype(np.int64) << 12 | recs["track"]
        order = np.argsort(key, kind="stable")
        for own in np.split(order, np.flatnonzero(np.diff(key[order])) + 1) if len(recs) else ():
            time, state = recs["time"][own], recs["side"]["state"][own]
            sides, holes, on = [], set(), set()
            for k in range(4):
                want = np.unique(time[state[:, k] == WANT]).tolist()
                those = {t for a, b in zip(want, want[1:]) if 1 < b - a <= MOST + 1 and
                         ((time > a) & (time < b) & (state[:, k] == SHOWN)).any() for t in range(a + 1, b)}
                if those:
                    sides.append(k)
                    holes |= those
                    on |= those | set(want)
            if holes:
                first = recs[own[0]]
                self.gaps[(*where[int(first["handle"])], int(first["track"]))] = sides, holes, sorted(on)
        return recs, views


def begin(folder):
    global baker
    baker = Gaps(folder)


def holes(baker, name, n):
    """[(archive, file, bank, sequence, clock, cells, clocks)]"""
    here, before = (name, sp_number(name, n)), baker.bake(name, n)[0]
    case = CASES.get(here, Case())
    gaps = {k: v for k, v in getattr(baker, "gaps", {}).items() if k not in case.tracks}
    baker.gaps = {}
    if not gaps:
        return []
    CASES[here] = replace(case, tracks={**case.tracks, **{
        k: Ends({side: (DRAWN, 0) for side in sides}, cut=False, clocks=on) for k, (sides, _, on) in gaps.items()}})
    try:
        after = baker.bake(name, n)[0]
    finally:
        CASES[here] = case
    clocks, out = {}, []
    for (bank, index, _), (_, those, _) in gaps.items():
        clocks.setdefault((bank, index), set()).update(those)
    baker.start(name)
    libs = [baker.library(d, list(archive(name).resources(n, d))) for d in (before, after)]
    for key in tops(libs[0], baker.cutin):
        plays, seen = [list(baker.timeline(lib).play(lib.seq(*key))) for lib in libs], {}
        hole = [any(q[1] in clocks.get((q[5]["bank"], q[5]["index"]), ()) for q in frame) for _, frame in plays[0]]

        def picture(which, k):
            if (which, k) not in seen:
                full = shot(baker.sc, plays[which][k][1], True, HALF169, W, H)[:LOW]
                seen[which, k] = np.stack([full[:, :MARGIN], full[:, -MARGIN:]])
            return seen[which, k]

        def unlike(a, b, much=UNLIKE):
            return np.abs(a - b).max(-1) > much

        found = []
        for k in range(1, len(hole) - 1):
            if not hole[k]:
                continue
            now, filled = picture(0, k), picture(1, k)
            bare = unlike(now, filled)
            if bare.sum() < CELLS:
                continue
            for step in (-1, 1):  # the next clock without a hole
                at = k + step
                while 0 < at < len(hole) - 1 and hole[at] and abs(at - k) <= MOST:
                    at += step
                bare &= unlike(now, picture(0, at)) & ~unlike(filled, picture(0, at), LIKE)
            if (cells := int(bare.sum((1, 2)).max())) >= CELLS:
                found.append((cells, plays[0][k][0]))
        if found:
            out.append((name, n, *key[:2], max(found)[1], max(found)[0], len(found)))
    return out


def one(file):
    return holes(baker, *file)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="*")
    p.add_argument("--workers", type=int, default=6)
    args = p.parse_args()
    files = [(f.split(":")[0], int(f.split(":")[1])) for f in args.files] or [(a, n) for a in ("TWP", "TCI") for n in range(ARCHIVES[a])]
    with TemporaryDirectory() as folder:
        begin(folder)  # the workers find it compiled
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), begin, (folder,)) as pool:
            for rows in pool.map(one, files, chunksize=2):
                for row in rows:
                    print(*row)


if __name__ == "__main__":
    main()
