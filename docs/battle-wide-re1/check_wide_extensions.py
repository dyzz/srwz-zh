"""Look for repeated bends, blocks of colour and streaks on a finished 16:9 disc.

    SRWZ_DISC=disc.iso python check_wide_extensions.py --csv extensions.csv
        [--only TWP:312 TCI:61] [--images DIR] [--fills] [--held]

Use the projected pieces, not the script's member number, hand-written
bake rules, or extension tables. Then recompose the frame without each
piece. An occluded rectangle or a continuous colour is not a fault.
This is a survey. Review the neighbouring poses before changing any art.
--fills also collects small backing plates, hiding all sides together.
--held checks single-column and single-row clamps that reappear beyond
an occluder. This costs a pair of margin renders per exposed piece.
Coordinates are inclusive, on the 640 by 224 projection. For 'hold-x',
'hold-y' and 'hold-xy' only pixels in the two margins are counted.
"""
import argparse
from collections import Counter
import csv
import ctypes as ct
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from check_wide_reference import Replay
from script_assets import ARCHIVES, DISC, Archive, require
from wide_player import BG, instances, shot

FIELDS = ("archive member camera clock bank sequence at parent track kind copies "
          "dx dy pixels x0 y0 x1 y1 rows contrast").split()


def slab(picture, changed, right):
    """Look for a high step up to an exposed area of nearly uniform colour.

    Mirror a left margin so both face out to the right. Require the step to
    be close to the old border for many rows. This excludes a fade carried
    across from the centre, even if removing it reveals a different colour.
    """
    if not right:
        picture, changed = picture[:, ::-1], changed[:, ::-1]
    mask = changed[:, 524:]
    if mask.sum() < 1400:
        return
    y = np.flatnonzero(mask.any(axis=1))
    x = mask[y].argmax(axis=1) + 524
    valid = (x > 524) & (x <= 596)
    x, y = x[valid], y[valid]
    if len(y) < 32:
        return
    # Sample inside the edge to avoid the anti-aliased boundary texel.
    inside = picture[y, x + 3].astype("i2")
    jump = np.abs(inside - picture[y, x - 4]).max(axis=1)
    flat = np.abs(inside - picture[y, x + 18]).max(axis=1) <= 6
    sharp = (jump >= 32) & flat & changed[y, x + 18]
    if sharp.sum() < 32:
        return
    step = inside[sharp]
    stable = np.abs(step - np.median(step, axis=0)).max(axis=1) <= 8
    if stable.sum() >= 32:
        return int(stable.sum()), int(np.median(jump[sharp][stable]))


def detached(changed):
    """Mask of a margin, oriented with the old border at column zero.

    A clamped stripe may be completely hidden behind the subject at the
    old border, but return further out. Require several *same-row* gaps.
    A single continuous background held out to the rim is normal.
    """
    if changed.sum() < 40:
        return False
    spans = changed.sum(1)
    return np.count_nonzero((spans >= 6) & ~changed[:, :5].any(1)) >= 3


class Extensions(Replay):
    code = "wide_extensions"

    def __init__(self, tmp, disc):
        super().__init__(tmp, disc)
        self.c = self.sc.c
        p, i = ct.c_void_p, ct.c_int
        self.c.extension_candidates.argtypes = [p, i, p, i]
        self.c.edge_without.argtypes = [p, i, i, i, p, p]
        self.c.small_fills.argtypes = self.c.held_edges.argtypes = [p, i, p, i]
        self.c.without_fill.argtypes = [p, i, i, i, p, p]
        self.c.edge_columns.argtypes = [p, i, i, i, i, i, p, p]
        self.buffer = np.empty((4096, 10), "<f4")
        self.groups = np.empty((4096, 5), "<f4")
        self.blank = np.empty((224, 640, 3), "<f4")
        self.front = np.empty_like(self.blank)
        self.bg = (ct.c_float * 3)(*BG)

    def fills(self, frame, at):
        size = self.c.small_fills(*at, self.groups.ctypes.data, len(self.groups))
        require(size >= 0, "too many solid extensions")
        if not size:
            return
        picture = shot(self.sc, frame, 1).clip(0, 255).astype("u1")
        counts = Counter((j, parent) for j, parent, *_ in self.groups[:size].astype(int).tolist())
        for j, parent, k, *_ in self.groups[:size].astype(int).tolist():
            copies = counts.pop((j, parent), 0)
            if not copies:
                continue
            require(self.c.without_fill(*at, j, parent, self.bg, self.blank.ctypes.data) >= 0,
                    "cannot hide a backing plate")
            delta = np.abs(self.blank.clip(0, 255) - picture).max(2)
            changed = delta >= 24
            if changed[:, :80].sum() + changed[:, 560:].sum() < 48:
                continue
            y, x = np.nonzero(changed)
            seq = frame[j][5]
            step = slab(picture, changed, x.mean() > 320)
            yield (seq["bank"], seq["index"], int(frame[j][1]), parent, k,
                   "fill-step" if step else "fill", copies, 0, 0,
                   len(x), x.min(), y.min(), x.max(), y.max(),
                   int(changed.any(1).sum()), int(delta.max())), picture

    def columns(self, at, j, k, x, out):
        require(self.c.edge_columns(*at, j, k, x, x + 79, self.bg, out.ctypes.data) >= 0,
                "cannot compose the margin")
        return out[:, x:x + 80]

    def holds(self, frame, at):
        size = self.c.held_edges(*at, self.groups.ctypes.data, len(self.groups))
        require(size >= 0, "too many clamps")
        pictures = {}
        for j, parent, k, axes, sides in self.groups[:size].astype(int).tolist():
            seq = frame[j][5]
            for bit, start in ((1, 0), (2, 560)):
                if not sides & bit:
                    continue
                if start not in pictures:
                    pictures[start] = self.columns(at, -1, -1, start, self.front).clip(0, 255).astype("u1")
                alt = self.columns(at, j, k, start, self.blank)
                delta = np.abs(alt.clip(0, 255) - pictures[start]).max(2)
                changed = delta >= 24
                if not detached(changed if start else changed[:, ::-1]):
                    continue
                y, x = np.nonzero(changed)
                kind = ("", "hold-x", "hold-y", "hold-xy")[axes]
                yield (seq["bank"], seq["index"], int(frame[j][1]), parent, k, kind, 1, 0, 0,
                       len(x), start + x.min(), y.min(), start + x.max(), y.max(),
                       int(changed.any(1).sum()), int(delta.max())), None

    def check(self, frame, *, fills=False, held=False):
        at = instances(frame)
        if fills:
            yield from self.fills(frame, at)
        if held:
            yield from self.holds(frame, at)
        size = self.c.extension_candidates(*at, self.buffer.ctypes.data, len(self.buffer))
        require(size >= 0, "too many extensions")
        if not size:
            return
        picture = shot(self.sc, frame, 1).clip(0, 255).astype("u1")
        for q in self.buffer[:size]:
            j, parent, k, copies = map(int, q[:4])
            seq = frame[j][5]
            changed = np.zeros((224, 640), bool)
            contrast = 0
            for track in range(k, k + copies):
                require(self.c.edge_without(*at, j, track, self.bg, self.blank.ctypes.data) >= 0,
                        "cannot draw without the extension")
                delta = np.abs(self.blank.clip(0, 255) - picture).max(2)
                changed |= delta > 4
                contrast = max(contrast, int(delta.max()))
            if not (changed[:, :80].any() or changed[:, 560:].any()):
                continue
            if copies == 1:
                step = slab(picture, changed, q[4] > 0)
                if not step:
                    continue
                rows, contrast = step
            else:
                rows = int(changed.any(axis=1).sum())
            y, x = np.nonzero(changed)
            yield (seq["bank"], seq["index"], int(frame[j][1]), parent, k,
                   "slab" if copies == 1 else "repeat", copies, round(float(q[8]), 2), round(float(q[9]), 2),
                   len(x), x.min(), y.min(), x.max(), y.max(), rows, contrast), picture


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--images", type=Path)
    parser.add_argument("--only", nargs="+", metavar="ARCHIVE:N")
    parser.add_argument("--fills", action="store_true")
    parser.add_argument("--held", action="store_true")
    parser.add_argument("--archive", choices=("TCI", "TWP"))
    args = parser.parse_args()
    files = [(a, n) for a in ("TCI", "TWP") for n in range(ARCHIVES[a])
             if (not args.archive or a == args.archive) and (not args.only or f"{a}:{n}" in args.only)]
    if args.only and len(files) != len(set(args.only)):
        parser.error("unknown member")
    if args.images:
        from PIL import Image
        args.images.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp, args.csv.open("w") as f:
        player = Extensions(tmp, DISC)
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(FIELDS)
        total = hits = 0
        for i, (ar, n) in enumerate(files, 1):
            for key, clock, frame in player.frames(Archive(ar, DISC), n):
                total += 1
                for record, picture in player.check(frame, fills=args.fills, held=args.held):
                    camera = "/".join(map(str, key))
                    writer.writerow([ar, n, camera, clock, *record])
                    hits += 1
                    if args.images:
                        if picture is None:
                            picture = shot(player.sc, frame, 1).clip(0, 255).astype("u1")
                        name = f"{ar}{n}-{camera.replace('/', '-')}-{clock}-{'-'.join(map(str, record[:6]))}.png"
                        Image.fromarray(picture).save(args.images / name)
            if i % 25 == 0 or i == len(files):
                f.flush()
                print(i, "of", len(files), "files,", total, "poses,", hits, "candidates", flush=True)


if __name__ == "__main__":
    main()
