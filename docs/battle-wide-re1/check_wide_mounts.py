"""Check a baked disc for large targets that linger between exit and re-entry.

    SRWZ_DISC=... python3 check_wide_mounts.py --workers 2 --csv out.csv

scan_wide_units detects a unit popping into or out of the *4:3* frame.
It deliberately ignores a mount whose tip remains inside that frame.
Here, play the camera with a broad target (the 331 model in SP), find a
long stop past the wide edge between two moves and compare the composed
frame with and without the target. Report only marks still visible through
other actors and effects. A hit is a candidate for review, not permission
to alter every close-up. This pass tests ordinary weapon cameras. The
--tri-only pass checks the three common stages separately, including
positions within the weapon motion after an actor has returned.
--reviewed checks every clock of known target holds, including short
ones and exits that do not return before the cut.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory
import time

import numpy as np

import scan_wide_units as units
from bake_wide_pieces import Baker
from script_assets import ARCHIVES
from wide_player import HALF169, Library, Sequence, TRIPLE, instances, shot, tops
from wide_tracks import WIDE

STEP, LENGTH, SWAY = 4, 32, 12
FIELDS = ("file", "bank", "sequence", "mount", "first", "last", "x", "samples", "edge", "centre")


def parked(series):
    """A stationary interval, allowing shake but not a long pan or a cut."""
    inside = [t for t, x, *_ in series if abs(x) < 320]
    if len(inside) < 2:
        return
    for away, batch in groupby(series, key=lambda row: abs(row[1]) > HALF169):
        if not away:
            continue
        part = list(batch)
        if len(part) < LENGTH // STEP:
            continue
        middle = np.median([r[1] for r in part])
        runs = []
        for row in part:
            if abs(row[1] - middle) >= SWAY:
                continue
            if not runs or row[0] - runs[-1][-1][0] != STEP:
                runs.append([])
            runs[-1].append(row)
        hold = max(runs, key=len, default=[])
        if len(hold) >= LENGTH // STEP and inside[0] < hold[0][0] and inside[-1] > hold[-1][0]:
            yield hold


def contribution(frame, root):
    """Pixels in the two wings and in the centre of the wide frame.

    A ship's nose can be two scanlines high for the entire hold. The
    coarse unit grid would miss it even at its finer sampling rate.
    """
    mine = set(units.units(frame)[root])
    keep = sum(1 << i for i in range(len(frame)) if i not in mine)
    if not 0 < keep < 1 << 64:
        raise ValueError("target mask must leave its parent in the scene")
    saved = units.ONLY.value
    try:
        units.ONLY.value = 0
        full = shot(units.B.sc, frame, 1).clip(0, 255)
        units.ONLY.value = keep
        other = shot(units.B.sc, frame, 1).clip(0, 255)
    finally:
        units.ONLY.value = saved
    diff = np.abs(full - other).max(2) > 8
    wing = diff.shape[1] // 8
    centre = int(diff[:, wing:-wing].sum())
    return int(diff.sum()) - centre, centre


def find(n, data=None, target=units.TARGETS[1]):
    """Call scan_wide_units.start first. Track numbers here are baked numbers."""
    lib = units.library(n, target, data)
    if not lib:
        return
    for top in tops(lib):
        seen = defaultdict(list)
        for t, frame, view in units.B.play(lib, top):
            if t % STEP:
                continue
            for root in units.units(frame):
                actor = frame[root]
                if actor[5]["bank"] != 1 or actor[2] != 0:
                    continue
                x = units.node(frame, root)[4] * view[0]
                seen[actor[3]].append((t, x, frame, root, view))
        for track, series in seen.items():
            for part in parked(series):
                probes = []
                for _, _, frame, root, pose in part[1:-1:2]:
                    units.B.look(pose)
                    probes.append(contribution(frame, root))
                hits = [(edge, centre) for edge, centre in probes if edge >= 12]
                if len(hits) >= 3 and len(hits) * 2 >= len(probes):
                    yield (n, *top, track, part[0][0], part[-1][0], round(part[0][1]),
                           len(hits), max(e for e, _ in hits), max(c for _, c in hits))


def shifted_attacks(player, stage, data):
    """A TRI shot in the centre must no longer inherit a sizeable
    translation from an earlier exit. Inspect the baked commands and the
    final world transform, independently of the unit displacement table.
    """
    player.sc.c.clear_seqs()
    lib = Library(player.sc, [(data, [(TRIPLE, 0, len(data))])])
    matrix = np.zeros(6, np.float32)
    for index in range(len(lib.res[TRIPLE][0].table) - 1):
        seq = lib.seq(TRIPLE, index)
        for track in seq["live"]:
            if seq["kinds"][track] not in (128, 129):
                continue
            keys = Sequence(player.sc.c, seq).sample(track)
            if not (keys["b"] & WIDE).any():
                continue
            active, last, first = None, None, None
            cmds = dict(seq["cmds"][track])
            wrong = []
            for clock, sprite in enumerate(keys):
                for q in cmds.get(clock, []):
                    if q[0] in (0, 1):
                        last = q[2]
                    if q[0] in (0, 1, 2, 3):
                        active = None if q[0] == 3 else last
                        first = clock
                if active != 3 or clock - first < 8 or not int(sprite["b"]) & WIDE:
                    continue
                if max(abs(int(sprite["cx"])), abs(int(sprite["cy"]))) < 12:
                    continue
                frame = [(seq["handle"], clock, -1, 0)]
                player.sc.c.node_matrix(*instances(frame), 1.0, 0, track, matrix.ctypes.data)
                if abs(matrix[4]) < 320 and abs(matrix[5]) < 112:
                    wrong.append(clock)
            if wrong:
                yield stage, index, track, wrong[0], wrong[-1], len(wrong)


def reviewed_holds():
    from wide_cases import of_this_edition
    from wide_mount_holds import held
    return of_this_edition(lambda edition: held(edition, "model"))


def actor_tracks(arc, n, data, j):
    """Map by ordinal amongst actors only. Baking may insert other parts."""
    from script_assets import resource, tracks
    for bank, lo, hi in arc.resources(n, data):
        if bank == 2:
            table = resource(data, lo, hi).table
            first, last = table[j:j + 2]
            return [(i + int(bool(data[first + 1])), data[pos + 1])
                    for i, pos, _ in tracks(data, first, last) if i >= 0 and data[pos + 1] in (128, 129)]
    raise ValueError(f"missing TWP {n} camera bank")


def check_holds(n, holds, target, data=None):
    """Inspect every clock in a reviewed hold. Ignore the entrance and return.
    Resolve the actor on the finished disc independently of the push table.
    """
    from script_assets import Archive, JP
    arc = Archive("TWP", JP)
    base = arc.read(n, own=True)
    if data is None:
        data = units.archive("TWP").read(n, own=True)
    lib = units.library(n, target, data)
    problems = []
    total = 0
    for j in sorted({h.sequence for h in holds}):
        before, after = (actor_tracks(arc, n, d, j) for d in (base, data))
        if [a[1] for a in before] != [a[1] for a in after]:
            raise ValueError(f"changed TWP {n}/{j} actors")
        numbers = {a[0]: b[0] for a, b in zip(before, after)}
        selected = [h for h in holds if h.sequence == j]
        for h in selected:
            if h.end >= lib.seq(2, j)["length"] or h.actor not in numbers:
                raise ValueError(f"changed TWP {n} shot for {h}")
        missing = {(numbers[h.actor], t) for h in selected for t in range(h.first, h.through + 1)}
        for t, frame, view in units.B.play(lib, (2, j)):
            if not missing:
                break
            for root in units.units(frame):
                node = frame[root]
                key = node[3], t
                if node[2] != 0 or node[5]["bank"] != 1 or key not in missing:
                    continue
                missing.remove(key)
                total += 1
                units.B.look(view)
                edge, centre = contribution(frame, root)
                if edge or centre:
                    problems.append((n, j, target, t, node[3], edge, centre))
        if missing:
            raise ValueError(f"missing target at TWP {n}/{j}, track and clock {min(missing)}")
    return total, problems


def check_reviewed():
    from script_assets import sp_numbers
    # Large drill-bearing target from the battle fixture and the broadest ship.
    targets = [next(n for (name, n), (sp, _) in sp_numbers().items() if name == "TRB" and sp == ref)
               for ref in (180, 331)]
    count, problems = 0, []
    units.start(units.attackers())
    for (_, n), holds in reviewed_holds().items():
        for target in targets:
            sampled, rows = check_holds(n, holds, target)
            count += sampled
            problems.extend(rows)
    print(count, "reviewed target clocks,", len(problems), "still visible")
    for row in problems[:20]:
        print("TWP, shot, target, clock, actor, edge, centre:", *row)
    return bool(problems)



def tri_only():
    with TemporaryDirectory() as folder:
        player = Baker(folder)
        results = [row for stage, data in enumerate(player.stages, 2)
                   for row in shifted_attacks(player, stage, data)]
    for row in results:
        print("TRICMN stage, sequence, mount, first, last, clocks:", *row)
    print(len(player.stages), "TRI stages,", len(results), "attacks displaced inside the original frame")
    return bool(results)


def one(n):
    return list(find(n))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--only", type=int, nargs="+")
    p.add_argument("--workers", type=int, choices=range(1, 9), default=1)
    p.add_argument("--csv", type=Path)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--tri-only", action="store_true")
    mode.add_argument("--reviewed", action="store_true")
    args = p.parse_args()
    if args.reviewed:
        if args.only or args.csv:
            p.error("--reviewed uses the entire list of reviewed target holds")
        raise SystemExit(int(check_reviewed()))
    if args.tri_only:
        if args.only or args.csv:
            p.error("--tri-only checks the common stages and takes no TWP list or CSV")
        raise SystemExit(int(tri_only()))
    if not args.csv:
        p.error("supply --csv, --reviewed or --tri-only")
    jobs = args.only or range(1, ARCHIVES["TWP"])
    start, count = time.monotonic(), 0
    with ProcessPoolExecutor(args.workers, initializer=units.start, initargs=(units.attackers(),)) as pool, \
            args.csv.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(FIELDS)
        for done, rows in enumerate(pool.map(one, jobs), 1):
            writer.writerows(rows)
            count += len(rows)
            if rows or done % 50 == 0 or done == len(jobs):
                f.flush()
                print(done, "of", len(jobs), "files,", count, "holds,", round(time.monotonic() - start), "s",
                      flush=True)


if __name__ == "__main__":
    main()
