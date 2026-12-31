"""Detect a premature side appearance even if part of the unit crosses the old aperture.

Follow one actual instance through an exposure, a measured absence, and
its subsequent return. A moving camera can cross the tip of a weapon and
leave again, so neither a stationary prefix nor a completely empty centre
is required. A middle witness is a lower bound until both views are redrawn.
"""
import argparse
from collections import defaultdict
from itertools import groupby
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from baked_entrance import cached
from baked_guard import Guard, environment
from baked_mounts import reference
from baked_partial_entrance import describe, evaluate, sample_pair
from baked_review import check, digest


def segments(points, clocks):
    """Separate instance lifetimes and camera visits before asking about exposure."""
    grouped = defaultdict(list)
    for point in points:
        check(point.field in clocks, "missing actor clock")
        grouped[point.identity()].append(point)
    for group in grouped.values():
        current = []
        for point in sorted(group, key=lambda p: p.field):
            if current:
                prev = current[-1].field
                check(prev != point.field, "duplicate actor sample")
                g, j, t = clocks[prev]
                a, b, u = clocks[point.field]
                if point.field != prev + 1 or (g, j) != (a, b) or u < t:
                    yield current
                    current = []
            current.append(point)
        if current:
            yield current


def state(point):
    if point.absent():
        return "empty"
    if point.mode == 1:
        return "unknown"
    return "visible"


def location(point, threshold):
    # The fast pass may skip an entirely central body (mode 1).
    # Its anchor is known, but its visibility needs an exact redraw.
    visibility = state(point)
    if visibility != "empty" and abs(point.x) < threshold:
        return "inside"
    if visibility != "visible":
        return visibility
    return "left" if point.x < 0 else "right"


def exit_turns(points, clocks, *, minimum=4, gap=6, threshold=300, drift=16):
    """Catch a remnant sliding back into the margin at the end of a fly-by."""
    check(minimum > 0 and gap > 0 and threshold > 0 and drift > 0, "invalid exit limits")
    for track in segments(points, clocks):
        streaks = [(label, list(block)) for label, block in
                   groupby(track, lambda p: location(p, threshold))]
        for i in range(len(streaks) - 2):
            (before, _), (side, wing), (after, empty) = streaks[i:i + 3]
            if before != "inside" or side not in ("left", "right") or after != "empty":
                continue
            if len(empty) < gap or len(wing) <= minimum:
                continue
            farthest = max(range(len(wing)), key=lambda j: (abs(wing[j].x), j))
            apex = wing[farthest]
            tail = wing[farthest + 1:]
            dx = abs(apex.x) - abs(wing[-1].x)
            if dx < drift or len(tail) < minimum:
                continue
            if not any(p.mode == 2 or p.pixels.edges for p in tail):
                continue
            yield dict(describe(tail, clocks), side=side, dx=dx, empty=len(empty),
                       apex=apex.field, apex_clock=clocks[apex.field][2])


def turns(points, clocks, *, minimum=4, gap=6, threshold=300, jump=120):
    """Look for an exposed approach ending in a single-step transfer.

    The empty interval precedes the visit in this case. The first centre
    sample belongs to the transfer, never to the area comparison. Do not
    assume that a positive middle witness rules out a large marginal gain.
    """
    check(minimum > 0 and gap > 0 and threshold > 0 and jump > 0, "invalid transfer limits")

    for track in segments(points, clocks):
        streaks = [(label, list(block)) for label, block in
                   groupby(track, lambda p: location(p, threshold))]
        for i in range(len(streaks) - 2):
            (before, empty), (side, visit), (after, returned) = streaks[i:i + 3]
            if before != "empty" or side not in ("left", "right") or after != "inside":
                continue
            if len(empty) < gap or len(visit) < minimum:
                continue
            first = returned[0]
            step = abs(first.x - visit[-1].x)
            if step < jump or not any(p.mode == 2 or p.pixels.edges for p in visit):
                continue
            event = describe(visit, clocks)
            event.update(before=before, empty_before=len(empty), side=side, step=step,
                         center_unmeasured=first.mode == 1,
                         returned=first.field, return_clock=clocks[first.field][2],
                         dx=max(p.x for p in visit) - min(p.x for p in visit))
            yield event


def interrupted(points, clocks, *, minimum=4, gap=6, threshold=300):
    """Find visits to the margin followed by a real break before the next appearance."""
    check(minimum > 0 and gap > 0 and threshold > 0, "invalid interruption limits")
    for track in segments(points, clocks):
        streaks = [(label, list(block)) for label, block in groupby(track, state)]
        for i in range(len(streaks) - 2):
            (label, visit), (middle, empty), (after, returned) = streaks[i:i + 3]
            if (label, middle, after) != ("visible", "empty", "visible"):
                continue
            if len(visit) < minimum or len(empty) < gap:
                continue
            side = 1 if visit[0].x >= 0 else -1
            if not all(p.x * side >= threshold for p in visit):
                continue
            if not any(p.mode == 2 or p.pixels.edges for p in visit):
                continue
            first = returned[0]
            event = describe(visit, clocks)
            event.update(before=streaks[i - 1][0] if i else "start", empty=len(empty),
                         returned=first.field, return_clock=clocks[first.field][2],
                         reaches_center=any(abs(p.x) < threshold for p in returned),
                         dx=max(p.x for p in visit) - min(p.x for p in visit))
            yield event


def measure(events, wide, plain):
    """Decide by field against the original, keeping its entire measured contribution."""
    for event in events:
        comparison = evaluate(event, wide, plain)
        points = comparison["fields"]
        significant = [s for s in points if s["power"] >= 8 and s["increment"] >= 64
                       and s["left"] + s["right"] >= 64 and s["wide"] >= 3 * s["plain"]]
        check(len(significant) == comparison["stronger"], "paired count mismatch")
        if "step" in event:
            field = event["returned"]
            center = evaluate(dict(event, start=field, end=field, count=1), wide, plain)["peak"]
            event = dict(event, center=center)
        yield dict(event, increased=len(significant), original_empty=comparison["missing_in_plain"],
                   original_peak=max(s["plain"] for s in points),
                   maximum=comparison["strongest"], comparison=comparison)


def inspect(cmd, env, folder, files, row, points, clocks, *, transfer=False, exit_turn=False, **settings):
    check(not (transfer and exit_turn), "choose one entrance diagnostic")
    find = turns if transfer else exit_turns if exit_turn else interrupted
    visits = list(find(points, clocks, **settings))
    if not visits:
        return []
    fields = {f for v in visits for f in range(v["start"], v["end"] + 1)}
    if transfer:
        fields.update(v["returned"] for v in visits)
    return list(measure(visits, *sample_pair(cmd, env, folder, files, row, fields)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("sim", "media", "receipt"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--bootstrap", type=Path, nargs="+", required=True)
    parser.add_argument("--minimum", type=int, default=4)
    parser.add_argument("--gap", type=int, default=6)
    parser.add_argument("--threshold", type=int, default=300)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--transfer", action="store_true",
                       help="check for an empty interval before the visit and a sudden move inside")
    group.add_argument("--exit-turn", action="store_true",
                       help="check for a reversal near the end of a visible exit")
    args = parser.parse_args()
    args.sim, args.media = args.sim.resolve(), args.media.resolve()
    args.bootstrap = [p.resolve() for p in args.bootstrap]
    src = args.receipt.resolve().parent
    raw = args.receipt.read_bytes()
    row = json.loads(raw)
    cmd, files, _ = reference(args, Guard(args), src, row)
    points, clocks = cached(src, row)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        env = environment(row["inputs"], args.media, folder)
        env["VOICE_LAG"] = str(row["inputs"]["delay"])
        events = inspect(cmd, env, folder, files, row, points.values(), clocks,
                         minimum=args.minimum, gap=args.gap, threshold=args.threshold,
                         transfer=args.transfer, exit_turn=args.exit_turn)
    print(json.dumps(dict(edition=row["edition"], n=row["n"], receipt=digest(raw), visits=events)))


if __name__ == "__main__":
    main()
