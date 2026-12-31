"""Look for units waiting at the sides of a finished widescreen battle.

The script's position is a search hint. The pixel comparison uses the final
transform, including widescreen shifts and descendants. The camera, track
header and *instance* must all match. Identical scripts on two wingmen do
not mean that one owns the other's pixels.

A sampled hit asks for review. Movement into or out of the original picture
can be intentional. A missing measurement must never be counted as a clear
frame. See BAKED.md for the separate tests of reviewed camera clocks.
"""
import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
import gzip
import json
import math
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

from baked_guard import Guard, environment, probe
from baked_review import EDITION, check, digest, intact
from sweep import actors


@dataclass(frozen=True)
class Pose:
    field: int
    clock: int
    x: float
    y: float
    scale: float

    def near_edge(self):
        # Include large ships even when the centre is far outside 16:9.
        return (.04 < self.scale < 14 and 318 <= abs(self.x) <= 430 + 345 * self.scale
                and abs(self.y) <= 224 + 250 * self.scale)

    def follows(self, prev):
        return self.field == prev.field + 1 and self.clock >= prev.clock


@dataclass(frozen=True)
class Window:
    group: int
    camera: int
    node: int
    tag: int
    kind: int
    start: Pose
    end: Pose
    jump: float

    def picks(self, dense=False):
        first, last = self.start.field, self.end.field
        if dense:
            return range(first, last + 1)
        return sorted({first, min(last, first + 3), (first + last) // 2, max(first, last - 3), last})


def floating(raw):
    value, = struct.unpack("<f", struct.pack("<I", int(raw)))
    check(math.isfinite(value), "non-finite actor transform")
    return value


def traces(roots, positions):
    cameras = {}
    for line in roots.splitlines():
        f, group, j, t, *_ = line.split(b",", 4)
        cameras[int(f)] = int(group), int(j), int(t)
    groups = defaultdict(list)
    for line in positions.splitlines():
        f, tag, node, kind, _, _, _, x, y, scale, *_ = line.split(b",")
        if kind not in (b"128", b"129") or int(f) not in cameras:
            continue
        group, camera, clock = cameras[int(f)]
        key = group, camera, int(node), int(tag), int(kind)
        groups[key].append(Pose(int(f), clock, floating(x) - 2048, floating(y) - 2048,
                                abs(floating(scale))))
    return groups


def intervals(points, least):
    i = 0
    while i < len(points):
        start = points[i]
        if not start.near_edge():
            i += 1
            continue
        j = i + 1
        while j < len(points):
            p = points[j]
            if (not p.follows(points[j - 1]) or not p.near_edge() or abs(p.x - start.x) > 9.1
                    or abs(p.scale - start.scale) > max(.05, start.scale * .12)):
                break
            j += 1
        last = points[j - 1]
        jumps = []
        if i and start.follows(points[i - 1]):
            jumps.append(abs(start.x - points[i - 1].x))
        if j < len(points) and points[j].follows(last):
            jumps.append(abs(points[j].x - last.x))
        largest = max(jumps, default=0)
        if j - i >= least or ((largest >= 135 or not jumps) and abs(start.x) >= 390):
            yield start, last, largest
        i = j


def selected(roots, positions, least):
    for key, points in traces(roots, positions).items():
        for start, end, jump in intervals(points, least):
            yield Window(*key, start, end, jump)


class Raster(dict):
    """Retired nodes are separate from measured actors, never a zero-pixel test."""
    def __init__(self):
        super().__init__()
        self.retired = set()

    def retire(self, required, raw):
        header, *rows = raw.splitlines()
        check(header == b"mount lifetime 1", "incompatible lifetime probe")
        seen = set()
        for line in rows:
            f, node, old, kind, new, other, uses, children, overflow = map(int, line.split(b","))
            key = (f, node, old, kind)
            if key not in required or uses != 1 or children or overflow:
                continue
            check(key not in seen, "duplicate node lifetime")
            seen.add(key)
            # The acknowledgement from the renderer must concern the exact
            # same object after recycling. A second actor or a submitted
            # polygon means we still need to investigate.
            v = self.get((f, node, new, other))
            if (key not in self and old != new and kind in (128, 129) and other not in (128, 129)
                    and v is not None and not v["parts"] and not v["tested"]):
                self.retired.add(key)


def resolved(actor):
    # See measure.hpp contribution(). A rejected centre pose has no
    # attribution test even when the far end of its weapon touches a wing.
    return (actor is not None and (actor["tested"] or not actor["parts"]
                                   or abs(actor["x"] - 2048) >= 276))


def classify(window, observations, dense=False):
    fields = window.picks(dense)
    measured = []
    retired = 0
    for field in fields:
        key = field, window.node, window.tag, window.kind
        retired += key in getattr(observations, "retired", ())
        actor = observations.get(key)
        if resolved(actor):
            measured.append(actor)
    tested = [v for v in measured if v["tested"]]
    found = [v for v in tested if v["left"] or v["right"]]
    if found:
        peak = max(found, key=lambda r: (not r["mid"], r["left"] + r["right"]))
        state = "overlap" if any(v["mid"] for v in found) else "edge"
    else:
        peak = {}
        if len(measured) + retired < len(fields):
            state = "missing"
        elif retired and not measured:
            state = "retired"
        elif not tested:
            state = "outside" if any(v["parts"] for v in measured) else "empty"
        else:
            state = "clear"
    return dict(group=window.group, camera=window.camera, tag=window.tag, node=window.node,
                first=window.start.clock, last=window.end.clock, start=window.start.field,
                end=window.end.field, reference=round(window.start.x, 2), jump=round(window.jump, 2),
                samples=len(fields), missing=len(fields) - len(measured) - retired, retired=retired, tested=len(tested),
                visible=len(found), state=state, peak=peak.get("t", ""), slot=peak.get("slot", ""),
                rendered=round(peak["x"] - 2048, 2) if peak else "",
                left=peak.get("left", 0), right=peak.get("right", 0),
                centre=max((v["mid"] for v in found), default=0))


def verify(files, row, run):
    stats, routes, roots, _ = run
    check((routes, roots) == files, "route or camera changed")
    check(all(row[key] == value for key, value in stats.items() if key in row), "execution changed")


def raster(cmd, env, folder, files, row, required, *, whole=False):
    """Use the actual instance in the rendered field as well as the track ID."""
    observed = Raster()
    fields = sorted({f for f, *_ in required})
    marks = folder / "marks"
    prefix = folder / "render"
    for base in range(0, len(fields), 240):
        batch = fields[base:base + 240]
        marks.write_text(" ".join(map(str, batch)))
        targets = folder / "targets"
        requests = sorted({(f, n) for f, n, *_ in required if batch[0] <= f <= batch[-1]})
        targets.write_text("".join(f"{f} {n}\n" for f, n in requests))
        options = dict(env, MARKS=str(marks), MOUNT_REQUESTS=str(targets), MEASURE=str(prefix), ACTORS_ONLY="1", FORCE_FULL="1",
                       MOUNT_OWNERS="1")
        if whole:
            options["WHOLE_OWNER"] = "1"
        verify(files, row, probe(cmd, options, folder))
        for item in actors(prefix):
            key = item["t"], item["node"], item["tag"], item["kind"]
            check("tested" in item and key not in observed, "ambiguous actor raster")
            observed[key] = item
    missing = required.difference(observed)
    if missing:
        # A node can be reused by the next sequence in the very same field.
        # Check the parent chain at draw submission in a separate diagnostic
        # run. If this probe is unavailable the site remains unmeasured.
        path = folder / "lifetimes"
        path.unlink(missing_ok=True)
        verify(files, row, probe(cmd, dict(env, MOUNT_LIFETIME=str(path)), folder))
        if path.is_file():
            observed.retire(missing, path.read_bytes())
    return observed


def inspect(cmd, env, folder, files, row, least, dense, positions=None):
    if positions is None:
        path = folder / "positions"
        options = dict(env, POSITIONS=str(path), MOUNTED_POSITIONS="1")
        verify(files, row, probe(cmd, options, folder))
        positions = path.read_bytes()
    else:
        check(len(positions.splitlines()) == row["mounts"], "truncated actor trace")
    windows = list(selected(files[1], positions, least))
    fields = sorted({field for w in windows for field in w.picks(dense)})
    if not fields:
        return [], 0, len(positions.splitlines())
    required = {(f, w.node, w.tag, w.kind) for w in windows for f in w.picks(dense)}
    observed = raster(cmd, env, folder, files, row, required)
    return [classify(w, observed, dense) for w in windows], len(fields), len(positions.splitlines())


def reference(args, guard, src, row):
    """Bind every raster run, including warm-cache runs, to its own input."""
    cfg, n = row["inputs"], row["n"]
    check(row["edition"] == EDITION and row["end"] == 1 and row["calls"] and row["drew"] and cfg["format"] == 23
          and intact(src, row), f"need an intact 16:9 run at {src}")
    check(all(cfg[k] == v for k, v in guard.expected.items()) and cfg["bootstrap"] in guard.boots, src)
    weapon = guard.members[n]
    check(row["weapon"] == weapon[-1] == digest((args.media / f"{weapon[0]}-{weapon[3]}.dat").read_bytes()), src)
    check(cfg["context"] == digest((src / "call.ctx").read_bytes()), src)
    cmd = [args.sim, guard.boots[cfg["bootstrap"]], "30000", "23", "a", src / "call.ctx", str(n)]
    files = tuple(gzip.decompress((src / f"{g}.csv.gz").read_bytes()) for g in ("routes", "roots"))
    positions = gzip.decompress((src / "mounts.csv.gz").read_bytes()) if cfg.get("mounts") else None
    if positions is not None:
        check(len(positions.splitlines()) == row["mounts"], "truncated actor trace")
    return cmd, files, positions


def process(args, guard, path):
    src = path.parent
    row = json.loads(path.read_bytes())
    cfg, n = row["inputs"], row["n"]
    if args.only and n not in args.only:
        return
    cmd, files, positions = reference(args, guard, src, row)
    with TemporaryDirectory(dir=args.out) as work:
        folder = Path(work)
        env = environment(cfg, args.media, folder)
        env["VOICE_LAG"] = str(cfg["delay"])
        rows, fields, calls = inspect(cmd, env, folder, files, row, args.held, args.dense, positions)
    return dict(source=str(src.relative_to(args.source)), file=n, poses=calls, fields=fields), rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("source", "sim", "media", "out"):
        parser.add_argument("--" + arg, type=lambda s: Path(s).resolve(), required=True)
    parser.add_argument("--bootstrap", type=lambda s: Path(s).resolve(), required=True, nargs="+")
    parser.add_argument("--only", type=int, nargs="+")
    parser.add_argument("--held", type=int, default=6)
    parser.add_argument("--dense", action="store_true", help="test all fields in each selected interval")
    args = parser.parse_args()
    if args.held <= 0 or args.out.is_relative_to(args.source) or args.source.is_relative_to(args.out):
        parser.error("use positive --held and separate source/output directories")
    args.out.mkdir(parents=True, exist_ok=True)
    guard = Guard(args)
    counts = Counter()
    with TemporaryDirectory(dir=args.out) as tmp:
        windows = Path(tmp) / "mounts.csv"
        sources = Path(tmp) / "sources.csv"
        with windows.open("w", newline="") as output, sources.open("w", newline="") as runs:
            writer = records = None
            for path in sorted(args.source.rglob("receipt.json")):
                result = process(args, guard, path)
                if result is None:
                    continue
                record, rows = result
                if records is None:
                    records = csv.DictWriter(runs, list(record))
                    records.writeheader()
                records.writerow(record)
                counts.update(runs=1, poses=record["poses"], fields=record["fields"])
                for row in rows:
                    if writer is None:
                        writer = csv.DictWriter(output, ["source", "file", *row])
                        writer.writeheader()
                    writer.writerow(dict(source=record["source"], file=record["file"], **row))
                    counts[row["state"]] += 1
                    counts["unsampled"] += row["missing"]
                    counts["retired"] += row["retired"]
            check(records is not None, "no matching reference receipts")
        for path in (sources, windows):
            path.replace(args.out / path.name)
    print(dict(counts))


if __name__ == "__main__":
    main()
