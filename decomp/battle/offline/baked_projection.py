"""Check GS coordinate overflow on every moving or held shadow.

Compare actual contributions in the 16:9 and 4:3 renders of the same call.
Measure the two margins, the middle and the dialogue area separately.
The resulting CSV records candidates for review, including preserved effects.
This is an offline diagnostic. It does not read the builder's displacement lists.
"""
import argparse
import csv
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from baked_ground import Ground, difference, visits
from baked_guard import Guard, environment, probe
from baked_mounts import reference, verify
from baked_review import check, digest


def spans(roots):
    return {f: (group, scene, clock) for visit in visits(roots.splitlines())
            for f, group, scene, clock in visit}


def active(items):
    """Check all clocks, including the middle of a pan and single-field flashes."""
    selected = {}
    for v in items:
        if v.overflow():
            key = v.field, v.offset
            check(key not in selected, f"ambiguous shadow {key}")
            selected[key] = v
    return selected


def counterpart(items, selected):
    poses = {}
    for v in items:
        key = v.field, v.offset
        if key in selected:
            u = selected[key]
            check(key not in poses and (u.kind, u.role, u.member, u.width, u.height)
                  == (v.kind, v.role, v.member, v.width, v.height), f"changed shadow identity {key}")
            poses[key] = v
    return poses


def same_pose(a, b):
    return b is not None and a.alpha == b.alpha and all(
        abs(getattr(a, k) - getattr(b, k)) < .0002 for k in ("x", "y", "sx", "sy"))


def score(a, b, field):
    _, _, d = difference(a, b, None, field)
    return tuple(int(np.count_nonzero(p)) for p in (
        d[:368, :80], d[:368, 560:], d[:368, 80:560], d[368:])) + (int(d.max()),)


def verdict(a, wide, b, plain):
    if not sum(wide[:3]):
        return "clear"
    if b is None or not sum(plain[:3]):
        return "new"
    if not b.wraps():
        return "new_wrap"
    return "both" if same_pose(a, b) else "changed_pose"


def paired(cmd, env, tmp, files, meta, selected):
    by_track = defaultdict(list)
    for f, tag in sorted(selected):
        by_track[tag].append(f)
    result = {}
    for tag, fields in by_track.items():
        variant = dict(env, GROUND_SKIP=str(tag), GROUND_PAIR="1")
        for j in range(0, len(fields), 40):
            marks = fields[j:j + 40]
            run = probe(cmd, variant, tmp, marks)
            verify(files, meta, run)
            frames = np.frombuffer(run[-1], np.uint8).reshape(len(marks), 2, 448, 640, 4)
            for f, (a, b) in zip(marks, frames, strict=True):
                result[f, tag] = score(a, b, f)
    check(result.keys() == selected.keys(), "missing shadow fields")
    return result


def measure(args, guard, path, row, tmp):
    cmd, files, _ = reference(args, guard, path.parent, row)
    cfg = row["inputs"]
    if args.probe_sim:
        cmd[0] = args.probe_sim
    env = environment(cfg, args.media, tmp)
    env["VOICE_LAG"] = str(cfg["delay"])
    ground = tmp / "trace.csv"
    if cfg.get("ground"):
        trace = gzip.decompress((path.parent / "ground.csv.gz").read_bytes())
        check(len(trace.splitlines()) == row["ground"], "truncated ground trace")
    else:
        wide_run = probe(cmd, dict(env, GROUND_TRACE=str(ground)), tmp)
        verify(files, row, wide_run)
        trace = ground.read_bytes()
    hits = active(Ground.parse(line) for line in trace.splitlines())
    if not hits:
        return []
    clocks = spans(files[1])
    wide = paired(cmd, env, tmp, files, row, hits)
    other = list(cmd)
    other[3] = "0"
    ground.unlink(missing_ok=True)
    stats, routes, roots, _ = probe(other, dict(env, GROUND_TRACE=str(ground)), tmp)
    check(stats["end"] == 1 and stats["size"] == row["size"] and spans(roots) == clocks,
          f"changed 4:3 timeline at {path}")
    poses = counterpart(map(Ground.parse, ground.read_bytes().splitlines()), hits)
    normal = paired(other, env, tmp, (routes, roots), stats, poses)
    result = []
    for key, a in sorted(hits.items()):
        f, tag = key
        check(f in clocks, f"no camera for field {f}")
        b, plain = poses.get(key), normal.get(key, (0,) * 5)
        result.append((str(path.parent.relative_to(args.source)), row["n"], *clocks[f], f, tag,
                       a.role, a.member, a.x, a.y, a.sx, a.sy, *wide[key], *plain,
                       verdict(a, wide[key], b, plain)))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for opt in ("source", "out", "media", "sim", "bootstrap"):
        p.add_argument("--" + opt, type=Path, required=True, nargs="+" if opt == "bootstrap" else None)
    p.add_argument("--probe-sim", type=Path, help="instrumented simulator for an older receipt, checked against its trace")
    p.add_argument("--only", type=int, nargs="+")
    p.add_argument("--strict", action="store_true", help="return nonzero on a new or changed visible projection")
    a = p.parse_args()
    for opt in ("source", "out", "media", "sim", "probe_sim"):
        if getattr(a, opt):
            setattr(a, opt, getattr(a, opt).resolve())
    a.bootstrap = [v.resolve() for v in a.bootstrap]
    check(not a.source.is_relative_to(a.out) and not a.out.is_relative_to(a.source), "use separate output")
    guard = Guard(a)
    seen, counts = Counter(), Counter()
    a.out.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=a.out) as work:
        root = Path(work)
        target = root / "projections.csv"
        with target.open("w", newline="") as out:
            table = csv.writer(out, lineterminator="\n")
            table.writerow("source file group camera clock field offset role member x y sx sy left right middle panel peak "
                           "plain_left plain_right plain_middle plain_panel plain_peak status".split())
            for path in sorted(a.source.rglob("receipt.json")):
                row = json.loads(path.read_bytes())
                n = row["n"]
                if a.only and n not in a.only:
                    continue
                with TemporaryDirectory(dir=root) as tmp:
                    data = measure(a, guard, path, row, Path(tmp))
                seen[n] += 1
                table.writerows(data)
                counts.update(v[-1] for v in data)
        check(seen and (not a.only or set(seen) == set(a.only)), "missing requested receipts")
        target.replace(a.out / target.name)
    print(sum(seen.values()), "runs", dict(counts), "probe", digest((a.probe_sim or a.sim).read_bytes()))
    if a.strict:
        check(set(counts) <= {"clear", "both"}, "review newly visible shadow projections")


if __name__ == "__main__":
    main()
