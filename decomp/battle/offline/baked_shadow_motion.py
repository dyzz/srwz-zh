"""Measure a TRI shadow and its owner while they cross the widescreen edge.

Use actual command contexts, including target and formation. A screen-space
rest detector misses shadows still moving after their owners have left.
Do not infer visibility from a node centre. Isolate the submitted shadow
and the actor separately. The original animation can have a small natural
overhang, so a hit is evidence to review, not an instruction to shift every
shadow. Unreached clocks, retired owners and missing observations fail closed.
"""

import argparse
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from baked_common import stage
from baked_ground import Ground
from baked_guard import Guard, environment, probe
from baked_mounts import raster, reference, traces, verify
from baked_projection import paired
from baked_review import check, digest
from script_assets import resource, tracks


def layout(data, camera):
    start, stop = resource(data, 0, len(data)).table[camera:camera + 2]
    ordered = [(i + int(bool(data[start + 1])), p, data[p + 1])
               for i, p, _ in tracks(data, start, stop) if i >= 0 and data[p + 1] in (128, 129, 130, 131)]
    check([t for _, _, t in ordered] == [130] * 3 + [129] * 3, "unexpected TRI ground sequence")
    return ordered


def participant(data, ordered, member):
    """Resolve an authored member. The leader need not be the first track."""
    check(len(ordered) == 6, "missing TRI tracks")
    pairs = [(data[p + 4:p + 6], data[q + 4:q + 6])
             for (_, p, _), (_, q, _) in zip(ordered[:3], ordered[3:], strict=True)]
    check(all(a == b for a, b in pairs), "changed TRI shadow owner")
    ids = [bytes(a) for a, _ in pairs]
    check(sorted(ids) == [bytes((0, i)) for i in range(3)], "ambiguous TRI member")
    check(member in (0, 1, 2), "TRI member index")
    return ids.index(bytes((0, member)))


def tags(data, camera, poses, slot=0, *, member=None):
    """Translate the archive's offsets to the three tracks in this playback."""
    check(0 <= slot < 3, "TRI participant index")
    table = layout(data, camera)
    if member is not None:
        slot = participant(data, table, member)
    actual = sorted({(tag, kind) for (_, j, _, tag, kind) in poses if j == camera})
    check(len(actual) == 3 and all(kind == 129 for tag, kind in actual), "missing TRI participants")
    shifts = {tag - p for (tag, _), (_, p, _) in zip(actual, table[3:], strict=True)}
    check(len(shifts) == 1, "ambiguous TRI ground sequence")
    return table[slot][1] + shifts.pop(), actual[slot][0]


def select(roots, poses, ground, camera, mark, actor, low, high):
    clocks = {}
    for line in roots.splitlines():
        f, _, j, t, *_ = map(int, line.split(b","))
        if j == camera and low <= t <= high:
            check(f not in clocks, "duplicate TRI root")
            clocks[f] = t
    check(set(clocks.values()) == set(range(low, high + 1)), f"missing TRI clocks in camera {camera}")
    shown = {}
    for (_, j, node, tag, kind), points in poses.items():
        if (j, tag, kind) == (camera, actor, 129):
            for p in points:
                if p.field in clocks:
                    check(p.field not in shown and clocks[p.field] == p.clock, "ambiguous escort")
                    shown[p.field] = node
    check(shown.keys() == clocks.keys(), "missing escort")
    shadows = {}
    for g in ground:
        if g.offset == mark and g.field in clocks:
            check(g.field not in shadows and g.kind == 130, "ambiguous ground submission")
            shadows[g.field] = g
    check(shadows.keys() == clocks.keys(), "missing ground submission")
    return {f: (t, shown[f], shadows[f]) for f, t in clocks.items()}


def score(owner, shadow):
    check(owner is not None and (owner["tested"] or not owner["parts"]), "unmeasured escort")
    body = (owner["left"], owner["right"]) if owner["tested"] else (0, 0)
    middle = owner.get("mid", 0) if owner["tested"] else 0
    alone = not middle and any(shadow[i] and not body[i] for i in (0, 1))
    return sum(body) + middle, sum(shadow[:2]), int(alone)


def measure(cmd, env, folder, files, row, data, camera, low=77, high=181, *, member=None):
    pos, trace = folder / "positions", folder / "motion"
    options = dict(env, POSITIONS=str(pos), MOUNTED_POSITIONS="1", GROUND_TRACE=str(trace))
    run = probe(cmd, options, folder)
    verify(files, row, run)
    poses = traces(files[1], pos.read_bytes())
    mark, actor = tags(data, camera, poses, member=member)
    ground = map(Ground.parse, trace.read_bytes().splitlines())
    active = select(files[1], poses, ground, camera, mark, actor, low, high)
    # Render the complete excursion, including positions outside the predicted footprint.
    chosen = {(f, mark): g for f, (_, _, g) in active.items()}
    pixels = paired(cmd, env, folder, files, row, chosen)
    required = {(f, active[f][1], actor, 129) for f, _ in chosen}
    seen = raster(cmd, env, folder, files, row, required, whole=True)
    for f, (t, node, g) in active.items():
        values = ("", "", 0)
        if (f, mark) in pixels:
            values = score(seen.get((f, node, actor, 129)), pixels[f, mark])
        yield dict(camera=camera, field=f, clock=t, tag=mark, actor=actor, x=g.x,
                   tested=int((f, mark) in pixels), body=values[0], shadow=values[1], alone=values[2])


def audit(args):
    guard = Guard(args)
    manifest = json.loads((args.media / "manifest.json").read_bytes())
    slot, = [r for r in manifest["members"] if r[1:3] == ["TRICMN", args.segment]]
    bank, _, _, off, _, size, fingerprint = slot
    data = (args.media / f"{bank}-{off}.dat").read_bytes()
    check(len(data) == size and digest(data) == fingerprint, f"changed TRICMN {args.segment}")
    required = set(args.cameras)
    details = []
    covered = set()
    with TemporaryDirectory(dir=args.out) as work:
        folder = Path(work)
        for path in sorted(args.source.rglob("receipt.json")):
            src = path.parent
            row = json.loads(path.read_bytes())
            if args.only and row["n"] not in args.only:
                continue
            if stage((src / "stderr").read_bytes()) != off:
                continue
            cmd, files, _ = reference(args, guard, src, row)
            cameras = {int(s.split(b",")[2]) for s in files[1].splitlines()}
            env = environment(row["inputs"], args.media, folder)
            env["VOICE_LAG"] = str(row["inputs"]["delay"])
            for j in sorted(cameras & required):
                for values in measure(cmd, env, folder, files, row, data, j, *args.clocks, member=args.member):
                    details.append(dict(source=str(src.relative_to(args.source)), weapon=row["n"],
                                        segment=args.segment, member=args.member, **values))
                covered.add((row["n"], j))
    for n in args.only or [None]:
        check({j for weapon, j in covered if n is None or weapon == n} == required, f"missing ground cameras for {n}")
    with (args.out / "motion.csv").open("w", newline="") as dest:
        writer = csv.DictWriter(dest, list(details[0]))
        writer.writeheader()
        writer.writerows(details)
    hits = sum(r["alone"] for r in details)
    print(len(details), "fields,", sum(r["tested"] for r in details), "rendered,", hits, "unaccompanied shadows")
    return bool(hits)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "out", "media", "sim"):
        parser.add_argument("--" + key, type=lambda s: Path(s).resolve(), required=True)
    parser.add_argument("--bootstrap", type=lambda s: Path(s).resolve(), required=True, nargs="+")
    parser.add_argument("--only", type=int, nargs="+")
    parser.add_argument("--segment", type=int, choices=(2, 3, 4), default=3, help="TRICMN member")
    parser.add_argument("--member", type=int, choices=(0, 1, 2), default=1,
                        help="authored formation member (0 leader, 1 and 2 escorts)")
    parser.add_argument("--cameras", type=int, choices=(0, 4), nargs="+", default=[0, 4])
    parser.add_argument("--clocks", type=int, nargs=2, metavar=("FIRST", "LAST"))
    args = parser.parse_args()
    if args.clocks is None:
        if (args.segment, args.member) != (3, 1):
            parser.error("specify --clocks for this segment and member")
        args.clocks = (77, 181)
    if not 0 <= args.clocks[0] <= args.clocks[1] < 65536:
        parser.error("invalid TRI clock interval")
    if args.source.is_relative_to(args.out) or args.out.is_relative_to(args.source):
        parser.error("choose a separate output directory")
    args.out.mkdir(exist_ok=True, parents=True)
    raise SystemExit(audit(args))
