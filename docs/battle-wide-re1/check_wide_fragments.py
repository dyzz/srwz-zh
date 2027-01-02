"""Check the margins while an actor is parked between two visible moves.

    SRWZ_DISC=... python3 check_wide_fragments.py
    SRWZ_DISC=... python3 check_wide_fragments.py --survey --csv review.csv

The normal check tests every script clock in the reviewed windows for
parts with painted bounds up to 43 by 72 at 640 by 448. It
deliberately uses positions and not track numbers. Baking can renumber
even a child track when an earlier picture acquires a wide copy.

The exploratory survey samples alternate poses for small parts, then
redraws with and without each candidate. It is a source of leads. A
moving projectile or a visible part of a bigger object is often correct.
Check actor bodies, shadows and the timing of dialogue in the player.
"""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import multiprocessing
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from typing import NamedTuple

from check_wide_endpoints import Endpoints
from script_assets import ARCHIVES, BAKED, DISC, EDITION, JP, sp_numbers
from wide_player import archive, instances, tops
from wide_tracks import compiled, native


class Window(NamedTuple):
    camera: int
    first: int
    last: int
    left: int
    right: int
    top: int
    bottom: int

    def meets(self, box):
        x, right, y, bottom = box
        return x < self.right and right > self.left and y < self.bottom and bottom > self.top


# SP source numbers. Shots in other editions use these checks only when
# the disc index maps them to the same source.
CLEAR = {
    # The whole pose waits below the right rim, entering from above at
    # 42. Check the painted bounds even if the layer has a large quad.
    535: tuple(Window(j, 35, 41, 560, 640, 245, 368) for j in (9, 10, 11)),
    **{n: tuple(Window(j, 17, 20, 560, 640, 0, 100) for j in (1, 2, 3))
       for n in (797, 801, 805)},
    # Double Harken must stay completely outside until its flight at 281.
    943: (Window(13, 278, 280, 0, 80, 0, 368),),
    # Only the tips of two layers remain after this departure.
    995: (Window(11, 90, 97, 560, 640, 0, 368),),
    # The engine clears the rim at 166, returns for one clock at
    # 167, then stays outside until the shot ends.
    472: (Window(2, 166, 170, 0, 80, 0, 368),),
    489: (Window(1, 166, 170, 0, 80, 0, 368),),
    1117: tuple(Window(j, 14, 136, 585, 640, 211, 282) for j in range(3)),
    **{n: (Window(0, 181, 270, 0, 16, 116, 166),
           Window(2, 130, 160, 0, 48, 0, 18),
           # At 150..157 the craft crosses the left edge on its way in.
           Window(3, 158, 390, 0, 40, 40, 192)) for n in (1126, 1139)},
}


def reviewed():
    wanted = {}
    for (name, n), (sp, kind) in sp_numbers().items():
        if name != "TWP" or sp not in CLEAR:
            continue
        # Mainline 479 is a separate script. Its corresponding weapon
        # in SP and the two mainline versions have the same late flash.
        if kind == "same" or (n, sp) == (479, 489):
            wanted[n] = CLEAR[sp]
    return wanted


def glints(n):
    """Last two scanlines of the spark exiting the left edge after
    clock 300. The same stroke is present on source track 34 and
    track 46 after the camera has been split. Check each once.
    """
    sp, mode = sp_numbers()["TWP", n]
    if mode != "same" or sp not in (1126, 1139):
        return set()
    return {(301, 0, 29, 121, 122, 23), (302, 8, 13, 123, 124, 5)}


class Fragments(Endpoints):
    def check(self, n, data=None, windows=None):
        twp = archive("TWP")
        data = twp.read(n) if data is None else data
        self.start("TWP")
        self.c.check_start()
        blocks = list(twp.resources(n, data))
        if not blocks:
            if windows:
                raise ValueError(f"TWP {n} missing reviewed pictures")
            return 0, []
        lib = self.library(data, blocks)
        sampled, rows = 0, []
        # Two sparks from the burst pass through the first window for
        # exactly one clock. Match each at most once, including its area.
        sparks = {(7, 32, 109, 125, 11), (0, 23, 129, 167, 55)}
        fading = glints(n)
        pending = {w: set(range(w.first, w.last + 1)) for w in windows or ()}
        for bank, j in tops(lib):
            if bank != 2:
                continue
            spans = [w for w in pending if w.camera == j]
            if windows is not None and not spans:
                continue
            stream = self.timeline(lib).play(lib.seq(2, j))
            if windows is None:
                count, found = self.survey(j, stream)
                sampled += count
                rows.extend(found)
                continue
            for clock, frame in stream:
                active = [w for w in spans if w.first <= clock <= w.last]
                if not active:
                    continue
                for w in active:
                    pending[w].discard(clock)
                sampled += 1
                # Transparent borders can make a large quad paint only
                # a few pixels. Reserve the fast quad test for the survey.
                for _, b, seq, tr, _, _, x, right, y, bottom, cells in self.visible(frame):
                    if right - x > 43 or bottom - y > 72:
                        continue
                    if any(w.meets((x, right, y, bottom)) for w in active):
                        signature = x, right, y, bottom, cells
                        if (j, clock, b, seq) == (0, 246, 2, 0) and signature in sparks:
                            sparks.remove(signature)
                            continue
                        if ((j, b, seq) == (3, 2, 3) and tr in (34, 46)
                                and (clock, *signature) in fading):
                            fading.remove((clock, *signature))
                            continue
                        rows.append((j, clock, clock, clock, b, seq, tr, *signature))
        for window, missing in pending.items():
            if missing:
                raise ValueError(f"TWP {n} missing clock {min(missing)} of {window}")
        return sampled, rows

    def survey(self, j, stream):
        tracks = defaultdict(list)
        samples, rows = 0, []
        for i, (clock, frame) in enumerate(stream):
            if i % 2:
                continue
            samples += 1
            count = self.c.small_pictures(*instances(frame), 6, self.hits.ctypes.data, len(self.hits))
            if not 0 <= count < len(self.hits):
                raise OverflowError("short buffer for small pictures")
            for inst, tr, _, _, l, r, x, right, y, bottom, _ in self.hits[:count].tolist():
                if frame[inst][5]["bank"] < 2 or bool(l) == bool(r):
                    continue
                rows_for_track = tracks[self.identity(frame, inst, tr)]
                rows_for_track.append((clock, inst, tr, l + r, x, right, y, bottom, frame))
        for items in tracks.values():
            for part in runs(items):
                # A larger pose or one end can still be visible when the
                # middle is covered by another moving picture.
                for item in (part[len(part) // 2], max(part, key=lambda v: v[3]), part[0], part[-1]):
                    t, inst, tr, _, x, right, y, bottom, frame = item
                    cells = self.c.fine_seen(*instances(frame), inst, tr)
                    if cells > 4:
                        seq = frame[inst][5]
                        rows.append((j, part[0][0], part[-1][0], t, seq["bank"], seq["index"], tr,
                                     x, right, y, bottom, cells))
                        break
        return samples, rows


def runs(items):
    """Split at gaps and abrupt jumps. Exclude short, fast crossings."""
    start = 0
    for i in range(1, len(items) + 1):
        if i < len(items):
            a, b = items[i - 1:i + 1]
            if (b[0] - a[0] <= 5 and
                    max(abs(b[k] + b[k + 1] - a[k] - a[k + 1]) for k in (4, 6)) <= 19):
                continue
        part, start = items[start:i], i
        if len(part) < 4:
            continue
        if len(part) < 6 and any(max(z[k] for z in part) - min(z[k] for z in part) > 38
                                 for k in range(4, 8)):
            continue
        yield part


def begin(folder):
    global checker
    native(folder)
    checker = Fragments(folder)


def work(job):
    n, windows = job
    return n, *checker.check(n, windows=windows)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", type=int, nargs="+")
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=2)
    parser.add_argument("--survey", action="store_true")
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    if DISC == JP and not BAKED:
        parser.error("set SRWZ_DISC or SRWZ_BAKED")
    table = reviewed()
    files = range(ARCHIVES["TWP"]) if args.survey else sorted(table)
    if args.only:
        if set(args.only) - set(files):
            parser.error("unknown or unreviewed TWP, use --survey for other shots")
        files = sorted(set(args.only))
    if not files:
        parser.error("no reviewed members on this edition")
    total, found = 0, []
    with TemporaryDirectory() as folder:
        for name in ("wide_check", "wide_keys"):
            compiled(folder, name)
        jobs = ((n, None if args.survey else table[n]) for n in files)
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), begin, (folder,)) as pool:
            for n, count, rows in pool.map(work, jobs):
                total += count
                found.extend((n, *row) for row in rows)
    if args.csv:
        with args.csv.open("w") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow("file camera first last clock bank sequence track left right top bottom cells".split())
            writer.writerows(found)
    if not args.survey:
        for row in found[:12]:
            print("unexpected fragment", *row)
    print(f"{EDITION} {len(files)} files, {total} samples, {len(found)} "
          + ("candidates" if args.survey else "unexpected parts"))
    return int(not args.survey and bool(found))


if __name__ == "__main__":
    sys.exit(main())
