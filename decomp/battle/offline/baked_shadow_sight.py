"""Rank unowned edge shadows, including ones near smoke, a slash or a flash.

Reads baked_edges --neighbors reports. This review step never discards a
signal on the strength of an unidentified picture. In particular, preserve
the beginning of a disappearance when stronger art gives way to a trace.
The output retains both fields of each clock and the original track ids.
"""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path


def strength(near, area):
    """Use the most convincing nearby layer as a review aid only."""
    layers = near["pictures"], near["other"]
    if not any(p["total"] for p in layers):
        return "empty"
    if not any(p["strong"] for p in layers):
        return "faint"
    if not any(p["wing"] for p in layers):
        return "middle"
    # A small amount of smoke remained above a large, moving shadow.
    # Only count strong foreground on the affected side. Low contrast
    # contacts never establish a visible body, even across a large area.
    if not any(p["power"] >= 16 and p["wing"] >= 96 and 4 * p["wing"] >= area
               for p in layers):
        return "sparse"
    return "art"


def findings(report):
    details = report["neighbors"]
    nearby = {(r["field"], r["tag"], r["side"]): r for r in details}
    if len(nearby) != len(details):
        raise ValueError("duplicate foreground sample")
    groups = defaultdict(list)
    for section in ("shadows", "handoffs"):
        for row in report[section]:
            if section == "handoffs" and row["nearby"]:
                continue
            for side in ("left", "right"):
                area = row[side]
                if not area:
                    continue
                key = row["field"], row["tag"], side
                if key not in nearby:
                    raise ValueError(f"need --neighbors for {key}")
                bucket = strength(nearby[key], area)
                change = ("owner" if row["verdict"] in ("alias", "opposite", "lost_owner")
                          else "added" if not row["plain"] else "baseline")
                record = dict(section=section, group=row["group"], scene=row["scene"],
                              field=row["field"], clock=row["clock"], tag=row["tag"],
                              slot=row["slot"], side=side, change=change, art=bucket,
                              area=area, peak=row["peak"], verdict=row["verdict"])
                # The same role or header in another camera can have a
                # different body. Match the physical slot and the side too.
                group = (section, row["group"], row["scene"], row["tag"], row["slot"], side, change)
                groups[group].append(record)
    for items in groups.values():
        items.sort(key=lambda r: (r["field"], r["clock"]))
        start = 0
        while start < len(items):
            end = start + 1
            while end < len(items):
                x, y = items[end - 1], items[end]
                if y["field"] > x["field"] + 1 or not x["clock"] <= y["clock"] <= x["clock"] + 1:
                    break
                end += 1
            cluster = items[start:end]
            uncertain = {r["clock"] for r in cluster if r["art"] != "art"}
            for item in cluster:
                # Flag the transition for inspection, preserving the full
                # interval so a real owner in a neighboring field is visible.
                close = any(t in uncertain for t in range(item["clock"] - 3, item["clock"] + 4))
                risk = item["art"] if item["art"] != "art" else "transition" if close else "art"
                yield dict(**item, review=risk, first=cluster[0]["clock"], last=cluster[-1]["clock"])
            start = end


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("report", type=Path, help="review.jsonl from baked_edges --neighbors")
    ap.add_argument("out", type=Path, help="CSV of all observations")
    args = ap.parse_args()
    if args.report.resolve() == args.out.resolve():
        ap.error("use separate output")
    totals = Counter()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    part = args.out.with_suffix(args.out.suffix + ".part")
    with args.report.open() as f, part.open("w") as dst:
        writer = None
        for line in f:
            report = json.loads(line)
            totals["paths"] += 1
            for row in findings(report):
                entry = {k: report[k] for k in ("source", "edition", "n", "receipt")}
                entry.update(row)
                if writer is None:
                    writer = csv.DictWriter(dst, list(entry))
                    writer.writeheader()
                writer.writerow(entry)
                totals[row["change"] + "_" + row["review"]] += 1
    if not totals["paths"]:
        raise ValueError("empty input")
    part.replace(args.out)
    print(dict(totals))


if __name__ == "__main__":
    main()
