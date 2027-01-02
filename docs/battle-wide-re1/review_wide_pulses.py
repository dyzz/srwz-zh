"""Revisit the poses reported by check_wide_pulses.py on two finished discs.

    SRWZ_DISC=new.iso python review_wide_pulses.py old.iso pulses.csv --csv review.csv [--images DIR] [--strict]

The same clock can occur several times. Replay both cameras in order and
require that the candidate is still reproducible. Save only changed examples,
one before / after triplet per distinct pair of local pictures.
--strict checks the changed triplets in the supplied survey against the
review of v0.5.3 and its successor. A new clock, branch, side, visit or
local picture in a member needs another look. Run the survey anew first.
"""
import argparse
from collections import Counter, defaultdict, deque
import csv
from hashlib import sha256
from itertools import zip_longest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from check_wide_pulses import scan
from check_wide_reference import Replay
from script_assets import Archive, DISC, DOC, require, sp_number
from wide_player import shot


def bands(rgb):
    return np.stack((rgb[:, :80], rgb[:, -1:-81:-1]))


def compare(before, after, row):
    """Three edge bands per picture. Keep colour changes and new flashes separate."""
    side, y0, y1 = int(row[4] == "right"), row[7], row[8]
    band = slice(max(0, y0 - 2), y1 + 3)
    a, b = (np.stack([p[side, band] for p in frames]) for frames in (before, after))
    if np.array_equal(a, b):
        return "same", ""
    key = sha256(a.tobytes() + b.tobytes()).hexdigest()[:20]
    # A change behind the effect can alter its absolute colour even when
    # its contribution in both directions is bit-for-bit identical.
    if np.array_equal(np.diff(a.astype(int), axis=0), np.diff(b.astype(int), axis=0)):
        return "background", key
    return "changed", key


def frames(player, lib, camera):
    timeline = player.timeline(lib)
    if len(camera) == 3:
        timeline.member = camera[2]
    return timeline.play(lib.seq(*camera[:2]))


def changes(rows):
    """One signature per member, including multiplicity and camera-relative pose.

    Sort to make it independent of worker and file order. The example digest
    covers all three bands of both discs. Location and timing are separate
    inputs so that an identical flash elsewhere is a new finding.
    """
    groups = defaultdict(list)
    for row in rows:
        if row["status"] == "same":
            continue
        require(row["status"] in ("background", "changed") and row["example"], "invalid pulse comparison")
        fields = ("camera", "previous", "clock", "next", "side", "x0", "x1", "y0", "y1",
                  "pixels", "contrast", "background", "pose", "status", "example")
        groups[row["archive"], int(row["member"])].append(",".join(row[k] for k in fields))
    for (name, n), entries in sorted(groups.items()):
        digest = sha256("\n".join(sorted(entries)).encode("ascii")).hexdigest()
        yield name, n, len(entries), digest


def reviews(path):
    result = {}
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = (row["archive"], int(row["sp"]), int(row["poses"]), row["digest"])
            if (key in result or not row["why"].strip() or key[0] not in ("TCI", "TWP")
                    or key[2] < 1 or len(key[-1]) != 64 or set(key[-1]) - set("0123456789abcdef")):
                raise ValueError(f"invalid pulse review: {key}")
            result[key] = row["why"]
    return result


def unreviewed(rows, known):
    for name, n, count, digest in changes(rows):
        sp = sp_number(name, n)
        if (name, sp, count, digest) not in known:
            yield name, n, sp, count, digest


def revisit(players, libs, camera, wanted):
    """Identify visits by the ordinal in the camera, not just by clock."""
    window = deque(maxlen=3)
    streams = [frames(p, lib, camera) for p, lib in zip(players, libs)]
    for i, pair in enumerate(zip_longest(*streams)):
        a, b = pair
        require(a and b and a[0] == b[0], f"camera {camera} visit {i}: clocks differ")
        window.append(pair)
        clocks = tuple(q[0][0] for q in window)
        if clocks not in wanted:
            continue
        def pictures(j):
            return [shot(players[j].sc, q[j][1], 1).clip(0, 255).astype("u1") for q in window]
        new = pictures(1)
        after = list(map(bands, new))
        hits = list(scan((camera, t, p) for t, p in zip(clocks, after)))
        if not hits:
            continue
        old = pictures(0)
        before = list(map(bands, old))
        for row in hits:
            status, key = compare(before, after, row)
            yield row, i - 1, status, key, old, new


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("pulses", type=Path)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--images", type=Path)
    parser.add_argument("--strict", action="store_true", help="fail on changed triplets outside the reviewed set")
    args = parser.parse_args()
    if args.images:
        args.images.mkdir(parents=True, exist_ok=True)
    pending = defaultdict(lambda: defaultdict(Counter))
    with args.pulses.open() as source:
        reader = csv.reader(source)
        header = next(reader)
        for name, n, camera, *row in reader:
            pending[name, int(n)][camera][tuple(row)] += 1
    discs = args.reference, DISC
    saved, totals = set(), Counter()
    with TemporaryDirectory() as a, TemporaryDirectory() as b, args.csv.open("w") as output:
        players = [Replay(tmp, disc) for tmp, disc in zip((a, b), discs)]
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow([*header, "pose", "status", "example"])
        for (name, n), cameras in pending.items():
            libs = []
            for p, disc in zip(players, discs):
                p.start(name)
                libs.append(p.library(*Archive(name, disc).file(n, True)))
            for label, expected in cameras.items():
                camera = tuple(map(int, label.split("/")))
                wanted = {tuple(map(int, r[:3])) for r in expected}
                found = Counter()
                for row, ordinal, status, key, old, new in revisit(players, libs, camera, wanted):
                    found[tuple(map(str, row[1:]))] += 1
                    totals[status] += 1
                    writer.writerow([name, n, *row, ordinal, status, key])
                    if args.images and key and key not in saved:
                        for suffix, pics in (("old", old), ("new", new)):
                            for pos, pic in enumerate(pics):
                                Image.fromarray(pic).save(args.images / f"{key}-{suffix}-{pos}.png")
                        saved.add(key)
                require(found == expected, f"stale survey: {name}:{n} {label}")
            output.flush()
    print(sum(totals.values()), "pulses", dict(totals), len(saved), "saved examples")
    if args.strict:
        known = reviews(DOC / "reviewed-pulses.csv")
        with args.csv.open() as f:
            new = list(unreviewed(csv.DictReader(f), known))
        for name, n, sp, count, digest in new:
            print(f"{name}:{n} (SP {sp}) {count} changed triplets need review: {digest}")
        print(len(new), "members need review")
        return int(bool(new))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
