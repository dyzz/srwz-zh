"""Replay the reviewed waits in shared TRI cameras on the baked disc.

Read a baked_review or baked_paths directory. A TRI stage is identified by
the actual disc request in stderr, including primary and alternate-owner
starts. The actor tag is relative to the TWP base, even for a TRICMN track.
Resolve it from that run's ordered positions and verify the full camera
layout. Multiple fields can elapse on one camera clock during a voice line.
Keep all of them. The only acceptable count of visible side pixels is zero.
"""

import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from baked_actors import Item, actor_ids, result
from baked_guard import Guard, environment, probe
from baked_mounts import raster, reference, traces, verify
from baked_review import check, digest
from script_assets import Archive, JP
from wide_mount_holds import COMMON_HOLDS


def stage(stderr):
    offsets = re.findall(rb"^triple [0-9]+ ([0-9]+)$", stderr, re.M)
    check(len(offsets) <= 1, "ambiguous triple stage")
    return int(offsets[0]) if offsets else None


def locate(hold, original, baked, poses):
    """Use the original track ordinal, never a constant heap offset."""
    old = [r[-1] for r in original]
    check(old and old == [r[-1] for r in baked], f"changed TRI actor list {hold}")
    actors = sorted({(tag, kind) for (_, j, _, tag, kind) in poses if j == hold.sequence})
    check(old == [kind for _, kind in actors], f"missing TRI actor {hold}")
    bases = {tag - p for (_, p, _), (tag, _) in zip(baked, actors, strict=True)}
    check(len(bases) == 1, f"ambiguous TRI camera base {hold}")
    idx = [i for i, r in enumerate(original) if r[0] == hold.actor]
    check(len(idx) == 1, f"unknown TRI track {hold}")
    tag, kind = actors[idx[0]]
    return Item(hold.file, hold.sequence, hold.actor, hold.first, hold.through, tag, kind)


def fields(item, roots, poses):
    want = {}
    for line in roots.splitlines():
        f, _, j, t, *_ = line.split(b",")
        if int(j) == item.camera and item.first <= int(t) <= item.last:
            check(int(f) not in want, f"ambiguous TRI field {item}")
            want[int(f)] = int(t)
    check(set(want.values()) == set(range(item.first, item.last + 1)), f"unreached TRI clock {item}")
    observed = {}
    for (_, j, node, tag, kind), points in poses.items():
        if (j, tag, kind) != (item.camera, item.tag, item.kind):
            continue
        for p in points:
            if p.field in want:
                check(p.clock == want[p.field] and p.field not in observed, f"ambiguous TRI pose {item}")
                observed[p.field] = (node, p.clock)
    check(observed.keys() == want.keys(), f"unmeasured TRI position {item}")
    return {(f, node, clock) for f, (node, clock) in observed.items()}


def sources(media):
    manifest = json.loads((media / "manifest.json").read_bytes())
    arc = Archive("TRICMN", JP)
    groups = defaultdict(list)
    for hold in COMMON_HOLDS:
        slots = [r for r in manifest["members"] if r[1:3] == ["TRICMN", hold.file]]
        check(len(slots) == 1, f"missing TRI member {hold.file}")
        bank, _, n, off, _, size, fingerprint = slots[0]
        data = (media / f"{bank}-{off}.dat").read_bytes()
        check(len(data) == size and digest(data) == fingerprint, f"changed TRICMN {n}")
        original = actor_ids(arc, n, arc.read(n, own=True), hold.sequence)
        baked = actor_ids(arc, n, data, hold.sequence)
        groups[off].append((hold, original, baked))
    return groups


def audit(args):
    guard = Guard(args)
    groups = sources(args.media)
    details = []
    covered = set()
    with TemporaryDirectory(dir=args.out) as work:
        folder = Path(work)
        for path in sorted(args.source.rglob("receipt.json")):
            src = path.parent
            row = json.loads(path.read_bytes())
            if args.only and row["n"] not in args.only:
                continue
            off = stage((src / "stderr").read_bytes())
            if off not in groups:
                continue
            cameras = {j for _, j in row["groups"]}
            wanted = [r for r in groups[off] if r[0].sequence in cameras]
            if not wanted:
                continue
            cmd, files, raw = reference(args, guard, src, row)
            cfg = row["inputs"]
            env = environment(cfg, args.media, folder)
            env["VOICE_LAG"] = str(cfg["delay"])
            if raw is None:
                pos = folder / "positions"
                verify(files, row, probe(cmd, dict(env, POSITIONS=str(pos), MOUNTED_POSITIONS="1"), folder))
                raw = pos.read_bytes()
            poses = traces(files[1], raw)
            for hold, old, new in wanted:
                item = locate(hold, old, new, poses)
                requested = fields(item, files[1], poses)
                keys = {(f, node, item.tag, item.kind) for f, node, _ in requested}
                observed = raster(cmd, env, folder, files, row, keys)
                score = result(item, requested, observed)
                covered.add((row["n"], hold))
                details.append(dict(source=str(src.relative_to(args.source)), weapon=row["n"],
                                    **vars(item), **score))
    for hold in COMMON_HOLDS:
        if args.only:
            for n in args.only:
                check((n, hold) in covered, f"unreached TRI camera {n} {hold}")
        else:
            check(any(h == hold for _, h in covered), f"unreached TRI camera {hold}")
    check(details, "no TRI camera requests")
    with TemporaryDirectory(dir=args.out) as work:
        path = Path(work) / "common.csv"
        with path.open("w", newline="") as dest:
            writer = csv.DictWriter(dest, list(details[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(details)
        path.replace(args.out / path.name)
    print(len(details), "TRI holds,", sum(r["fields"] for r in details), "fields,",
          sum(r["visible"] for r in details), "visible,", sum(r["missing"] for r in details), "unmeasured")
    return any(r["missing"] or r["visible"] for r in details)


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
