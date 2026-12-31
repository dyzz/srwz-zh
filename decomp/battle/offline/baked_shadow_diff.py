"""Compare two baked_edges review.jsonl files with the same input paths.

Look for a single newly detached field, even if the total number fell.
A missing edge in the reports is not proof that a shadow was never
submitted. Check the ground trace and both apertures before moving it.
"""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

PATH = ("edition", "n", "source")
KEY = ("group", "scene", "clock", "field", "kind", "role", "member", "slot")
COLUMNS = (*PATH, *KEY, "side", "change", "verdict", "area", "power", "middle", "plain",
           "x", "y", "before", "after")


def identity(report):
    return tuple(report[k] for k in PATH)


def marks(report):
    """A track's file offset can change after baking. Preserve multiplicities."""
    if len(report["shadows"]) != report["counts"]["detached"]:
        raise ValueError("incomplete detached shadow list")
    seen = set()
    result = defaultdict(Counter)
    for r in report["shadows"]:
        token = r["field"], r["tag"]
        if token in seen:
            raise ValueError("duplicate shadow submission")
        seen.add(token)
        if not (r["left"] or r["right"]):
            raise ValueError("missing edge contribution")
        for side in ("left", "right"):
            if r[side]:
                key = (*[r[k] for k in KEY], side)
                mark = (r["verdict"], r[side], r["peak"], r["middle"], r["plain"], r["x"], r["y"])
                result[key][mark] += 1
    return result


def compare(before, after):
    """One matching pair; values that change are reported in both directions."""
    path = identity(before)
    if identity(after) != path:
        raise ValueError(f"different path, weapon or edition at {path}")
    first, last = marks(before), marks(after)
    for key in sorted(first.keys() | last.keys()):
        for kind, diff in (("removed", first[key] - last[key]), ("added", last[key] - first[key])):
            for mark in sorted(diff.elements()):
                yield dict(zip(COLUMNS, (*path, *key, kind, *mark, before["receipt"], after["receipt"]),
                               strict=True))


def export(previous, current, output):
    seen, counts = set(), Counter()
    writer = csv.DictWriter(output, fieldnames=COLUMNS)
    writer.writeheader()
    for before, after in zip(previous, current, strict=True):
        path = identity(before)
        if path in seen:
            raise ValueError(f"duplicate input {path}")
        seen.add(path)
        for change in compare(before, after):
            counts[change["change"]] += 1
            writer.writerow(change)
    if not seen:
        raise ValueError("empty comparison")
    counts["paths"] = len(seen)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("previous", "current", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--strict", action="store_true", help="fail on added or changed contributions")
    args = parser.parse_args()
    if any(args.output.resolve() == p.resolve() or
           (args.output.exists() and args.output.samefile(p)) for p in (args.previous, args.current)):
        parser.error("use a separate CSV output")
    tmp = None
    try:
        with args.previous.open() as previous, args.current.open() as current, NamedTemporaryFile(
                mode="w", newline="", dir=args.output.parent, delete=False) as out:
            tmp = Path(out.name)
            counts = export(map(json.loads, previous), map(json.loads, current), out)
        tmp.replace(args.output)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    print(dict(counts))
    return int(args.strict and counts["added"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
