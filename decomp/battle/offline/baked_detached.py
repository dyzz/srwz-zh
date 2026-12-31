"""Find shadows left behind when a unit departs through a widened edge.

Scan every submitted field, including ramps, single clocks, changes of
scale and intervening holds. The probe uses the rasterized GS vertices,
not the baker's advice or a list of damaged weapons. Both the shadow and
the matching body are removed independently and redrawn in context.

The optional witness shortcut can prove a body visible but cannot prove
absence. Without a positive witness, test the full footprint. Repeat any
reported hit at the same dispatch and clock in 4:3. An authored overhang
is a review item, not permission to erase the original shadow.
"""

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from baked_guard import Guard, environment, probe
from baked_mounts import reference, verify
from baked_projection import spans
from baked_review import check, digest


@dataclass(frozen=True)
class Pixels:
    left: int
    right: int
    middle: int
    power: int

    def __post_init__(self):
        check(0 <= self.left <= 80 * 184 and 0 <= self.right <= 80 * 184
              and 0 <= self.middle <= 480 * 184 and 0 <= self.power <= 255
              and bool(self.power) == bool(self.total), "invalid contribution")

    @property
    def edges(self):
        return self.left + self.right

    @property
    def total(self):
        return self.edges + self.middle


@dataclass(frozen=True)
class Body:
    tag: int
    node: int
    slot: int
    x: float
    y: float
    parts: int
    pixels: Pixels

    @classmethod
    def parse(cls, cols):
        v = cls(*map(int, cols[:3]), *map(float, cols[3:5]), int(cols[5]), Pixels(*map(int, cols[6:])))
        check(v.node > 0 and math.isfinite(v.x) and math.isfinite(v.y) and v.parts >= 0
              and (v.parts or not v.pixels.total), "invalid shadow owner")
        return v


@dataclass(frozen=True)
class Mark:
    field: int
    tag: int
    kind: int
    role: int
    member: int
    slot: int
    x: float
    y: float
    pixels: Pixels
    bodies: tuple

    @classmethod
    def parse(cls, line):
        row = line.split(b",")
        check(len(row) >= 12 and (len(row) - 12) % 10 == 0, "shadow columns")
        bodies = tuple(Body.parse(row[j:j+10]) for j in range(12, len(row), 10))
        check(len({(a.tag, a.node) for a in bodies}) == len(bodies), "duplicate body")
        m = cls(*map(int, row[:6]), *map(float, row[6:8]), Pixels(*map(int, row[8:12])), bodies)
        check(m.kind in (130, 131) and m.field > 0 and math.isfinite(m.x)
              and math.isfinite(m.y), "invalid shadow")
        return m

    def identity(self):
        return self.field, self.tag, self.kind, self.role, self.member, self.slot

    def status(self):
        if not self.pixels.edges:
            return "clear"
        if not self.bodies:
            return "unbound"
        # Actor type and authored role/member are checked at submission.
        # A shared target command can select a different physical slot.
        # Keep ambiguous owners and opposite-side hits for inspection.
        visible = [a for a in self.bodies if a.pixels.total]
        if not visible:
            return "alone"
        exact = [a for a in visible if a.slot == self.slot]
        if not exact:
            return "alias"
        # During a cut a new header can retain the previous pose for
        # one field. A same-slot body on the other side of the stage
        # must not hide that report just because it also covers part of
        # the middle. A centre-only witness is valid within half of the
        # original view. Anything farther away needs same-side pixels.
        if not any(a.pixels.middle and abs(self.x - a.x) <= 320 for a in exact) and (
                (self.pixels.left and not any(a.pixels.left for a in exact))
                or (self.pixels.right and not any(a.pixels.right for a in exact))):
            return "opposite"
        return "owner"


def parse(data, witnesses=b"", requested=None):
    lines = data.splitlines()
    check(lines, "missing shadow trace")
    label, *stats = lines.pop().split(b",")
    check(label == b"end" and len(stats) == 3, "missing shadow totals")
    total, compared, emitted = map(int, stats)
    check(0 <= len(lines) == emitted <= compared <= total, "incomplete shadow trace")
    marks = {}
    for line in lines:
        m = Mark.parse(line)
        key = m.field, m.tag
        check(key not in marks, f"ambiguous ground submission {key}")
        check(requested is not None or m.pixels.edges, f"empty edge {key}")
        marks[key] = m
    sampled = set()
    for line in witnesses.splitlines():
        f, tag, actor, node, left, right, middle, power = map(int, line.split(b","))
        key = f, tag
        pixels = Pixels(left, right, middle, power)
        check(f > 0 and actor >= 0 and node > 0 and 8 <= pixels.total <= 200 and power >= 8
              and key not in sampled and key not in marks, "invalid actor witness")
        sampled.add(key)
    check(compared + len(sampled) <= total, "excess actor witnesses")
    if requested is not None:
        check(not sampled and marks.keys() == requested and compared == emitted, "missing requested shadows")
    return marks, Counter(submitted=total, compared=compared, visible=emitted, witnesses=len(sampled))


def capture(cmd, env, folder, *, fast=False, requested=None):
    path, proof, fields = (folder / p for p in ("shadow.csv", "actors.csv", "selected"))
    path.unlink(missing_ok=True)
    proof.unlink(missing_ok=True)
    options = dict(env, SHADOW_OWNERS=str(path))
    if requested is not None:
        check(requested and not fast, "select explicit shadows without sampling")
        fields.write_text("".join(f"{f} {tag}\n" for f, tag in sorted(requested)))
        options["SHADOW_FIELDS"] = str(fields)
    elif fast:
        options["SHADOW_WITNESSES"] = str(proof)
    run = probe(cmd, options, folder)
    marks, counts = parse(path.read_bytes(), proof.read_bytes() if fast else b"", requested)
    return run, marks, counts


def decision(mark, plain):
    check(mark.identity() == plain.identity(), "changed shadow role")
    if mark.status() != "alone":
        return mark.status()
    if any(v.pixels.total for v in plain.bodies):
        return "lost_owner"
    if not plain.pixels.total:
        return "new"
    return "both"


def record(mark, plain, clock):
    group, scene, t = clock

    def owner(v):
        return " ".join(f"{u.tag}/{u.node}/{u.slot}/{u.pixels.total}" for u in v.bodies)

    return dict(group=group, scene=scene, clock=t, field=mark.field, tag=mark.tag, kind=mark.kind,
                role=mark.role, member=mark.member, slot=mark.slot, x=mark.x, y=mark.y,
                left=mark.pixels.left, right=mark.pixels.right, middle=mark.pixels.middle,
                peak=mark.pixels.power, actors=owner(mark), plain_x=plain.x, plain_y=plain.y,
                plain=plain.pixels.total, plain_actors=owner(plain), verdict=decision(mark, plain))


def inspect(cmd, env, folder, files, row, *, fast=True):
    run, marks, counts = capture(cmd, env, folder, fast=fast)
    return classify(cmd, env, folder, files, row, run, marks, counts)


def classify(cmd, env, folder, files, row, run, marks, counts):
    """Score one complete scan, including one shared with the actor probe."""
    verify(files, row, run)
    return compare(cmd, env, folder, files, row, marks, counts)


def compare(cmd, env, folder, files, row, marks, counts):
    """Check matching 4:3 fields for an already verified 16:9 trace."""
    if row.get("inputs", {}).get("ground"):
        check(counts["submitted"] == row["ground"], "ground count changed")
    selected = {k for k, m in marks.items() if m.status() != "owner"}
    counts["paired_owners"] = len(marks) - len(selected)
    if not selected:
        return counts, []
    other = list(cmd)
    other[3] = "0"
    original, control, _ = capture(other, env, folder, requested=selected)
    clocks = spans(files[1])
    check(original[0]["size"] == row["size"] and original[1] == files[0]
          and spans(original[2]) == clocks, "different 4:3 execution")
    results = []
    for k in sorted(selected):
        check(k[0] in clocks, f"missing camera for {k}")
        item = record(marks[k], control[k], clocks[k[0]])
        counts[item["verdict"]] += 1
        results.append(item)
    return counts, results


def audit(args, guard, path, folder):
    row = json.loads(path.read_bytes())
    cmd, files, _ = reference(args, guard, path.parent, row)
    if args.probe_sim:
        cmd[0] = args.probe_sim
    cfg = row["inputs"]
    env = environment(cfg, args.media, folder)
    env["VOICE_LAG"] = str(cfg["delay"])
    return inspect(cmd, env, folder, files, row, fast=not args.exhaustive)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "out", "media", "sim", "bootstrap"):
        p.add_argument("--" + key, type=Path, required=True, nargs="+" if key == "bootstrap" else None)
    p.add_argument("--probe-sim", type=Path, help="instrumented engine for older receipts")
    p.add_argument("--only", nargs="+", type=int)
    p.add_argument("--exhaustive", action="store_true", help="disable actor presence witnesses")
    p.add_argument("--strict", action="store_true", help="return nonzero on any item requiring review")
    args = p.parse_args()
    for key in ("sim", "media", "source", "out", "probe_sim"):
        if getattr(args, key):
            setattr(args, key, getattr(args, key).resolve())
    args.bootstrap = [v.resolve() for v in args.bootstrap]
    check(not args.out.is_relative_to(args.source) and not args.source.is_relative_to(args.out),
          "use separate output")
    args.out.mkdir(parents=True, exist_ok=True)
    result = args.out / "summary.json"
    result.unlink(missing_ok=True)
    guard = Guard(args)
    total, seen = Counter(), set()
    with TemporaryDirectory(dir=args.out) as work:
        temp = Path(work)
        with (temp / "review.csv").open("w", newline="") as dest:
            writer = None
            for path in sorted(args.source.rglob("receipt.json")):
                n = json.loads(path.read_bytes())["n"]
                if args.only and n not in args.only:
                    continue
                counts, rows = audit(args, guard, path, temp)
                total.update(counts)
                total["paths"] += 1
                total["review"] += len(rows)
                seen.add(n)
                for item in rows:
                    fields = dict(source=str(path.parent.relative_to(args.source)), n=n, **item)
                    if writer is None:
                        writer = csv.DictWriter(dest, fields.keys(), lineterminator="\n")
                        writer.writeheader()
                    writer.writerow(fields)
        check(seen and (not args.only or seen == set(args.only)), "missing requested weapons")
        (temp / "review.csv").replace(args.out / "review.csv")
    summary = dict(totals=total, weapons=sorted(seen), engine=digest((args.probe_sim or args.sim).read_bytes()),
                   media=guard.expected["media"], exhaustive=args.exhaustive)
    result.write_text(json.dumps(summary, indent=2) + "\n")
    print(dict(total))
    return int(bool(args.strict and total["review"]))


if __name__ == "__main__":
    raise SystemExit(main())
