"""Compare two finished discs at every script tick, including the margins.

    SRWZ_DISC=candidate.iso python check_wide_reference.py reference.iso --csv changes.csv

Use a reviewed disc as the reference to catch a regression even if a normal
drawing near it already passes the geometric checks. Switching references
also lets us review an intentional change. Reports changes, not verdicts on
the art. The battle script renderer omits external actors, dialogue and terrain.
Use check_wide_discs.py for those checks. SRWZ_EDITION applies to both discs.
--quads FILE also compares the projected outlines of 16:9-only pieces in
both margins, before texture sampling and occlusion. A changed outline can
alter a few interpolated texels on the GS even if these pictures agree.
--standard replays the original 4:3 camera on both discs instead. Use it
to verify that a widescreen correction left the ordinary drawing alone.
"""
import argparse
from collections import Counter
from contextlib import ExitStack
import csv
import ctypes as ct
from itertools import zip_longest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from script_assets import ARCHIVES, DISC, Archive, fills_kept, require
from wide_player import Player, instances, shot, tops

FIELDS = ("archive", "member", "camera", "first", "last", "ticks", "peak", "pixels",
          "x0", "x1", "y0", "y1", "left", "middle", "right")
QUADS = ("archive", "member", "camera", "clock", "pose", "pixels", "disc", "copies",
         "x0", "y0", "x1", "y1", "x2", "y2", "x3", "y3")


def changed(a, b, selected=None):
    """Compare the physical members first. Padding or repacking alone does not count."""
    with a.disc.open("rb") as left, b.disc.open("rb") as right:
        for n in range(ARCHIVES[a.name]):
            if selected is not None and n not in selected:
                continue
            def raw(f, lib):
                f.seek(lib.base + lib.offsets[n])
                return f.read(lib.offsets[n + 1] - lib.offsets[n])
            if raw(left, a) != raw(right, b) and a.read(n, True) != b.read(n, True):
                yield n


class Replay(Player):
    code = "wide_check"

    def __init__(self, tmp, disc):
        # Each library has mutable state in C. Load two separate shared objects
        # so the second disc never replaces the first one's textures or keys.
        self.sc = self.scanner(tmp)
        common = Archive("TRICMN", disc)
        self.common = common.file(1, True)
        self.stages = [common.read(i, True) for i in (2, 3, 4)]
        self.kept = fills_kept(disc)
        self.limits = (ct.c_int * 4).in_dll(self.sc.c, "play_keeps")
        self.depths(self.kept)
        self.sc.c.frame_uses_fill.argtypes = [ct.c_void_p, ct.c_int]

    def depths(self, kept):
        require(len(kept) <= len(self.limits), "more HUD depths than the player supports")
        self.limits[:] = [*kept, *([0] * (len(self.limits) - len(kept)))]

    def frames(self, archive, n):
        self.start(archive.name)
        lib = self.library(*archive.file(n, True))
        for key in tops(lib, self.cutin):
            for t, frame in self.timeline(lib).play(lib.seq(*key)):
                yield key, t, frame
        for key, frames in self.triples(lib):
            for t, frame in frames:
                yield key, t, frame


def difference(a, b, threshold):
    """Pixel counts for the whole frame and each region, with inclusive bounds."""
    if np.array_equal(a, b):
        return None
    mask = np.any(np.abs(np.subtract(a, b, dtype=np.int16)) > threshold, axis=2)
    y, x = np.nonzero(mask)
    if not len(x):
        return None
    return (len(x), x.min(), x.max(), y.min(), y.max(), int((x < 80).sum()),
            int(((x >= 80) & (x < 560)).sum()), int((x >= 560).sum()))


def spans(samples):
    """Consecutive changed poses in playback order. A parent clock may repeat."""
    start = end = peak = None
    for key, t, delta in samples:
        if start is not None and (not delta or key != camera or t not in (end, end + 1)):
            yield camera, start, end, count, peak, *largest
            start = None
        if delta:
            if start is None:
                camera, start, count, peak, largest = key, t, 0, t, delta
            count += 1
            end = t
            if delta[0] > largest[0]:
                peak, largest = t, delta
    if start is not None:
        yield camera, start, end, count, peak, *largest


def outlines(records):
    """Multiset of projected quads intersecting a margin, in 640 by 224.

    A track split can renumber every subsequent sprite. Compare the actual
    corners, at 1/16 pixel, independent of track numbers and drawing order.
    Keep duplicate quads. Their overlapping opacity can be significant.
    """
    points = records[records[:, 10] == 0, :8].reshape(-1, 4, 2)
    screen = np.rint(points * (12, 16) + (5120, 1792)) / 16
    result = Counter()
    for quad in screen:
        x, y = quad.min(0)
        right, bottom = quad.max(0)
        if x < 640 and right > 0 and y < 224 and bottom > 0 and (x < 80 or right > 560):
            result[tuple(quad.ravel())] += 1
    return result


def projection(player, frame, buf):
    size = player.sc.c.shot_corners(*instances(frame), 1., buf.ctypes.data, len(buf))
    require(0 <= size < len(buf), "too many projected sprites")
    return outlines(buf[:size])


def samples(players, archives, n, threshold, quads=None, *, standard=False):
    streams = [p.frames(a, n) for p, a in zip(players, archives)]
    buf = np.empty((4096, 11), "<f4") if quads is not None else None
    camera, pose = None, 0
    for a, b in zip_longest(*streams):
        require(a and b and a[:2] == b[:2], f"{archives[0].name}:{n} camera or clock mismatch")
        view = (0, 320, 640) if standard else (1,)
        rgb = [shot(p.sc, f[2], *view).clip(0, 255).astype("u1") for p, f in zip(players, (a, b))]
        delta = difference(*rgb, threshold)
        if quads is not None:
            if camera != a[0]:
                camera, pose = a[0], 0
            old, new = [projection(p, f[2], buf) for p, f in zip(players, (a, b))]
            for label, changed_quads in (("reference", old - new), ("candidate", new - old)):
                for corners, count in sorted(changed_quads.items()):
                    quads.writerow((archives[0].name, n, "/".join(map(str, camera)), a[1], pose,
                                    delta[0] if delta else 0, label, count, *corners))
            pose += 1
        yield a[0], a[1], delta


def fill_samples(player, other, archive, n, threshold):
    """Identical bytes including shared resources. Test every pose but only
    rasterize when a solid fill could be drawn at two different widths."""
    relevant = sorted(set(player.kept) ^ set(other))
    player.depths(relevant)
    try:
        for key, clock, frame in player.frames(archive, n):
            delta = None
            if player.sc.c.frame_uses_fill(*instances(frame)):
                rgb = []
                for kept in (player.kept, other):
                    player.depths(kept)
                    rgb.append(shot(player.sc, frame, 1).clip(0, 255).astype("u1"))
                player.depths(relevant)
                delta = difference(*rgb, threshold)
            yield key, clock, delta
    finally:
        player.depths(player.kept)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--only", nargs="+", metavar="ARCHIVE:N")
    parser.add_argument("--csv", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--quads", type=Path, help="also report changed border quads, including hidden ones")
    mode.add_argument("--standard", action="store_true", help="compare the two original 4:3 views")
    parser.add_argument("--threshold", type=int, choices=range(256), metavar="0-255", default=0)
    args = parser.parse_args()
    paths = [p.resolve() for p in (args.reference, DISC, args.csv, args.quads) if p is not None]
    if any(p in paths[:i] for i, p in enumerate(paths) if i >= 2):
        parser.error("keep the two reports separate from one another and from the input discs")
    selection = {"TWP": set(), "TCI": set()}
    for spec in args.only or []:
        name, _, value = spec.partition(":")
        if name not in selection or not value.isdecimal() or int(value) >= ARCHIVES[name]:
            parser.error(f"unknown member {spec}")
        selection[name].add(int(value))
    discs = args.reference, DISC
    with TemporaryDirectory() as a, TemporaryDirectory() as b, args.csv.open("w") as f, ExitStack() as stack:
        quads = None
        if args.quads:
            quads = csv.writer(stack.enter_context(args.quads.open("w")), lineterminator="\n")
            quads.writerow(QUADS)
        players = [Replay(tmp, disc) for tmp, disc in zip((a, b), discs)]
        common = [Archive("TRICMN", disc) for disc in discs]
        shared = list(changed(*common))
        if shared:
            print("TRICMN changed", shared)
        depths = set() if args.standard else set(players[0].kept) ^ set(players[1].kept)
        if depths:
            print("different fill depths", players[0].kept, players[1].kept)
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(FIELDS)
        members = runs = 0
        for name, selected in selection.items():
            if args.only and not selected:
                continue
            archives = [Archive(name, disc) for disc in discs]
            all_members = sorted(selected) if args.only else range(ARCHIVES[name])
            differing = (set(all_members) if shared and name == "TWP" else
                         set(changed(*archives, selected if args.only else None)))
            for n in all_members if depths else sorted(differing):
                before = runs
                if n not in differing and len(depths) <= 4:
                    stream = fill_samples(players[0], players[1].kept, archives[0], n, args.threshold)
                else:
                    stream = samples(players, archives, n, args.threshold, quads, standard=args.standard)
                for camera, *row in spans(stream):
                    writer.writerow((name, n, "/".join(map(str, camera)), *row))
                    runs += 1
                f.flush()
                members += 1
                print(name, n, runs - before, "changed intervals", flush=True)
        print(members, "replayed,", runs, "changed intervals")
        return int(bool(runs))


if __name__ == "__main__":
    raise SystemExit(main())
