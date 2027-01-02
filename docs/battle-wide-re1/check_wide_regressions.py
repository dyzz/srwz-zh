"""Check confirmed border faults on the finished disc, including single clocks.

    SRWZ_DISC=disc.iso python check_wide_regressions.py [--only TWP:312 TCI:105]

The surveys check_wide_extensions.py, check_wide_corners.py,
check_wide_masks.py and check_wide_joints.py look for these shapes anywhere. This set of cases is
a pass/fail test. It uses the disc's own numbering, playback, textures and
composited visibility. It does not read the baker's choice of corrections.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import multiprocessing
from pathlib import Path
from tempfile import TemporaryDirectory

from check_wide_corners import scan
from check_wide_joints import Joints
from check_wide_masks import Masks
from script_assets import Archive, DISC, require, sp_numbers
from wide_tracks import compiled, native


# SP source coordinates, edge direction, minimum continuous cut in pixels.
# A rounded shoulder or diagonal stripe can touch a boundary for a few
# pixels at its tangent. The old cuts through those shapes are much longer.
CUTS = {
    34: ((192, 0, 1, 5),),
    35: ((408, 400, 2, 2),),
    37: ((408, 400, 2, 2),),
    39: ((0, 272, 1, 5), (0, 272, 3, 5)),
    41: ((128, 0, 0, 5),),
    44: ((288, 0, 0, 5),),
    46: ((288, 0, 0, 5),),
    53: ((416, 232, 0, 5),),
    55: ((416, 232, 0, 5),),
    59: ((0, 0, 3, 5),),
    62: ((0, 304, 3, 5),),
    65: ((328, 304, 0, 5),),
    82: ((0, 320, 0, 5),),
    83: ((0, 224, 0, 5), (0, 224, 1, 5)),
    85: ((264, 376, 0, 5),),
    94: ((0, 0, 3, 5), (0, 234, 3, 8)),
    134: ((288, 0, 0, 5),),
    157: ((272, 280, 1, 5),),
    162: ((424, 448, 1, 8), (424, 448, 3, 5)),
}
FADES = {104: (1, range(16, 20)), 105: (0, range(38, 51))}
MASKS = {("TCI", 104): {((7, j), t) for j in (0, 1) for t in (5, 6)}}
# At least the central pose of every reviewed cut must still be reachable.
POSE = {34: 21, 35: 28, 37: 28, 39: 31, 41: 36, 44: 12, 46: 12, 53: 5, 55: 5,
        59: 52, 62: 12, 65: 39, 82: 18, 83: 10, 85: 29, 94: 40, 134: 23, 157: 18, 162: 9}


def cut_fault(sp, row):
    key, t, _, _, _, _, u, v, _, _, kind, side, length, _, x, y = row
    if sp in FADES:
        camera, clocks = FADES[sp]
        return (key == (7, camera) and t in clocks and kind == "fade" and side == 0
                and x >= 550 and y >= 195)
    if kind != ("corner" if sp in (35, 37) else "edge"):
        return False
    return any((u, v, side) == (a, b, end) and length >= needed
               for a, b, end, needed in CUTS.get(sp, ()))


def shots(cameras, *clocks):
    return {((2, j), t) for j in cameras for t in clocks}


# Match root clocks, not a child's local clock. A shared child can be
# offscreen in one view and have a few pixels visible in a second view.
EXPOSURES = {
    ("TWP", 312): shots((2, 3, 7, 8, 12, 13), 107, 108),
    ("TWP", 499): shots((6, 13), 310),
    ("TWP", 889): shots((5,), 140) | shots((2, 5), 242),
    ("TWP", 894): shots((5, 6, 7), 140) | shots((2, 5), 242) | shots((3, 6), 162) | shots((4, 7), 220),
    ("TWP", 919): shots((0, 4, 8), 206, 207),
    ("TWP", 1198): shots(range(3, 12), 59) | shots(range(3, 6), 195)
                   | shots(range(6, 9), 172) | shots(range(9, 12), 253),
    ("TWP", 1230): shots((0,), 183),
}
for number, clocks in {30: (6, 8, 9, 10), 39: (2, 31), 61: range(39, 42), 66: (11, 43, 57),
                       72: (19, 20, 21, 39, 46), 79: (*range(8, 36), 47, 48), 116: (46,)}.items():
    EXPOSURES["TCI", number] = {((7, 0), t) for t in clocks}


def extension_fault(archive, sp, clock, record):
    bank, sequence, at, _, _, kind, _, _, _, pixels, x0, y0, x1, _, _, _ = record
    solid = kind in ("fill", "fill-step")
    if archive == "TWP":
        if sp == 312:
            return kind == "repeat" and bank == 3 and sequence in (4, 5)
        if sp == 499:
            return solid and bank == 2 and x0 < 80 and pixels >= 1000
        if sp == 919:
            return solid and (bank, sequence) == (3, 6) and at in (161, 162)
        if sp == 1230:
            return solid and bank == 2 and x1 >= 560
        return solid and bank == 3 and pixels >= 400
    if sp == 30:
        return (solid or kind == "hold-x") and x0 >= 550 and y0 < 100
    if sp == 39:
        return solid and ((clock == 2 and x0 >= 560) or (clock == 31 and x1 < 80))
    if sp == 72:
        return solid and ((clock <= 21 and x0 >= 550 and y0 < 120) or (clock > 21 and x1 < 80 and pixels >= 400))
    if sp == 79:
        return kind == "hold-x" and x0 >= 560
    return kind == "slab"


# Camera, representative clock(s) that must play. Inspect BOTH fields of
# every clock in the camera. Do not key the gate to track numbers, which
# change when a strip is packed in a different number of rectangles.
JOINTS = {
    ("TCI", sp): {(7, 0): times} for sp, times in {
        19: (30,), 31: (8, 14), 32: (18, 22, 37), 39: (31, 46, 58), 50: (19, 52),
        64: (44, 51), 65: (41, 48, 52), 66: (45, 57), 83: (8,), 94: (35,),
        105: (35, 43, 45, 47, 51, 52, 57), 110: (30,), 122: (11, 14),
        148: (38, 39, 47), 155: (19,), 162: (9, 10, 11, 13, 40, 43, 45), 163: (19,), 165: (19,),
        166: (19,), 170: (23,),
    }.items()
}
JOINTS["TCI", 2] = {(7, j): (8, 13, 58) for j in (1, 2)}
JOINTS.update({
    ("TWP", 80): {(2, 9): (41, 42, 56)},
    ("TWP", 124): {(2, 0): (37, 49)},
    ("TWP", 252): {(2, 3): (52, 55)},
    ("TWP", 482): {(2, j): (54,) for j in (7, 10, 13, 15, 16, 17, 18)},
    ("TWP", 524): {(2, 3): (28, 59)},
    ("TWP", 537): {(2, j): (226,) for j in (1, 2, 3)},
    ("TWP", 659): {
        (2, 0): (123, 139, 259, 274, 330),
        (2, 1): (49, 53, 60, 561, 632, 716, 754, 870, 881, 907),
        (2, 2): (54, 60),
        (2, 3): (54, 60),
    },
})
for number in (570, 573, 576):
    JOINTS["TWP", number] = {(2, 12): (28, 56, 61)}
for number in (1089, 1115):
    intro = (938,) if number == 1089 else (0,)
    JOINTS["TWP", number] = {(2, j): intro if j < 3 else (14, 176, 215, 233) for j in range(15)}


def joint_fault(ar, sp, t, x, contrast):
    # Keep the lower visibility thresholds used to confirm these effects.
    minimum = {537: 12, 659: 16, 1089: 16, 1115: 16}.get(sp, 24) if ar == "TWP" else 24
    if contrast < minimum:
        return False
    # On 105 the two layers below the badge separate during the shake.
    # The dialogue plate is translucent. Check all the way down to y=223.
    if (ar, sp) == ("TCI", 105):
        return x >= 560 and 30 <= t <= 58
    if (ar, sp) == ("TCI", 162):
        return x >= 530
    return True


def begin(folder):
    global player, joints
    native(folder)
    player = Masks(folder, DISC)
    joints = Joints(folder, DISC)


def check(job):
    ar, number, sp = job
    source, failures, observed = Archive(ar, DISC), [], set()
    if ar == "TCI" and (sp in CUTS or sp in FADES):
        player.start(ar)
        for row, _ in scan(player, *source.file(number, True), joins=sp in FADES, observed=observed):
            if cut_fault(sp, row):
                key, t, _, _, _, k, _, _, _, _, kind, _, length, contrast, x, y = row
                failures.append((key, t, kind, k, length, contrast, x, y))
        if sp in CUTS:
            require(((7, 0), POSE[sp]) in observed, f"{ar} {number}: missing cut-in pose")
        else:
            j, clocks = FADES[sp]
            require(all(((7, j), t) in observed for t in clocks), f"{ar} {number}: missing fade")
    plates = EXPOSURES.get((ar, sp), set())
    mattes = MASKS.get((ar, sp), set())
    windows = plates | mattes
    if windows:
        seen = set()
        for key, t, frame in player.frames(source, number):
            if (key, t) not in windows:
                continue
            seen.add((key, t))
            if (key, t) in mattes:
                for side, first, _, width, pixels, contrast in player.openings(frame, all_sides=True):
                    x = 640 - width if side == "right" else 0
                    failures.append((key, t, "mask-gap", -1, pixels, contrast, x, first))
            if (key, t) not in plates:
                continue
            for record, _ in player.check(frame, fills=True, held=ar == "TCI" and sp in (30, 79)):
                if extension_fault(ar, sp, t, record):
                    failures.append((key, t, record[5], record[4], record[9], record[-1], record[10], record[11]))
        require(seen == windows, f"{ar} {number}: missing clocks {sorted(windows - seen)}")
        observed.update(seen)
    cameras = JOINTS.get((ar, sp))
    if cameras:
        seen = set()
        for key, t, frame in joints.frames(source, number):
            if key not in cameras:
                continue
            seen.add((key, t))
            for overlap in (False, True):
                for _, _, _, _, first, second, x, y, contrast, *_, phase in joints.check(frame, overlaps=overlap):
                    if not joint_fault(ar, sp, t, x, contrast):
                        continue
                    kind = "overlap" if overlap else "gap"
                    failures.append((key, t, f"{kind}-field-{phase}", f"{first}/{second}", 1, contrast, x, y))
        required = {(k, t) for k, times in cameras.items() for t in times}
        require(required <= seen, f"{ar} {number}: missing joint poses {sorted(required - seen)}")
        observed.update(seen)
    return job, len(observed), failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", nargs="+", metavar="ARCHIVE:N")
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=1)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    wanted = set(EXPOSURES) | set(MASKS) | set(JOINTS) | {("TCI", sp) for sp in CUTS.keys() | FADES.keys()}
    jobs = sorted((ar, n, sp) for (ar, n), (sp, _) in sp_numbers().items() if (ar, sp) in wanted)
    require({(ar, sp) for ar, _, sp in jobs} == wanted, "incomplete mapping of reviewed cases")
    if args.only:
        jobs = [job for job in jobs if f"{job[0]}:{job[1]}" in args.only]
        if len(jobs) != len(set(args.only)):
            parser.error("member outside the reviewed cases on this edition")
    rows, poses = [], 0
    with TemporaryDirectory() as folder:
        for name in ("wide_extensions", "wide_joints", "wide_keys"):
            compiled(folder, name)
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), begin, (folder,)) as pool:
            for (ar, n, sp), count, faults in pool.map(check, jobs):
                poses += count
                if faults:
                    print(ar, n, len(faults), "visible faults, first", faults[0], flush=True)
                for key, t, *record in faults:
                    rows.append((ar, n, sp, "/".join(map(str, key)), t, *record))
    if args.csv:
        with args.csv.open("w") as f:
            out = csv.writer(f, lineterminator="\n")
            out.writerow("archive member sp camera clock kind track length_or_pixels contrast x y".split())
            out.writerows(rows)
    print(len(jobs), "files,", poses, "distinct poses,", len(rows), "visible faults")
    raise SystemExit(int(bool(rows)))


if __name__ == "__main__":
    main()
