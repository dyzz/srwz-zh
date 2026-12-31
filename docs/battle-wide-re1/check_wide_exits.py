"""Find a drawing that stops just after it leaves the 4:3 picture.

    SRWZ_DISC=... python3 check_wide_exits.py [--only 1252] [--csv checks.csv]

The last pose can be held while the game changes shots. The length of
this extra wait is not in the animation. Look for the start of the stop
in script time, even if it precedes the cut by only a few clocks. Only
count a layer that still contributes to the composed wide picture above
the dialogue. The clock and extent of a reviewed effect are pinned in
wide-exits.csv. --survey also prints single intervals and repeated parent
clocks for visual review. The caller supplies a baked library or a disc.
"""
import argparse
from collections import defaultdict, deque
from concurrent.futures import ProcessPoolExecutor
import csv
import ctypes as ct
from functools import lru_cache
import multiprocessing
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

from scan_wide_waits import LONE
from script_assets import ARCHIVES, BAKED, DISC, EDITION, JP, sp_number
from wide_player import HALF169, Player, archive, instances, tops
from wide_tracks import compiled, native

FIELDS = "sp sequence side first last parts cells left right top bottom travel".split()
REVIEW = Path(__file__).with_name("wide-exits.csv")
# Close enough for subpixel drift. Travel in the outgoing direction must
# be large compared to the allowed jitter, even on a single track.
JITTER, TRAVEL = 1.25, 24
SAMPLES = (1, 2, 4, 8, 12, 16)


def stop(box, at, sign, previous):
    """First still sample and distance outwards. previous(i) is the box
    for the same instance path, sequence and track, or None if absent."""
    left, right, top, bottom = box
    if bottom - top > 221 or right - left > 505:
        return
    first = at
    while first:
        other = previous(first - 1)
        if other is None or any(abs(x - y) >= JITTER for x, y in zip(box, other)):
            break
        first -= 1
    if first == at:
        return
    shift = back = 0
    for distance in SAMPLES:
        if first < distance:
            break
        earlier = previous(first - distance)
        if earlier is not None:
            position = sign * (earlier[0] + earlier[1]) / 2
            distance = sign * (left + right) / 2 - position
            shift = max(shift, distance)
            # Separate sprites can trade places during the exit. A layer
            # comes back from outside 16:9 and stops beyond 4:3 even
            # though the original body has already left the frame.
            if position > HALF169:
                back = max(back, -distance)
    if shift >= TRAVEL:
        return first, round(shift)
    if back >= TRAVEL:
        return first, -round(back)


def report(first, last, parts, cells):
    """Ignore a lone duplicated endpoint. Two poses of an assembled
    figure can still be significant at the cut."""
    return last - first >= 2 or (last > first and parts >= 3 and cells >= 24)


def reviewed(path=REVIEW):
    with path.open() as f:
        out = {}
        for item in csv.DictReader(f):
            key = tuple(item[k] if k == "side" else int(item[k]) for k in FIELDS)
            if key in out or not item["why"].strip():
                raise ValueError(f"check the reviewed exit {key}")
            out[key] = item["why"]
        return out


class Exits(Player):
    code = "wide_check"

    def __init__(self, folder):
        super().__init__(folder)
        self.c = self.sc.c
        p, i = ct.c_void_p, ct.c_int
        self.c.lone_pictures.argtypes = [p, i, i, p, i]
        self.c.lone_seen.argtypes = [p, i, i, i]
        self.hits = np.empty(2048, LONE)
        self.corners = np.empty((2048, 11), "<f4")

    @staticmethod
    def identity(frame, inst, track):
        # A path can outlive a change of child sequence. A texture bank
        # can also differ from the bank of the sequence drawing it.
        return tuple(frame[inst][4]), frame[inst][5]["handle"], track

    def boxes(self, frame):
        buf = self.corners
        n = self.c.shot_corners(*instances(frame), 1., buf.ctypes.data, len(buf))
        if n >= len(buf):
            raise OverflowError("short buffer for projected corners")
        found = {}
        for v in buf[:n].tolist():
            x, y = v[:8:2], v[1:8:2]
            found[self.identity(frame, int(v[8]), int(v[9]))] = min(x), max(x), min(y), max(y)
        return found

    def end(self, frames, survey=False):
        if len(frames) < 3:
            return
        last = len(frames) - 1
        final, frame = frames[last]
        size = self.c.lone_pictures(*instances(frame), 2, self.hits.ctypes.data, len(self.hits))
        if size >= len(self.hits):
            raise OverflowError("short buffer for margin drawings")

        @lru_cache(None)
        def boxes(i):
            return self.boxes(frames[i][1])

        sides = defaultdict(list)
        for inst, track, _, _, left, right, x0, x1, y0, y1, _ in self.hits[:size].tolist():
            if frame[inst][5]["bank"] <= 1 or (left and right):
                continue
            sign = 1 if right else -1
            key = self.identity(frame, inst, track)
            if key not in boxes(last):
                continue
            motion = stop(boxes(last)[key], last, sign, lambda i: boxes(i).get(key))
            if motion is None:
                continue
            cells = self.c.lone_seen(*instances(frame), inst, track)
            if cells >= 2:
                at, travel = motion
                sides[sign].append((frames[at][0], cells, x0, x1, y0, y1, travel))
        for sign, items in sides.items():
            clocks, counts, left, right, top, bottom, travel = zip(*items)
            common = min(clocks), final, len(items), sum(counts)
            if survey or report(*common):
                yield ("left" if sign < 0 else "right", *common,
                       min(left), max(right), min(top), max(bottom), max(travel, key=abs))

    def check(self, n, data=None, survey=False):
        twp = archive("TWP")
        if data is None:
            data = twp.read(n)
        blocks = list(twp.resources(n, data))
        if not blocks:
            return []
        self.start("TWP")
        self.c.check_start()
        lib = self.library(data, blocks)
        found = []
        for key in tops(lib):
            if key[0] == 2:
                tail = deque(self.timeline(lib).play(lib.seq(*key)), maxlen=32)
                found.extend((sp_number("TWP", n), key[1], *r) for r in self.end(list(tail), survey))
        return found


def begin(folder):
    global checker
    native(folder)
    checker = Exits(folder)


def work(task):
    n, survey = task
    return n, checker.check(n, survey=survey)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="+", type=int)
    parser.add_argument("--survey", action="store_true")
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=2)
    args = parser.parse_args()
    if DISC == JP and not BAKED:
        parser.error("set SRWZ_DISC or SRWZ_BAKED")
    files = sorted(set(args.only)) if args.only else range(ARCHIVES["TWP"])
    known = reviewed()
    rows = []
    with TemporaryDirectory() as folder:
        for name in ("wide_check", "wide_keys"):
            compiled(folder, name)
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), begin, (folder,)) as pool:
            for n, found in pool.map(work, ((n, args.survey) for n in files), chunksize=5):
                rows.extend((n, *r, known.get(r, "")) for r in found)
    if args.csv:
        with args.csv.open("w") as f:
            csv.writer(f, lineterminator="\n").writerows([["member", *FIELDS, "why"], *rows])
    new = [row for row in rows if not row[-1]]
    for row in new:
        print("exit", *row[:-1])
    print(f"{EDITION} {len(files)} weapons, {len(new)} to review, {len(rows) - len(new)} reviewed effects")
    return bool(new)


if __name__ == "__main__":
    sys.exit(main())
