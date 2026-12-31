"""Find weak foreground intervals within an entire shadow entrance or exit.

A later field with a body can be much brighter than a brief, earlier shadow.
Keep the local maximum for every part of the motion, including single fields.
Read a baked_edges --neighbors JSONL report, without replaying a battle.
"""
import argparse
from collections import Counter
import csv
from itertools import groupby
import json
from pathlib import Path

from baked_shadow_entrance import candidates
from baked_shadow_sight import strength


def _identity(mark, section, side):
    owner = (mark["previous"], mark["prior_slot"]) if section == "handoffs" else (None, None)
    return (section, mark["group"], mark["scene"], mark["tag"], mark["slot"], side, *owner)


def _layers(row, near, side):
    art = strength(near, row[side])
    wing = max(near[k]["wing"] for k in ("pictures", "other"))
    if art in ("empty", "middle", "faint"):
        return "bare", wing
    if art == "sparse":
        return ("low" if wing < 96 else "thin"), wing
    return "art", wing


def segments(report, *, peak_score=3000, sum_score=12000):
    """Yield all intervals. Scores only set review priority, never establish ownership.

    The parent entrance analysis already splits a reset, gap, 4:3 return,
    direction change of the side, camera, slot and previous owner. Reuse
    those boundaries so no threshold can bridge separate submissions.
    """
    if peak_score < 0 or sum_score < 0:
        raise ValueError("scores must be nonnegative")
    nearby = {(x["field"], x["tag"], x["side"]): x for x in report["neighbors"]}
    marks = {}
    for section in ("shadows", "handoffs"):
        for row in report[section]:
            if section == "handoffs" and row["nearby"]:
                continue
            for side in ("left", "right"):
                if not row[side]:
                    continue
                key = _identity(row, section, side), row["field"]
                if key in marks:
                    raise ValueError("duplicate shadow field")
                marks[key] = row

    for window in candidates(report):
        side = window["side"]
        identity = _identity(window, window["section"], side)
        detail = []
        for field in range(window["begin"], window["end"] + 1):
            row = marks[identity, field]
            near = nearby[field, row["tag"], side]
            kind, wing = _layers(row, near, side)
            detail.append((kind, row, wing, row[side] * row["peak"]))
        common = {k: window[k] for k in ("section", "group", "scene", "tag", "slot", "side",
                                         "previous", "prior_slot", "change", "direction",
                                         "first", "last", "maximum", "total", "follows_in_plain")}
        common.update(start=window["begin"], stop=window["end"], length=window["fields"])
        for level, batch in groupby(detail, key=lambda item: item[0]):
            part = list(batch)
            first, last = part[0][1], part[-1][1]
            _, focus, wing, value = max(part, key=lambda item: item[3])
            mass = sum(item[3] for item in part)
            lost = [x["field"] for _, x, _, _ in part if x["verdict"] == "lost_owner"]
            # A nearby effect cannot excuse the disappearance of a known owner.
            priority = bool(lost) or (level != "art" and (value >= peak_score or mass >= sum_score))
            yield dict(**common, level=level, begin=first["field"], end=last["field"],
                       lo=first["clock"], hi=last["clock"], fields=len(part),
                       focus=focus["field"], clock=focus["clock"], area=focus[side],
                       peak=focus["peak"], wing=wing, verdict=focus["verdict"],
                       lost_owner_fields=len(lost), first_lost=lost[0] if lost else None,
                       value=value, mass=mass, watch=int(priority))


def export(reports, dst, **options):
    """Write a row for every part, even when every score is below the cutoff."""
    totals = Counter()
    writer = None
    for report in reports:
        totals["paths"] += 1
        meta = {k: report[k] for k in ("source", "edition", "n", "receipt")}
        for row in segments(report, **options):
            record = {**meta, **row}
            if writer is None:
                writer = csv.DictWriter(dst, list(record))
                writer.writeheader()
            writer.writerow(record)
            totals["segments"] += 1
            totals[row["section"]] += 1
            totals["fields"] += row["fields"]
            totals["watch"] += row["watch"]
            totals["lost_owner_fields"] += row["lost_owner_fields"]
    if not totals["paths"]:
        raise ValueError("empty input")
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="review.jsonl from baked_edges --neighbors")
    parser.add_argument("out", type=Path, help="CSV including covered intervals and review flags")
    parser.add_argument("--peak-score", type=int, default=3000, help="single-field review score")
    parser.add_argument("--sum-score", type=int, default=12000, help="accumulated review score")
    args = parser.parse_args()
    part = args.out.with_suffix(args.out.suffix + ".part")
    if args.report.resolve() in (args.out.resolve(), part.resolve()):
        parser.error("use separate output")
    if min(args.peak_score, args.sum_score) < 0:
        parser.error("scores must be nonnegative")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open() as src, part.open("x", newline="") as dst:
        try:
            totals = export((json.loads(line) for line in src), dst,
                            peak_score=args.peak_score, sum_score=args.sum_score)
        except BaseException:
            part.unlink()
            raise
    part.replace(args.out)
    print(dict(totals))


if __name__ == "__main__":
    main()
