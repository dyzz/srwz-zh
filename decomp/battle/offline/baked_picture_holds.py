"""Review short entrances, detached shadows, and returns in baked output.

    python3 -m baked_picture_holds traces.jsonl review.csv

Input is the per-battle JSONL produced by baked_edges with --neighbors.
A nearby texture can be a speed line. It must never count as proof of
ownership. A warning chooses a window for a full, paired replay. It does
not authorize a move. Use layer_counts on the rendered sequence to check
painted pieces and history on comparable measurements of the same shot.
"""

import argparse
from collections import Counter, defaultdict
import csv
import json
import math
from pathlib import Path

from baked_shadow_entrance import candidates


def _runs(marks, max_step):
    """Split on speed, including a held prefix of a fast, legal entry."""
    start = 0
    for n in range(1, len(marks)):
        if abs(marks[n]["x"] - marks[n-1]["x"]) > max_step:
            yield marks[start:n]
            start = n
    yield marks[start:]


def _interesting(marks, side, clocks, score):
    return (len({r["clock"] for r in marks}) >= clocks
            and max(r[side] * r["peak"] for r in marks) >= score)


def _find(marks, side, paired, art, *, min_clocks, min_score, max_step):
    # The shadow itself can exist in 4:3 too. Loss of its former owner
    # always needs a look, even for one weak field against busy art.
    unknown = [m for m in marks if m["verdict"] in ("lost_owner", "alias", "opposite")]
    if unknown:
        yield "owner", marks
        return
    strong = _interesting(marks, side, min_clocks, min_score)
    if strong and any(r["actors"] for r in marks) and not paired:
        # The trace already checked the registered actors' rendered
        # contributions. A strong independent layer cannot undo that test.
        yield "detached", marks
        return
    if strong and not paired and abs(marks[-1]["x"]) <= abs(marks[0]["x"]):
        # The shadow comes back into the margin but never enters 4:3.
        yield "return", marks
        return
    for part in _runs(marks, max_step):
        if _interesting(part, side, min_clocks, min_score):
            yield "held", part
        elif len({m["clock"] for m in part}) >= min_clocks:
            # A faint sliver under a highly visible assembly can be the only
            # ground witness. Use the wing *inside this slow interval*, never
            # the strong legal entry that follows it. This is a positive
            # picture hint only, never proof that a missing actor is present.
            if all(art[m["field"], m["tag"], side] >= min_score for m in part):
                yield "pieces", part


def alerts(report, *, min_clocks=4, min_score=3000, max_step=4):
    """Preserve the scene, owner, physical field and clock of each hit.

    This pass deals with physical shadows. Check handoffs separately with
    baked_shadow_segments, which also keeps the departing actor's identity.
    """
    if (not isinstance(min_clocks, int) or min_clocks < 1 or min_score < 0
            or max_step < 0 or not math.isfinite(max_step) or not math.isfinite(min_score)):
        raise ValueError("invalid hold settings")
    by_field = {}
    for item in report["shadows"]:
        token = item["field"], item["tag"]
        if token in by_field or not math.isfinite(item["x"]):
            raise ValueError("invalid or duplicate ground mark")
        by_field[token] = item
    art = {(m["field"], m["tag"], m["side"]): m["pictures"]["wing"] * m["pictures"]["power"]
           for m in report["neighbors"]}
    for w in candidates(dict(report, handoffs=[])):
        tag, side = w["tag"], w["side"]
        marks = [by_field[f, tag] for f in range(w["begin"], w["end"] + 1)]
        for reason, part in _find(marks, side, w["follows_in_plain"], art, min_clocks=min_clocks,
                                  min_score=min_score, max_step=max_step):
            peak = max(part, key=lambda r: r[side] * r["peak"])
            yield dict(reason=reason, group=w["group"], scene=w["scene"], slot=w["slot"],
                       tag=tag, side=side, begin=part[0]["field"], end=part[-1]["field"],
                       first=part[0]["clock"], last=part[-1]["clock"], focus=peak["field"],
                       score=peak[side] * peak["peak"],
                       picture_floor=min(art[r["field"], r["tag"], side] for r in part),
                       plain_follows=w["follows_in_plain"],
                       lost=sum(r["verdict"] == "lost_owner" for r in part))


def layer_counts(frames, visible, side, first, last, *, bank=2):
    """Measure all contributing edge tracks at each required script clock.

    Pass in the player's frame iterator and Endpoints.visible. The sum
    counts contributions, not unique RGB pixels. Never infer absence from
    one disappearing track, a sparse sample, or a missing camera.
    """
    if side not in (-1, 1) or first < 0 or first > last:
        raise ValueError("invalid window")
    result = {}
    for clock, frame in frames:
        if clock < first:
            continue
        if clock > last:
            break
        if clock != first + len(result):
            raise ValueError("missing or repeated picture clock")
        result[clock] = sum(int(pixels) for edge, layer, *_, pixels in visible(frame)
                            if layer == bank and edge == side)
    if len(result) != last - first + 1:
        raise ValueError("truncated picture window")
    return result


def history(records):
    """Classify (version, observed hit count) for ONE fixed observation.

    Include every build in the period under investigation, even when
    several share one asset. An untested gap must not masquerade as a fix.
    Report every recurrence, even when a subsequent build fixed it again.
    """
    series = list(records)
    if not series:
        raise ValueError("no measurements")
    first = series[0][0]
    if any(type(v) is not int or v != first + j or type(n) is not int or n < 0
           for j, (v, n) in enumerate(series)):
        raise ValueError("incomplete, unordered or invalid measurements")
    seen = active = False
    starts, fixes, returns = [], [], []
    for version, count in series:
        if count and not active:
            (returns if seen else starts).append(version)
            seen = active = True
        elif not count and active:
            fixes.append(version)
            active = False
    return dict(first=starts[0] if starts else None, fixed=fixes, regressions=returns,
                present=active, last=series[-1][0])


def export(reports, dst, **options):
    counts = Counter()
    writer = None
    for report in reports:
        counts["paths"] += 1
        meta = {k: report[k] for k in ("source", "edition", "n", "receipt")}
        for alert in alerts(report, **options):
            row = dict(**meta, **alert)
            if writer is None:
                writer = csv.DictWriter(dst, fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
            counts["alerts"] += 1
            counts[alert["reason"]] += 1
    return counts


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("reports", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--min-clocks", type=int, default=4)
    ap.add_argument("--min-score", type=int, default=3000)
    ap.add_argument("--max-step", type=float, default=4)
    args = ap.parse_args()
    if args.out.resolve() == args.reports.resolve() or (
            args.out.exists() and args.out.samefile(args.reports)):
        ap.error("use a separate CSV for review")
    with args.reports.open() as src, args.out.open("w", newline="") as dst:
        counts = export((json.loads(line) for line in src if line.strip()), dst,
                        min_clocks=args.min_clocks, min_score=args.min_score, max_step=args.max_step)
    print(dict(counts))


if __name__ == "__main__":
    main()
