"""Check every reached field of an input-dependent, reviewed actor hold.

A weapon can position a prepared actor by its track without ever attaching
a TRB in that camera. Exercise such holds in the actual command context.
A review is keyed by camera and the original actor track, not an offset in
a particular release. Unreached holds and unmeasured fields fail the check.
"""

import argparse
from collections import defaultdict
import csv
from dataclasses import dataclass
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from baked_guard import Guard, environment, probe
from baked_mounts import raster, reference, resolved, traces, verify
from baked_review import check, digest
from script_assets import Archive, JP, resource, tracks
from wide_cases import of_this_edition
from wide_mount_holds import held


@dataclass(frozen=True)
class Item:
    file: int
    camera: int
    track: int
    first: int
    last: int
    tag: int
    kind: int


def actor_ids(arc, n, data, camera):
    for bank, lo, hi in arc.resources(n, data):
        if bank == 2:
            index = resource(data, lo, hi).table
            start, end = index[camera:camera + 2]
            return [(i + int(bool(data[start + 1])), offset, data[offset + 1])
                    for i, offset, _ in tracks(data, start, end)
                    if i >= 0 and data[offset + 1] in (128, 129)]
    raise ValueError(f"missing camera bank for TWP {n}")


def resolve(n, holds, arc, baked):
    # Baking may add drawing tracks, but the ordered list of actors survives.
    source = arc.read(n, own=True)
    table = {}
    for camera in sorted({h.sequence for h in holds}):
        old, new = (actor_ids(arc, n, data, camera) for data in (source, baked))
        check([r[-1] for r in old] == [r[-1] for r in new], f"changed TWP {n} actors in {camera}")
        table[camera] = {r[0]: s[1:] for r, s in zip(old, new, strict=True)}
    for h in holds:
        check(h.actor in table[h.sequence], f"missing actor {h}")
        tag, kind = table[h.sequence][h.actor]
        yield Item(n, h.sequence, h.actor, h.first, h.through, tag, kind)


def choose(items, roots, raw):
    requested = defaultdict(set)
    for (_, camera, node, tag, kind), poses in traces(roots, raw).items():
        for item in items:
            if (camera, tag, kind) != (item.camera, item.tag, item.kind):
                continue
            for pose in poses:
                if item.first <= pose.clock <= item.last:
                    requested[item].add((pose.field, node, pose.clock))
    return requested


def result(item, fields, raster):
    missing, shown, peak, total, retired = 0, 0, 0, 0, 0
    first = ""
    for field, node, _ in sorted(fields):
        key = field, node, item.tag, item.kind
        if key in getattr(raster, "retired", ()):
            retired += 1
            continue
        v = raster.get(key)
        if not resolved(v):
            missing += 1
            continue
        if not v["tested"]:
            continue
        total += 1
        edge = v["left"] + v["right"]
        if edge:
            shown += 1
            peak = max(peak, edge)
            if first == "":
                first = field
    return dict(fields=len(fields), tested=total, retired=retired, missing=missing, visible=shown, pixels=peak, field=first)


def measure(args, guard, path, row, items, folder):
    src = path.parent
    cmd, files, raw = reference(args, guard, src, row)
    cfg = row["inputs"]
    env = environment(cfg, args.media, folder)
    env["VOICE_LAG"] = str(cfg["delay"])
    if raw is None:
        poses = folder / "positions"
        verify(files, row, probe(cmd, dict(env, POSITIONS=str(poses)), folder))
        raw = poses.read_bytes()
    requests = choose(items, files[1], raw)
    keys = {(f, node, item.tag, item.kind) for item, points in requests.items() for f, node, _ in points}
    seen = raster(cmd, env, folder, files, row, keys)
    for item, points in requests.items():
        yield item, {clock for _, _, clock in points}, result(item, points, seen)


def remaining(required, coverage):
    gaps = {}
    for item in required:
        need = set(range(item.first, item.last + 1)) - coverage.get(item, set())
        if need:
            gaps[item] = sorted(need)
    return gaps


def audit(args):
    guard = Guard(args)
    base = Archive("TWP", JP)
    files = {}
    for (_, n), holds in of_this_edition(lambda edition: held(edition, "scene")).items():
        if args.only and n not in args.only:
            continue
        record = guard.members[n]
        data = (args.media / f"{record[0]}-{record[3]}.dat").read_bytes()
        check(digest(data) == record[-1], f"changed TWP {n}")
        files[n] = list(resolve(n, holds, base, data))
    check(files and (not args.only or set(args.only) == set(files)), "missing requested reviews")
    coverage = defaultdict(set)
    details = []
    with TemporaryDirectory(dir=args.out) as work:
        folder = Path(work)
        for path in sorted(args.source.rglob("receipt.json")):
            row = json.loads(path.read_bytes())
            if row["n"] not in files:
                continue
            for item, times, fields in measure(args, guard, path, row, files[row["n"]], folder):
                coverage[item].update(times)
                name = str(path.parent.relative_to(args.source))
                details.append(dict(source=name, **vars(item), **fields))
    gaps = remaining([item for group in files.values() for item in group], coverage)
    fields = ["source", *Item.__annotations__, "fields", "tested", "retired", "missing", "visible", "pixels", "field"]
    with TemporaryDirectory(dir=args.out) as work:
        path = Path(work) / "reviewed.csv"
        with path.open("w", newline="") as dest:
            writer = csv.DictWriter(dest, fields)
            writer.writeheader()
            writer.writerows(details)
        path.replace(args.out / path.name)
    print(sum(r["fields"] for r in details), "actor fields,",
          sum(r["visible"] for r in details), "visible,",
          sum(r["retired"] for r in details), "retired,",
          sum(r["missing"] for r in details), "unmeasured,",
          sum(map(len, gaps.values())), "unreached clocks")
    for item, absent in list(gaps.items())[:10]:
        print(item, absent[:8])
    return bool(gaps or any(r["visible"] or r["missing"] for r in details))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "out", "media", "sim"):
        parser.add_argument("--" + key, type=lambda s: Path(s).resolve(), required=True)
    parser.add_argument("--bootstrap", type=lambda s: Path(s).resolve(), required=True, nargs="+")
    parser.add_argument("--only", type=int, nargs="+")
    args = parser.parse_args()
    if args.source.is_relative_to(args.out) or args.out.is_relative_to(args.source):
        parser.error("choose a separate output directory")
    args.out.mkdir(exist_ok=True, parents=True)
    raise SystemExit(audit(args))


if __name__ == "__main__":
    main()
