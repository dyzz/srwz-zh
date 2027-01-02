"""Find pinholes caused by GS rounding at the joins of 16:9 pieces.

    SRWZ_DISC=disc.iso python check_wide_joints.py --csv joints.csv [--only TCI:105]
    SRWZ_DISC=new.iso python check_wide_joints.py --reference old.iso --both --minimum 24 --csv delta.csv

Test every field even if RGB matches the previous bake. Look for integer
pixel centres that lie between two edges that coincided before truncating
the vertices. Report in 640 x 224 coordinates on both field grids
(phase 1 samples half a line below phase 0). Estimate the colour change
by compositing that sample with and without both strips over black and
grey. Record the largest channel change and the two colours over black.
Check the candidates against unblended field captures. Texture filtering
and other layers can affect the actual colour. --overlaps reports the
opposite winding, where both strips can draw. The under_* columns then
estimate a second pass of the edge colour instead of an omitted pass.

With --reference, compare each field to the same camera, tick and occurrence
in a disc of the same edition. Report new locations, increased contrast,
additional layers at a sample and reversed channel signs. Keep gaps and double draws separate. No track numbers
need to match across discs. --minimum is a reporting threshold, and --strict
turns any reported candidate into a nonzero exit status.

--roundoff reports only additional samples sensitive to a small error in
the projected endpoints of a sloped edge. It probes 1/1024 pixel before
horizontal scaling. Verify these candidates against field captures.
"""
import argparse
from contextlib import ExitStack
import csv
import ctypes as ct
from itertools import zip_longest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from check_wide_reference import Replay, changed
from script_assets import ARCHIVES, DISC, Archive, require
from wide_player import instances

FIELDS = ("archive member camera pose clock bank sequence at instance first second x y "
          "contrast r g b under_r under_g under_b phase").split()


class Joints(Replay):
    code = "wide_joints"

    def __init__(self, tmp, disc):
        super().__init__(tmp, disc)
        self.sc.c.frame_joints.argtypes = [ct.c_void_p, ct.c_int, ct.c_void_p, ct.c_int, ct.c_int, ct.c_int]
        self.buffer = np.empty((16384, 13), "<i4")

    def check(self, frame, *, overlaps=False, roundoff=False):
        size = self.sc.c.frame_joints(*instances(frame), self.buffer.ctypes.data, len(self.buffer),
                                      int(overlaps), int(roundoff))
        require(size >= 0, "too many joints in one pose")
        for row in self.buffer[:size]:
            inst = row[0]
            seq = frame[inst][5]
            yield seq["bank"], seq["index"], frame[inst][1], *row


def covered(values, baseline, assigned):
    """Match one more edge at the same pixel. Each old edge may be used once.

    A faint edge can fit more than one old edge. In that case a later,
    brighter one may have to move the first match to another slot.
    """
    def fits(a, b):
        return a[0] <= b[0] and all(x == 0 or (x > 0 and y >= x) or (x < 0 and y <= x)
                                    for x, y in zip(a[1:], b[1:]))

    queue = [(None, values)]
    links = {}
    for parent, sample in queue:
        for slot, limit in enumerate(baseline):
            if slot in links or not fits(sample, limit):
                continue
            links[slot] = (parent, sample)
            if slot in assigned:
                queue.append((slot, assigned[slot]))
                continue
            while slot is not None:
                assigned[slot] = links[slot][1]
                slot = links[slot][0]
            return True
    return False


def regressions(previous, current, minimum):
    """Compare one field pair of a single pose and a single winding.

    A new cut can renumber every following track. Use the actual screen
    sample, including the field phase. There may be several edges there.
    """
    def sample(row):
        x, y, contrast, red, green, blue, r, g, b, phase = row[6:]
        return (x, y, phase), (contrast, red - r, green - g, blue - b)

    seen, used = {}, {}
    for row in previous:
        key, values = sample(row)
        seen.setdefault(key, []).append(values)
    for row in current:
        key, values = sample(row)
        if values[0] < minimum:
            continue
        if key not in seen or not covered(values, seen[key], used.setdefault(key, {})):
            yield row


def paired(frames, reference, label):
    if reference is None:
        for key, clock, frame in frames:
            yield key, clock, frame, None
        return
    for a, b in zip_longest(frames, reference):
        require(a is not None and b is not None and a[:2] == b[:2],
                f"{label}: camera or clock mismatch against reference")
        yield (*a, b[2])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", choices=("TCI", "TWP"))
    parser.add_argument("--only", nargs="+", metavar="ARCHIVE:N")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--overlaps", action="store_true", help="survey double draws instead of gaps")
    modes.add_argument("--both", action="store_true", help="survey both, with an extra kind column")
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--roundoff", action="store_true", help="only additional candidates near truncation boundaries")
    parser.add_argument("--minimum", type=int, default=0, help="smallest reported contrast, inclusive")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--csv", type=Path, required=True)
    args = parser.parse_args()
    if args.csv.resolve() in {f.resolve() for f in (DISC, args.reference) if f is not None}:
        parser.error("the output cannot be an input disc")
    if not 0 <= args.minimum <= 255:
        parser.error("expected --minimum between 0 and 255")
    files = [(a, n) for a in ("TCI", "TWP") for n in range(ARCHIVES[a])
             if (not args.archive or a == args.archive) and (not args.only or f"{a}:{n}" in args.only)]
    if args.only and len(files) != len(set(args.only)):
        parser.error("unknown member")
    with ExitStack() as stack:
        player = Joints(stack.enter_context(TemporaryDirectory()), DISC)
        reference = Joints(stack.enter_context(TemporaryDirectory()), args.reference) if args.reference else None
        names = {ar for ar, _ in files}
        archives = {ar: Archive(ar, DISC) for ar in names}
        if reference:
            bases = {ar: Archive(ar, args.reference) for ar in names}
            # A new common resource or a different depth table can affect
            # members whose own packed bytes have stayed the same.
            if player.common == reference.common and player.stages == reference.stages and player.kept == reference.kept:
                selected = {ar: {n for a, n in files if a == ar} for ar in names}
                files = [(ar, n) for ar in sorted(names) for n in changed(bases[ar], archives[ar], selected[ar])]
        log = stack.enter_context(args.csv.open("w"))
        writer = csv.writer(log, lineterminator="\n")
        writer.writerow(FIELDS + (["kind"] if args.both else []))
        total = hits = 0
        for i, (ar, n) in enumerate(files, 1):
            original = reference.frames(bases[ar], n) if reference else None
            for pose, (key, clock, frame, old) in enumerate(paired(player.frames(archives[ar], n), original, f"{ar} {n}")):
                total += 1
                for overlaps in ((False, True) if args.both else (args.overlaps,)):
                    last = reference.check(old, overlaps=overlaps, roundoff=args.roundoff) if reference else ()
                    current = player.check(frame, overlaps=overlaps, roundoff=args.roundoff)
                    records = regressions(last, current, args.minimum)
                    suffix = ["overlap" if overlaps else "gap"] if args.both else []
                    for record in records:
                        writer.writerow([ar, n, "/".join(map(str, key)), pose, clock, *record, *suffix])
                        hits += 1
            if i % 25 == 0 or i == len(files):
                log.flush()
                print(i, "of", len(files), "files,", total, "poses,", hits, "candidates", flush=True)
        if not files:
            print("no changed members")
        if args.strict and hits:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
