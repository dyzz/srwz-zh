"""Compare matching unblended ARMSX2 fields for new dark or bright specks.

    python check_wide_fields.py pairs.csv --csv specks.csv [--lines runs.csv] [--strict]

The input header must include archive, member, camera, clock, phase,
reference and candidate. Paths are relative to the list. Align the frames
by the actual script trace and field phase before comparing. An interlaced
screenshot with two different fields or blended lines is unsuitable.
This check is independent of the script renderer and its choice of quads.
Use the contrast score to review candidates. The signed residuals compare
each pixel with its immediate neighbours. A restored ridge can trigger the
opposite sign over four pixels while its immediate residual drops to zero.
Keep those candidates for review too. This is not an inpainting mask.

--lines also looks for a one-row or one-column change between two similar
tones. Unlike an isolated dot, a flat run of five or more pixels can pass
through the whole four-pixel neighbourhood without any contrast at its
centre. The run report uses inclusive endpoints in field coordinates.
"""
import argparse
from contextlib import ExitStack
import csv
from pathlib import Path

import numpy as np
from PIL import Image

LABELS = "archive member camera clock phase".split()
INPUT = LABELS + ["reference", "candidate"]
RESULT = INPUT + "change kind x y contrast previous current previous_residual current_residual".split()
LINES = INPUT + "change kind x y x_end y_end length contrast".split()


def field(path):
    with Image.open(path) as im:
        if im.size not in ((640, 224), (640, 448)):
            raise ValueError(f"{path}: expected a native 640 by 224 field")
        rgb = np.asarray(im.convert("RGB"))
    if len(rgb) == 448:
        if not np.array_equal(rgb[0::2], rgb[1::2]):
            raise ValueError(f"{path}: expected repeated scanlines, disable deinterlacing")
        rgb = rgb[::2]
    return rgb


def contrast(luma, x, y):
    """Minimum contrast on the four sides of a short horizontal or vertical run.

    A pinhole can touch the last row or column. Require a neighbour on
    every side which exists. At an exact corner use the inward diagonal
    for the third direction.
    """
    h, w = luma.shape
    dark = np.full(len(x), 256, dtype=np.int16)
    light = dark.copy()
    count = np.zeros(len(x), dtype=np.int16)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        inside = (0 <= x+dx) & (x+dx < w) & (0 <= y+dy) & (y+dy < h)
        count += inside
        near = [luma[(y+step*dy).clip(0, h-1), (x+step*dx).clip(0, w-1)] for step in range(1, 5)]
        dark = np.minimum(dark, np.where(inside, np.maximum.reduce(near) - luma[y, x], 256))
        light = np.minimum(light, np.where(inside, luma[y, x] - np.minimum.reduce(near), 256))
    corner = (count == 2) & (h > 1) & (w > 1)
    if corner.any():
        xx, yy = x[corner], y[corner]
        inward = luma[np.where(yy, yy-1, 1), np.where(xx, xx-1, 1)] - luma[yy, xx]
        dark[corner] = np.minimum(dark[corner], inward)
        light[corner] = np.minimum(light[corner], -inward)
        count[corner] += 1
    return np.where(count >= 3, dark, 0), np.where(count >= 3, light, 0)


def residual(luma, x, y):
    h, w = luma.shape
    neighbours = [int(luma[v, u]) for u, v in ((x-1, y), (x+1, y), (x, y-1), (x, y+1))
                  if 0 <= u < w and 0 <= v < h]
    neighbours.sort()
    i = len(neighbours) // 2
    return int(luma[y, x]) - (neighbours[i] + neighbours[-i-1]) // 2


def specks(before, after, minimum=24):
    """Report both directions. Merely changing the colour of a line is common."""
    if before.shape != after.shape:
        raise ValueError("different field dimensions")
    a, b = (im.astype(np.int16).sum(axis=2, dtype=np.int16) // 3 for im in (before, after))
    y, x = np.nonzero(np.abs(a - b) >= minimum)
    if not len(x):
        return
    left, right = contrast(a, x, y), contrast(b, x, y)
    for change, old, new, delta in (("new", left, right, b-a), ("gone", right, left, a-b)):
        for sign, kind, prior, now in zip((-1, 1), ("dark", "light"), old, new):
            hit = (now >= minimum) & (now - prior.clip(0) >= minimum) & (sign * delta[y, x] >= minimum)
            for i in np.flatnonzero(hit):
                u, v = int(x[i]), int(y[i])
                yield change, kind, u, v, now[i], a[v, u], b[v, u], residual(a, u, v), residual(b, u, v)


def runs(before, after, minimum=16, length=5):
    """Find thin straight streaks, including ones touched by the frame edge.

    Require two close neighbours across the line, a local contrast change
    and a change of the sample itself. A shadow translating across the
    screen or a solid rectangle should not count as a dark seam.
    """
    if before.shape != after.shape:
        raise ValueError("different field dimensions")
    a, b = (im.astype(np.int16).sum(axis=2, dtype=np.int16) // 3 for im in (before, after))
    for vertical in (False, True):
        old, new = (a.T, b.T) if vertical else (a, b)
        if old.shape[0] < 3 or old.shape[1] < length:
            continue
        delta = new[1:-1] - old[1:-1]
        if not (np.abs(delta) >= minimum).any():
            continue
        for direction, change in ((1, "new"), (-1, "gone")):
            ref, sample = (old, new) if direction == 1 else (new, old)
            flat = np.abs(sample[:-2] - sample[2:]) <= minimum
            for sign, kind in ((-1, "dark"), (1, "light")):
                def ridge(v):
                    return np.minimum(sign * (v[1:-1] - v[:-2]), sign * (v[1:-1] - v[2:]))
                score = ridge(sample)
                mask = flat & (sign * direction * delta >= minimum) & (score - ridge(ref).clip(0) >= minimum)
                for row in np.flatnonzero(mask.sum(axis=1) >= length):
                    edges = np.flatnonzero(np.diff(mask[row], prepend=False, append=False))
                    for x, stop in edges.reshape(-1, 2):
                        if stop - x < length:
                            continue
                        points = (row+1, x, row+1, stop-1) if vertical else (x, row+1, stop-1, row+1)
                        yield change, kind, *points, stop - x, score[row, x:stop].max()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pairs", type=Path)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--lines", type=Path, help="second CSV for thin streaks")
    parser.add_argument("--strict", action="store_true", help="fail on any new candidate")
    args = parser.parse_args()
    paths = [args.pairs, args.csv] + ([args.lines] if args.lines else [])
    if len({p.resolve() for p in paths}) != len(paths):
        parser.error("input and output must differ")
    total = new = gone = added = removed = 0
    with ExitStack() as files:
        f = files.enter_context(args.pairs.open())
        reader = csv.DictReader(f)
        if not reader.fieldnames or not set(INPUT) <= set(reader.fieldnames):
            parser.error(f"missing fields, expected {INPUT}")
        out = files.enter_context(args.csv.open("w"))
        lines = files.enter_context(args.lines.open("w")) if args.lines else None
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(RESULT)
        if lines:
            streaks = csv.writer(lines, lineterminator="\n")
            streaks.writerow(LINES)
        for row in reader:
            if row["phase"] not in ("0", "1") or not all(row[k] for k in INPUT):
                raise ValueError(f"missing label or invalid phase on row {reader.line_num}")
            total += 1
            a, b = (field(args.pairs.parent / row[k]) for k in ("reference", "candidate"))
            if np.array_equal(a, b):
                continue
            for hit in specks(a, b):
                writer.writerow([*(row[k] for k in INPUT), *hit])
                new += hit[0] == "new"
                gone += hit[0] == "gone"
            if lines:
                for hit in runs(a, b):
                    streaks.writerow([*(row[k] for k in INPUT), *hit])
                    added += hit[0] == "new"
                    removed += hit[0] == "gone"
    if not total:
        parser.error("no field pairs")
    print(total, "field pairs,", new, "new and", gone, "removed candidate pixels")
    if args.lines:
        print(added, "new and", removed, "removed candidate runs")
    if args.strict and (new or added):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
