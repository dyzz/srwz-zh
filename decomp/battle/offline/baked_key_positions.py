"""Compare the original and baked mounted-unit XY keys on the EE clock.

Check every clock including non-stationary shadows. Division rounds to
nearest in the offline engine. Its subsequent binary32 operations truncate
toward zero, as does the conversion to an integer coordinate. An added
key must preserve that integer, even in a non-drawing part of a track.
No correction lists or host sprite samples enter the calculation.
"""

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
import json
from pathlib import Path
import re

import numpy as np

from baked_review import EDITION, check, digest
from script_assets import ARCHIVES, Archive, resource, tracks, words
from wide_tracks import read_track


@dataclass(frozen=True)
class Track:
    number: int
    index: int
    offset: int
    end: int
    identity: tuple


def cameras(archive, n, data):
    for bank, start, stop in archive.resources(n, data):
        if bank != 2:
            continue
        table = resource(data, start, stop).table
        for j, (p, q) in enumerate(zip(table, table[1:])):
            mounted = []
            for i, pos, end in tracks(data, p, q):
                if i > 0 and data[pos + 1] in (128, 129, 130, 131):
                    owner = data[pos + 1], data[pos + 4], data[pos + 5]
                    mounted.append(Track(i + int(bool(data[p + 1])), i, pos, end, owner))
            yield j, (words(data, p, 1)[0] >> 16, mounted)


def chop(values):
    """Round a vector of exact products or sums toward zero in binary32."""
    nearest = values.astype(np.float32)
    previous = np.nextafter(nearest, np.float32(0))
    return np.where(np.abs(nearest) > np.abs(values), previous, nearest).astype(np.float64)


def curve(times, xy, slide, length):
    """Decode a two-coordinate position for every clock of the track."""
    check(len(times) > 0 and np.all(np.diff(times) > 0) and 0 <= times[0] < length,
          "unexpected mounted key times")
    clock = np.arange(times[0], length)
    left = np.searchsorted(times, clock, side="right") - 1
    right = np.minimum(left + 1, len(times) - 1)
    a, b = times[left], times[right]
    result = xy[left].copy()
    take = (b > a + 1) & slide[left] & (clock > a)
    step = ((clock[take] - a[take]) / (b[take] - a[take])).astype(np.float32)
    start = xy[left[take]].astype(np.float64)
    delta = xy[right[take]].astype(np.float64) - start
    result[take] = np.trunc(chop(start + chop(step[:, None] * delta))).astype(np.int32)
    return result


def positions(data, track, length):
    keys = read_track(data, track.index, track.offset, track.end)
    times, sprites = keys["time"].astype(np.int32), keys["s"]
    xy = np.column_stack((sprites["x"], sprites["y"])).astype(np.int32)
    return int(times[0]), curve(times, xy, (sprites["b"] & 4) != 0, length)


def compare(before, first, after, last, n, totals):
    old, new = (dict(cameras(arc, n, raw)) for arc, raw in ((before, first), (after, last)))
    check(old.keys() == new.keys(), f"{n} camera set changed")
    for scene, (length, prior) in old.items():
        now, current = new[scene]
        check(now == length and len(prior) == len(current), f"{n}/{scene} mounted track count or length")
        for u, v in zip(prior, current, strict=True):
            check(u.identity == v.identity, f"{n}/{scene}/{u.number} mounted participant changed")
            totals["tracks"] += 1
            if first[u.offset+1:u.end] == last[v.offset+1:v.end]:
                continue
            start, a = positions(first, u, length)
            other, b = positions(last, v, length)
            check(start == other, f"{n}/{scene}/{u.number} first mounted clock changed")
            totals["compared"] += 1
            totals["clocks"] += len(a)
            changes = np.flatnonzero(np.any(a != b, axis=1))
            totals["tracks_with_drift"] += int(bool(len(changes)))
            totals["clocks_with_drift"] += len(changes)
            for i in changes:
                yield (scene, u.number, *u.identity, u.offset, v.offset, start + i, *a[i], *b[i])


def preview_members(folder, only=None):
    """Index trial data once so a non-padded common file cannot silently fall back to disc."""
    if folder is None:
        return {}
    included = set(only or ())
    result = {}
    for path in sorted(folder.iterdir()):
        if path.suffix != ".dat" or not path.name.startswith(("TWP", "TRICMN")):
            continue
        match = re.fullmatch(r"(TWP|TRICMN)([0-9]{1,4})", path.stem)
        check(match, f"invalid preview file {path.name}")
        name, number = match.groups()
        n = int(number)
        if included and (name != "TWP" or n not in included):
            continue
        check(n in (range(ARCHIVES["TWP"]) if name == "TWP" else (2, 3, 4)),
              f"unsupported preview member {path.name}")
        check((name, n) not in result, f"ambiguous preview member {name} {n}")
        check(path.is_file() and path.stat().st_size, f"missing preview data {path.name}")
        result[name, n] = path
    check(result, "no preview member found")
    return result


def examine(args):
    files, totals, rows = [], Counter(), []
    previews = preview_members(args.preview, args.only)
    for name, numbers in (("TWP", args.only or range(ARCHIVES["TWP"])),
                          ("TRICMN", [] if args.only else [2, 3, 4])):
        before, after = Archive(name, args.base), Archive(name, args.disc)
        for n in sorted(set(numbers)):
            source, cooked = before.read(n, own=True), after.read(n, own=True)
            trial = previews.get((name, n))
            overridden = trial is not None
            if overridden:
                cooked = trial.read_bytes()
            if source != cooked:
                for change in compare(before, source, after, cooked, n, totals):
                    rows.append((name, n, *change))
            files.append((name, n, digest(source), digest(cooked), overridden))
    used = {(name, n) for name, n, _, _, active in files if active}
    check(used == previews.keys(), "unconsumed trial data")
    if previews:
        totals["preview_members"] = len(used)
    totals["members"] = len(files)
    totals["members_with_drift"] = len({r[:2] for r in rows})
    check(totals["members"] > 0, "no members")
    return dict(edition=EDITION, totals=dict(totals), members=files), rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ("base", "disc", "out"):
        ap.add_argument("--" + key, type=Path, required=True)
    ap.add_argument("--preview", type=Path, help="read TWP and TRICMN trials, e.g. TWP0001.dat and TRICMN2.dat")
    ap.add_argument("--only", type=int, nargs="+", help="limit the test to these TWP numbers")
    args = ap.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    summary = args.out / "positions.json"
    summary.unlink(missing_ok=True)
    result, changes = examine(args)
    with (args.out / "drift.csv").open("w") as f:
        out = csv.writer(f)
        out.writerow("archive n scene track kind role member raw cooked clock x y baked_x baked_y".split())
        out.writerows(changes)
    summary.write_text(json.dumps(result, indent=2) + "\n")
    print(result["edition"], result["totals"])
    return int(bool(changes))


if __name__ == "__main__":
    raise SystemExit(main())
