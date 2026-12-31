"""Find consecutive fields where a shadow may precede its owner in 16:9.

Use the raw, per-path --neighbors report.  A weak trace, a slash and a
strong picture can belong to the same entrance. Do not split a run just
because the kind of foreground changes. Preserve one-field events, the
4:3 boundary, and the first strong field for inspection. A high score is
a reason to replay the interval, never authorization to change a track.
"""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

from baked_shadow_sight import findings


def windows(rows):
    """Group sightings within a single replay; yield no intervals for 4:3 alone."""
    streams = defaultdict(list)
    identity = ("section", "group", "scene", "tag", "slot", "side")
    for row in rows:
        streams[tuple(row[k] for k in identity)].append(row)
    for values in streams.values():
        values.sort(key=lambda x: x["field"])
        start = 0
        for i in range(1, len(values) + 1):
            prev = values[i - 1]
            after = values[i] if i < len(values) else None
            if after and prev["field"] == after["field"]:
                raise ValueError("duplicate shadow field on the same track and side")
            joint = (after is not None and after["field"] == prev["field"] + 1
                     and prev["clock"] <= after["clock"] <= prev["clock"] + 1)
            if joint and after["change"] == prev["change"]:
                continue
            block = values[start:i]
            start = i
            if prev["change"] == "baseline":
                continue
            first = block[0]
            paired = bool(joint and after["change"] == "baseline")
            power = [x["area"] * x["peak"] for x in block]
            best = block[power.index(max(power))]
            kinds = Counter(r["review"] for r in block)
            # Interlaced fields can differ slightly. Compare the first and
            # last clock instead of counting every small field reversal.
            lo = max(x["area"] for x in block if x["clock"] == first["clock"])
            hi = max(x["area"] for x in block if x["clock"] == prev["clock"])
            change = hi - lo
            direction = "growing" if change > 0 else "shrinking" if change < 0 else "level"
            yield dict({k: first[k] for k in identity}, change=first["change"],
                       first=first["clock"], last=prev["clock"],
                       begin=first["field"], end=prev["field"], fields=len(block),
                       direction=direction, growth=change, follows_in_plain=int(paired),
                       focus=best["field"], clock=best["clock"], area=best["area"],
                       peak=best["peak"], maximum=max(power), total=sum(power),
                       **{k: kinds[k] for k in ("empty", "faint", "middle", "sparse", "transition", "art")})


def candidates(report):
    # A camera handoff may have more than one earlier owner for the same
    # visible mark, e.g. two outgoing tracks for SP 197 at field 770.
    # Keep both transitions, but count the physical shadow only once in
    # the shadows stream. No handoff is joined to another prior slot.
    for row in windows(findings(dict(report, handoffs=[]))):
        yield dict(row, previous=None, prior_slot=None)
    transitions = defaultdict(list)
    for item in report["handoffs"]:
        if not item["nearby"]:
            transitions[item["previous"], item["prior_slot"]].append(item)
    for (previous, slot), items in transitions.items():
        subset = dict(report, shadows=[], handoffs=items)
        for row in windows(findings(subset)):
            yield dict(row, previous=previous, prior_slot=slot)


def export(reports, dst):
    totals = Counter()
    writer = None
    for report in reports:
        totals["paths"] += 1
        meta = {k: report[k] for k in ("source", "edition", "n", "receipt")}
        for row in candidates(report):
            result = dict(**meta, **row)
            if writer is None:
                writer = csv.DictWriter(dst, list(result))
                writer.writeheader()
            writer.writerow(result)
            totals["fields"] += row["fields"]
            totals[row["direction"]] += 1
    if not totals["paths"]:
        raise ValueError("empty input")
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="review.jsonl from baked_edges --neighbors")
    parser.add_argument("out", type=Path, help="one CSV row per run")
    args = parser.parse_args()
    part = args.out.with_suffix(args.out.suffix + ".part")
    if args.report.resolve() in (args.out.resolve(), part.resolve()):
        parser.error("use separate output")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open() as src, part.open("x") as dst:
        try:
            result = export((json.loads(line) for line in src), dst)
        except BaseException:
            part.unlink()
            raise
    part.replace(args.out)
    print(dict(result))


if __name__ == "__main__":
    main()
