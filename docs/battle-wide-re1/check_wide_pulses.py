"""Survey both rims for a small object visible in exactly one rendered pose.

    SRWZ_DISC=disc.iso python check_wide_pulses.py --csv pulses.csv [--only TWP:535]

This is independent of track numbers, hold tables and the art verdicts.
Report a short, isolated edge that returns to its previous background on
the next frame. A flying spark or the edge of an explosion can legitimately
do this. Use the neighbouring poses and the corresponding move to review it.
"""
import argparse
from collections import deque
from concurrent.futures import ProcessPoolExecutor
import csv
import multiprocessing
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from check_wide_reference import Replay
from script_assets import ARCHIVES, DISC, Archive
from wide_player import shot
from wide_tracks import compiled, native


def distance(a, b):
    return np.max(np.abs(np.subtract(a, b, dtype=np.int16)), axis=2)


def isolated(a, b, c):
    """The outer edge is at column 0. Coordinates are inclusive, at 640x224."""
    # Try the outer three columns first. Short-circuit long runs of the same
    # background before testing the width, height and surrounding picture.
    edge = b[:, :3]
    if np.array_equal(edge, a[:, :3]) or np.array_equal(edge, c[:, :3]):
        return
    near = (distance(a[:, :3], edge) > 24) & (distance(c[:, :3], edge) > 24)
    near &= distance(a[:, :3], c[:, :3]) <= 12
    if not near.any():
        return
    diff = distance(a, b)
    changed = (diff > 24) | (distance(b, c) > 24)
    along = changed[:, :44].any(1)
    bounds = np.flatnonzero(np.diff(np.pad(along, 1).astype(int)))
    for start, end in zip(bounds[::2], bounds[1::2]):
        if end - start > 36 or not near[start:end].any():
            continue
        band = slice(max(0, start - 2), end + 2)
        if changed[band, 44:].any() or distance(a[band], c[band]).max() > 12:
            continue
        y, x = np.where((diff[start:end] > 24) & (distance(b[start:end], c[start:end]) > 24))
        if len(x) < 4 or x.min() > 2:
            continue
        # Expose whether the background is uniform. This separates the
        # cleanest cases without dropping a flash over a stationary texture.
        flat = np.ptp(a[band].astype(int), axis=(0, 1)).max() <= 24
        yield (int(x.min()), int(x.max()), int(y.min() + start), int(y.max() + start),
               len(x), int(diff[start:end].max()), "flat" if flat else "painted")


def scan(stream):
    """Count adjacent poses in play order, including repeated camera clocks."""
    window = deque(maxlen=3)
    last = None
    for key, clock, frame in stream:
        if key != last:
            window.clear()
        last = key
        window.append((clock, frame))
        if len(window) < 3:
            continue
        for side, index in (("left", 0), ("right", 1)):
            for lo, hi, *rest in isolated(*(pic[index] for _, pic in window)):
                x0, x1 = (lo, hi) if not index else (639 - hi, 639 - lo)
                yield ("/".join(map(str, key)), *(t for t, _ in window), side, x0, x1, *rest)


def begin(folder):
    global player
    native(folder)
    player = Replay(folder, DISC)


def work(member):
    name, n = member
    count = 0

    def frames():
        nonlocal count
        for key, clock, frame in player.frames(Archive(name, DISC), n):
            rgb = shot(player.sc, frame, 1)
            bands = np.stack((rgb[:, :80], rgb[:, -1:-81:-1]))
            count += 1
            yield key, clock, bands.clip(0, 255).astype("u1")

    rows = list(scan(frames()))
    return member, count, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=1)
    parser.add_argument("--only", nargs="+", metavar="ARCHIVE:N")
    args = parser.parse_args()
    files = [(name, n) for name in ("TWP", "TCI") for n in range(ARCHIVES[name])
             if not args.only or f"{name}:{n}" in args.only]
    if args.only and len(files) != len(set(args.only)):
        parser.error("unknown member")
    total = found = 0
    with TemporaryDirectory() as tmp, args.csv.open("w") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow("archive member camera previous clock next side x0 x1 y0 y1 pixels contrast background".split())
        for name in ("wide_check", "wide_keys"):
            compiled(tmp, name)
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), begin, (tmp,)) as pool:
            for i, (member, count, rows) in enumerate(pool.map(work, files), 1):
                total += count
                found += len(rows)
                writer.writerows((*member, *row) for row in rows)
                if rows:
                    f.flush()
                if i % 50 == 0 or i == len(files):
                    print(i, "of", len(files), "files,", total, "poses,", found, "candidates", flush=True)


if __name__ == "__main__":
    main()
