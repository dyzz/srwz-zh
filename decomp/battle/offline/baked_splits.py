"""Compare simultaneous attacks on two completed discs of one edition.

SRWZ_DISC is the candidate. --prior is a trusted wide disc, independently
loaded by another set of workers. As in check_split_turns, consider the
squads deployed by the stages, and optionally extra ordered weapon pairs.
Keep the result for each target, outcome and camera pair separate. Counting
only pairs misses new overflows when a different camera was already over.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import multiprocessing
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "docs/battle-wide-re1"))


def together(a, b, delay):
    """The second track waits at its first pose. The first to finish holds."""
    end = max(len(a), len(b) + delay)
    return np.pad(a, (0, end - len(a)), "edge") + np.pad(b, (delay, end - delay - len(b)), "edge")


def compare(first, second, old_first, old_second, squads, delay, limit):
    """One row per currently overflowing route. Flag new unsafe clocks and
    higher peaks, even when the same weapons were already over capacity."""
    for (target, lives), plays in first.items():
        if not squads[target] and not lives:
            continue
        for (other, survives), more in second.items():
            if target != other:
                continue
            left = old_first[target, lives]
            right = old_second[other, survives]
            if len(left) != len(plays) or len(right) != len(more):
                raise ValueError("the two discs do not have the same shots")
            for i, a in enumerate(plays):
                for j, b in enumerate(more):
                    if int(a.max()) + int(b.max()) <= limit:
                        continue
                    now = together(a, b, delay)
                    peak = int(now.max())
                    if peak <= limit:
                        continue
                    if len(left[i]) != len(a) or len(right[j]) != len(b):
                        raise ValueError(f"different shot lengths at target {target}, shots {i}, {j}")
                    was = together(left[i], right[j], delay)
                    unsafe = now > limit
                    fresh = np.flatnonzero(unsafe & (was <= limit))
                    bigger = int(np.count_nonzero(unsafe & (now > was)))
                    yield (target, int(lives), int(survives), i, j, int(was.max()), peak,
                           int(unsafe.sum()), len(fresh), int(fresh[0]) if len(fresh) else -1, bigger)


def start(folder, disc):
    import check_split_turns as split
    from script_assets import BAKED, DISC
    if BAKED or not DISC.samefile(disc):
        raise ValueError("not reading the requested disc")
    split.begin(folder)


def measure(disc, weapons, folder, workers):
    import check_split_turns as split
    # Each spawned process binds its own archive, actors and common scripts
    # at import time. Never reuse a live pool across the two products.
    previous = os.environ.get("SRWZ_DISC")
    try:
        os.environ["SRWZ_DISC"] = str(disc)
        with ProcessPoolExecutor(workers, multiprocessing.get_context("spawn"), start, (folder, disc)) as pool:
            return {n: c for n, _, c in pool.map(split.curves, [(n, True) for n in sorted(weapons)]) if c}
    finally:
        if previous is None:
            del os.environ["SRWZ_DISC"]
        else:
            os.environ["SRWZ_DISC"] = previous


def main():
    import check_split_turns as split
    from script_assets import ARCHIVES, BAKED, DISC, EDITION, members
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prior", type=Path, required=True)
    p.add_argument("--csv", type=Path, required=True)
    p.add_argument("--workers", type=int, choices=range(1, 9), default=2)
    p.add_argument("--pair", nargs=2, type=int, action="append", default=[], help="also check this ordered TWP pair")
    p.add_argument("--only", action="store_true", help="only the specified pairs")
    args = p.parse_args()
    if BAKED or not os.getenv("SRWZ_DISC"):
        p.error("set SRWZ_DISC to a finished disc and unset SRWZ_BAKED")
    if args.only and not args.pair:
        p.error("--only requires a pair")
    serial = {"sp": "SLPS_259.20", "original": "SLPS_258.87", "best": "SLPS_732.70"}[EDITION]
    for path in (DISC, args.prior):
        if serial not in members(path):
            p.error(f"expected {EDITION} disc at {path}")
    presets = set() if args.only else set(split.pairs())
    extras = set(map(tuple, args.pair))
    pairs = presets | extras
    weapons = {n for pair in pairs for n in pair}
    if not all(0 <= n < ARCHIVES["TWP"] for n in weapons):
        p.error("TWP number out of range")
    with TemporaryDirectory() as folder:
        for name in ("wide_bake", "wide_keys"):
            split.compiled(folder, name)
        new = measure(DISC, weapons, folder, args.workers)
        if any(n not in new for pair in extras for n in pair):
            p.error("extra pair does not have two eligible split attacks")
        tops = {n: max(int(a.max()) for values in c.values() for a in values) for n, c in new.items()}
        legal = {(a, b) for a, b in pairs if a in new and b in new}
        watch = {(a, b) for a, b in legal if tops[a] + tops[b] > split.NODES}
        previous = {n for pair in watch for n in pair}
        old = measure(args.prior, previous, folder, args.workers) if previous else {}
        if old.keys() != previous:
            raise ValueError(f"no previous split attack for {sorted(previous - old.keys())}")
    squads = {t: eligible for t, _, eligible in split.TARGETS}
    bad, over = set(), set()
    routes = fresh = higher = 0
    with args.csv.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow("a b preset target lives survives shot_a shot_b old_peak peak over new_over first_new higher".split())
        for a, b in sorted(watch):
            for row in compare(new[a], new[b], old[a], old[b], squads, split.DELAY, split.NODES):
                writer.writerow((a, b, int((a, b) in presets), *row))
                over.add((a, b))
                routes += 1
                fresh += row[-3]
                higher += row[-1]
                if row[-1]:
                    bad.add((a, b))
    print(EDITION, len(presets), "stage pairs,", len(pairs - presets), "extra,", len(legal), "eligible,",
          len(watch), "near capacity,", len(over), "over,", routes, "routes,", fresh, "new over-limit clocks,",
          higher, "over-limit clocks higher than before,", len(bad), "worse pairs", sorted(bad))
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
