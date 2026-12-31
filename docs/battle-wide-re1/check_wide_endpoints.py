"""Check the first and last composed poses of reviewed battle shots.

A script can cut immediately after a moving part crosses the old border.
It can also reuse an earlier drawing in the last field. Neither case needs
a repeated clock. Check both ends even if nothing has stopped moving.
Count actual changes above dialogue at 640 by 448. Even a single
pixel can reveal a missed piece once its neighbors have moved away.

    SRWZ_DISC=... python3 check_wide_endpoints.py [--only 59 469]
    SRWZ_DISC=... python3 check_wide_endpoints.py --survey --csv ends.csv

The ordinary check pins clocks and the few intentionally visible layers.
Survey mode includes all cameras for visual review. It does not assume
that every single-sided layer is a mistake. Check real actor silhouettes
and untextured ground marks separately with the offline battle player.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import multiprocessing
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from check_wide_exits import Exits
from script_assets import ARCHIVES, BAKED, DISC, EDITION, JP, sp_numbers
from wide_player import archive, instances, tops
from wide_tracks import compiled, native

TABLE = Path(__file__).with_name("wide-endpoints.csv")
LAYERS = ("side", "bank", "source", "track", "texture", "added", "left", "right", "top", "bottom", "cells")
HEADER = ("edition", "file", "camera", "edge", "clock", *LAYERS)


def reviewed(path=TABLE):
    """Each row is either an empty edge or a single retained layer."""
    tables = defaultdict(dict)
    with path.open() as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames) != HEADER:
            raise ValueError("unexpected endpoint header")
        for r in reader:
            owner, edge = r["edition"], r["edge"]
            n, j, clock = (int(r[k]) for k in ("file", "camera", "clock"))
            if (owner not in ("sp", "original", "best") or n <= 0 or j < 0
                    or edge not in ("in", "out") or clock < 0 or edge == "in" and clock):
                raise ValueError(f"bad endpoint {r}")
            group = tables[owner, n]
            k = j, edge
            layer = tuple(int(r[a]) for a in LAYERS) if any(r[a] for a in LAYERS) else ()
            if layer and (layer[0] not in (-1, 1) or layer[-1] <= 0):
                raise ValueError(f"bad retained layer {r}")
            prior, layers = group.get(k, (clock, ()))
            if prior != clock or k in group and (not layer or not layers or layer in layers):
                raise ValueError(f"inconsistent endpoint {r}")
            group[k] = (clock, tuple(sorted((*layers, layer))) if layer else ())
    mapped = {}
    for (name, n), (sp, kind) in sp_numbers().items():
        if name == "TWP":
            source = ("sp", sp) if kind == "same" else ("original" if kind == "original" else EDITION, n)
            if source in tables:
                mapped[n] = tables[source]
    return mapped


class Endpoints(Exits):
    def __init__(self, folder):
        super().__init__(folder)
        self.c.fine_pictures.argtypes = self.c.lone_pictures.argtypes
        self.c.small_pictures.argtypes = self.c.lone_pictures.argtypes
        self.c.fine_seen.argtypes = self.c.lone_seen.argtypes

    def visible(self, frame, *, small=False):
        measure = self.c.small_pictures if small else self.c.fine_pictures
        count = measure(*instances(frame), 1, self.hits.ctypes.data, len(self.hits))
        if not 0 <= count < len(self.hits):
            raise OverflowError("short buffer for endpoint layers")
        for inst, track, tex, _, left, right, x0, x1, y0, y1, added in self.hits[:count].tolist():
            part = frame[inst][5]
            if bool(left) == bool(right) or part["bank"] <= 1:
                continue
            cells = self.c.fine_seen(*instances(frame), inst, track)
            if cells > 0:
                yield (1 if right else -1, part["bank"], part["index"], track,
                       tex, added, x0, x1, y0, y1, cells)

    def check(self, n, data=None, wanted=None):
        twp = archive("TWP")
        if data is None:
            data = twp.read(n)
        blocks = list(twp.resources(n, data))
        if not blocks:
            return {}
        self.start("TWP")
        self.c.check_start()
        lib = self.library(data, blocks)
        got = {}
        for bank, j in tops(lib):
            if bank != 2 or wanted is not None and not any((j, edge) in wanted for edge in ("in", "out")):
                continue
            stream = iter(self.timeline(lib).play(lib.seq(bank, j)))
            first = next(stream, None)
            if first is None:
                continue
            last = first
            for last in stream:
                pass
            for edge, (clock, frame) in (("in", first), ("out", last)):
                if wanted is None or (j, edge) in wanted:
                    got[j, edge] = clock, tuple(sorted(self.visible(frame)))
        return got


def differences(expected, actual):
    """A skipped shot is a failure too, including shots expected to be clear."""
    return [(key, expected[key], actual.get(key)) for key in sorted(expected) if expected[key] != actual.get(key)]


def begin(folder):
    global checker
    native(folder)
    checker = Endpoints(folder)


def work(job):
    n, wanted = job
    return n, checker.check(n, wanted=wanted)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", type=int, nargs="+")
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--survey", action="store_true")
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=2)
    args = parser.parse_args()
    if DISC == JP and not BAKED:
        parser.error("set SRWZ_DISC or SRWZ_BAKED")
    table = reviewed()
    files = range(ARCHIVES["TWP"]) if args.survey else sorted(table)
    if args.only:
        if set(args.only) - set(files):
            parser.error("unknown or unreviewed TWP, use --survey for other shots")
        files = sorted(set(args.only))
    rows, errors, count = [], [], 0
    with TemporaryDirectory() as folder:
        for name in ("wide_check", "wide_keys"):
            compiled(folder, name)
        jobs = ((n, None if args.survey else table[n]) for n in files)
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), begin, (folder,)) as pool:
            for n, poses in pool.map(work, jobs, chunksize=3):
                errors.extend((n, *diff) for diff in differences(table.get(n, {}), poses))
                count += len(poses)
                if args.csv:
                    for (j, edge), (clock, layers) in sorted(poses.items()):
                        for layer in layers or [("",) * len(LAYERS)]:
                            rows.append((EDITION, n, j, edge, clock, *layer))
    if args.csv:
        with args.csv.open("w") as f:
            csv.writer(f, lineterminator="\n").writerows([HEADER, *rows])
    for error in errors:
        print("changed endpoint", *error)
    print(f"{EDITION} {len(files)} weapons, {count} endpoints, {len(errors)} changed or missing")
    return bool(errors)


if __name__ == "__main__":
    sys.exit(main())
