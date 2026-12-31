"""Find and recheck unaccompanied defending shadows in the added picture.

    python3 -m baked_shadow_timing review.jsonl results.json --strict

Use baked_edges with the appropriate three-target roster. Also run the
original roster. The first pass locates suspect fields. The paired test
covers the complete return of the actor and shadow to the picture.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from baked_compare import display_support
from baked_rear_ground import detached
from baked_review import check


def render_fields(calls, intervals, *, adaptive=True):
    """Return offline render fields for a dispatch window, including its tail.

    Live display begins one field after dispatch. Offline stills are indexed
    by dispatch. A previous image can supply rows for three more displays,
    even after the camera or the last TWP submission has ended. Request those
    stills too, then compare both widths. A potential contribution is not
    evidence of a difference. Never truncate the tail at a camera cut.
    """
    targets = display_support(calls, intervals, adaptive=adaptive)
    check(targets, "no dispatch in shadow window")
    return sorted(t - 1 for t in targets)


def turn_fields(calls, intervals, stats, *, adaptive=True):
    """Return (renderable, beyond_turn). Never count unavailable fields as identical."""
    calls, intervals = list(calls), list(intervals)
    first, last = stats["first"], stats["last"]
    check(0 <= first <= last and stats["frames"] == last - first + 1,
          "missing or disjoint weapon turn")
    core = render_fields(calls, intervals, adaptive=False)
    check(first <= core[0] and core[-1] <= last, "dispatch outside weapon turn")
    fields = render_fields(calls, intervals, adaptive=adaptive)
    return [f for f in fields if f <= last], [f for f in fields if f > last]


def review(rows):
    """Leave every distinct route visible even if the source TWP is shared."""
    seen = set()
    alarms = []
    counts = Counter()
    for row in rows:
        key = (row["edition"], row["n"], row["source"], row["receipt"])
        check(key not in seen, "duplicate measured path")
        seen.add(key)
        counts.update(paths=1, compared=len(row["shadows"]))
        for mark in detached(row):
            alarms.append(dict(edition=key[0], weapon=key[1], source=key[2], receipt=key[3],
                               script=row["weapon"], **mark))
            counts.update(leads=1, rear=int(mark["member"] != 0))
    check(seen, "no paths")
    return dict(counts=counts, leads=sorted(alarms, key=lambda x: -x["mass"]))


def first_paint(trace):
    """One consecutive run of (field, scene clock, shadow area, owner area).

    These are *visible* pixels after layer subtraction. A multi-field held
    clock may contain a change of owner visibility within that clock.
    """
    first_ground = first_body = previous = None
    ahead = []
    for field, tick, shadow, body in trace:
        check(min(field, tick, shadow, body) >= 0, "negative measurement")
        if previous is not None:
            check(field == previous[0] + 1 and tick - previous[1] in (0, 1), "cut or gap in measured run")
        now = (field, tick)
        if shadow and first_ground is None:
            first_ground = now
        if body and first_body is None:
            first_body = now
        if shadow and first_body is None:
            ahead.append((field, tick, shadow))
        previous = now
    check(previous is not None, "empty measured run")
    return dict(shadow=first_ground, actor=first_body, early_fields=len(ahead),
                early_clocks=len({p[1] for p in ahead}), largest=max((p[2] for p in ahead), default=0))


def confirm(before, after, *, expected_entry=True):
    """Require matching field/clock pairs, the same entry and a visible post-entry shadow."""
    a, b = list(before), list(after)
    check([r[:2] for r in a] == [r[:2] for r in b], "different sample ranges")
    old, new = first_paint(a), first_paint(b)
    check(old["early_fields"] > 0, "old issue not reproduced")
    check(new["early_fields"] == 0, "ground still precedes the actor")
    check(old["actor"] == new["actor"], "entry shifted")
    if expected_entry:
        check(new["actor"] is not None, "actor never arrived")
        check(any(body and ground for _, _, ground, body in b), "missing legitimate shadow")
    return old, new


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--strict", action="store_true")
    args = p.parse_args()
    check(args.source.resolve() != args.out.resolve(), "separate input and output")
    h = sha256()

    def rows():
        with args.source.open("rb") as f:
            for line in f:
                h.update(line)
                yield json.loads(line)

    report = review(rows())
    report["input_sha256"] = h.hexdigest()
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(dict(report["counts"]))
    return int(args.strict and bool(report["leads"]))


if __name__ == "__main__":
    raise SystemExit(main())
