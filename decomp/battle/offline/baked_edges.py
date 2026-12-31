"""Check both edges for detached shadows, camera handoffs and actor flashes.

Run independently of baking on intact baked_mainline.py receipts. Use one
full 16:9 dispatch for shadow and actor probes, including the last draw
after a parent is released. Only ambiguous cases need an additional 4:3
raster. Each JSON line identifies the receipt and lists overlapping leads.

--neighbors adds foreground contributions around flagged shadows. A
scripted picture may draw the missing unit, a cloud, or a screen wipe.
Never suppress a shadow merely because that bank has visible pixels.
"""

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import baked_detached as shadow
import baked_handoff as handoff
import baked_reentry as actor
import baked_released as released
from baked_guard import Guard, environment
from baked_mounts import reference, verify
from baked_projection import spans
from baked_review import check, digest


def pixels(cols):
    draws, total, power, strong, wing, high = cols
    check(draws >= 0 and 0 <= wing <= strong <= total <= 152 * 184 and 0 <= high <= strong
          and 0 <= power <= 255 and bool(power) == bool(total) and (draws or not total)
          and bool(strong) == (power >= 8), "foreground contributions")
    return dict(draws=draws, total=total, power=power, strong=strong, wing=wing, high=high)


def neighbors(data, marks):
    expected = {(f, tag, side) for (f, tag), m in marks.items()
                for side, count in enumerate((m.pixels.left, m.pixels.right)) if count}
    found = {}
    for line in data.splitlines():
        cols = list(map(int, line.split(b",")))
        check(len(cols) == 19, "foreground columns")
        key = f, tag, side = tuple(cols[:3])
        check(key in expected and key not in found, "unexpected foreground sample")
        left, right, top, bottom = cols[3:7]
        check(0 <= left < right <= 640 and 0 <= top < bottom <= 184, "foreground bounds")
        found[key] = dict(field=f, tag=tag, side="right" if side else "left", bounds=cols[3:7],
                          pictures=pixels(cols[7:13]), other=pixels(cols[13:]))
    check(expected == found.keys(), "missing foreground sample")
    return [found[k] for k in sorted(found)]


def recorded(src, row):
    """Read only the traces sealed by this receipt. No output pixels are cached."""
    cfg = row["inputs"]
    check(cfg.get("edge_cache") and cfg.get("ground") and cfg["format"] == 23, "missing wide ground trace")

    def read(name):
        key = name + ".csv.gz"
        data = (src / key).read_bytes()
        check(digest(data) == row["artifacts"][key], f"changed {key}")
        return gzip.decompress(data)

    marks, counts = shadow.parse(read("shadows"), read("witnesses"))
    return marks, counts, read("bodies"), read("ground"), read("releases")


def inspect(cmd, env, folder, files, row, *, fast=True, foreground=False, cached=None):
    releases = folder / "releases.csv"
    if cached is not None:
        check(fast, "exhaustive comparison requires a fresh raster")
        marks, counts, actors, submitted, release_trace = recorded(cached, row)
    else:
        bodies = folder / "bodies.csv"
        ground = folder / "ground.csv"
        for path in (bodies, ground, releases):
            path.unlink(missing_ok=True)
        opts = dict(env, MOTION_BODIES=str(bodies), GROUND_TRACE=str(ground), SHADOW_RELEASES=str(releases))
        run, marks, counts = shadow.capture(cmd, opts, folder, fast=fast)
        verify(files, row, run)
        actors, submitted, release_trace = bodies.read_bytes(), ground.read_bytes(), None
    counts, leads = shadow.compare(cmd, env, folder, files, row, marks, counts)
    clocks = spans(files[1])
    points = actor.decode(actors, clocks, row["frames"])
    samples, flashes = actor.classify(cmd, env, folder, files, row, points)
    rows = submitted.splitlines()
    check(len(rows) == counts["submitted"], "ground/owner totals disagree")
    changes = list(handoff.transfers(rows, clocks))
    cuts = handoff.inspect(cmd, env, folder, files, row, changes)
    free, remnants = released.control(cmd, env, folder, files, row, releases, trace=release_trace)
    detail = []
    if foreground and (leads or cuts):
        selected = {(item["field"], item["tag"]) for item in leads + cuts}
        path = folder / "foreground.csv"
        path.unlink(missing_ok=True)
        result, measured, _ = shadow.capture(cmd, dict(env, SHADOW_NEIGHBORS=str(path)), folder,
                                             requested=selected)
        verify(files, row, result)
        check(all(measured[k] == marks[k] for k in selected if k in marks), "foreground changed raster")
        detail = neighbors(path.read_bytes(), measured)
    counts.update(actors=samples, visits=len(flashes), added=sum(v["added"] for v in flashes),
                  transfers=len(changes), handoffs=len(cuts), detached=len(leads), neighbors=len(detail))
    counts.update(released=free, remnants=len(remnants), extra_released=sum(not v["plain"] for v in remnants))
    return dict(counts=counts, shadows=leads, handoffs=cuts, visits=flashes, neighbors=detail, remnants=remnants)


def audit(args, guard, path, folder):
    raw = path.read_bytes()
    row = json.loads(raw)
    cmd, files, _ = reference(args, guard, path.parent, row)
    if args.probe_sim:
        cmd[0] = args.probe_sim
    cfg = row["inputs"]
    env = environment(cfg, args.media, folder)
    env["VOICE_LAG"] = str(cfg["delay"])
    # A replacement probe or an exhaustive pass must ignore the cached shortcuts.
    cached = path.parent if cfg.get("edge_cache") and not args.exhaustive and not args.probe_sim else None
    result = inspect(cmd, env, folder, files, row, fast=not args.exhaustive, foreground=args.neighbors, cached=cached)
    check(path.read_bytes() == raw, "receipt changed")
    return dict(source=str(path.parent.relative_to(args.source)), edition=row["edition"], n=row["n"],
                receipt=digest(raw), weapon=row["weapon"], **result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "out", "media", "sim", "bootstrap"):
        parser.add_argument("--" + name, type=Path, required=True, nargs="+" if name == "bootstrap" else None)
    parser.add_argument("--probe-sim", type=Path, help="instrumented binary for older receipts")
    parser.add_argument("--only", nargs="+", type=int)
    parser.add_argument("--exhaustive", action="store_true", help="disable positive actor witnesses")
    parser.add_argument("--neighbors", action="store_true", help="measure nearby scripted art")
    parser.add_argument("--strict", action="store_true", help="return nonzero on any review lead")
    args = parser.parse_args()
    for name in ("source", "out", "media", "sim", "probe_sim"):
        if getattr(args, name):
            setattr(args, name, getattr(args, name).resolve())
    args.bootstrap = [p.resolve() for p in args.bootstrap]
    check(not args.out.is_relative_to(args.source) and not args.source.is_relative_to(args.out),
          "use separate output")
    args.out.mkdir(parents=True, exist_ok=True)
    summary = args.out / "summary.json"
    summary.unlink(missing_ok=True)
    guard = Guard(args)
    binary = args.probe_sim or args.sim
    engine = digest(binary.read_bytes())
    total, seen = Counter(), set()
    with TemporaryDirectory(dir=args.out) as work:
        folder = Path(work)
        reports = folder / "review.jsonl"
        with reports.open("w") as out:
            for path in sorted(args.source.rglob("receipt.json")):
                if args.only and json.loads(path.read_bytes())["n"] not in args.only:
                    continue
                item = audit(args, guard, path, folder)
                seen.add(item["n"])
                total.update(item["counts"])
                total["paths"] += 1
                total["flagged"] += int(any(item[k] for k in ("shadows", "visits", "handoffs", "remnants")))
                out.write(json.dumps(item, separators=(",", ":")) + "\n")
        check(seen and (not args.only or seen == set(args.only)), "missing requested weapons")
        check(digest(binary.read_bytes()) == engine, "probe changed")
        reports.replace(args.out / reports.name)
    report = dict(totals=total, weapons=sorted(seen), engine=engine, media=guard.expected["media"],
                  exhaustive=args.exhaustive, neighbors=args.neighbors)
    summary.write_text(json.dumps(report, indent=2) + "\n")
    print(dict(total))
    return int(bool(args.strict and total["flagged"]))


if __name__ == "__main__":
    raise SystemExit(main())
