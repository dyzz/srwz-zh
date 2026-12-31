"""Recheck all rear slots after a move, including layers occluded in the source.

A single shadow can cover another one. The contribution of each draw in
the original composite is not a bound on its contribution after the edit.
Keep both detectors and compare the whole stack at a given camera clock.
"""
from collections import defaultdict

from baked_rear_ground import detached
from baked_shadow_boundary import boundary_alerts as fringe, boundary_side
from baked_review import check


def location(row):
    """Use logical members, not variable script offsets, across revisions."""
    return row["group"], row["scene"], row["slot"], row["member"], row["side"]


def boundary_alerts(report):
    """Return each interval once. Never hide an independent rear slot."""
    rows = {(q["field"], q["tag"]): q for q in report["shadows"]}
    check(len(rows) == len(report["shadows"]), "duplicate field and tag")
    alerts = list(fringe(report))
    for a in alerts:
        a["origin"] = "fringe"
    for a in detached(report):
        if a["member"] == 0:
            continue
        same = [b for b in alerts if location(b) == location(a) and b["tag"] == a["tag"]
                and b["begin"] <= a["end"] and a["begin"] <= b["end"]]
        if same:
            check(len(same) == 1 and same[0]["begin"] <= a["begin"] <= a["end"] <= same[0]["end"],
                  "inconsistent overlapping intervals")
            same[0]["origin"] = "both"
            continue
        best = rows[a["focus"], a["tag"]]
        a.update(flash=False, plain=best["plain"], middle=best["middle"],
                 verdict=best["verdict"], origin="detached")
        alerts.append(a)
    yield from sorted(alerts, key=lambda q: (q["scene"], q["begin"], q["slot"], q["tag"]))


def newly_visible(before, after):
    """Identify strong lone shadows appearing in a previously covered slot.

    The comparison is by group, camera, clock and field. Tag offsets can
    change with any earlier track in the same script, even if the body is
    unchanged. Keep the identities of the other layers to aid review.
    """
    peers = defaultdict(list)
    for r in before["shadows"]:
        peers[r["group"], r["scene"], r["clock"], r["field"]].append(r)
    active = {(r["field"], r["tag"]): r for r in after["shadows"]}
    for a in boundary_alerts(after):
        row = active[a["focus"], a["tag"]]
        prior = peers[row["group"], row["scene"], row["clock"], row["field"]]
        side = a["side"]
        own = [r for r in prior if r["slot"] == row["slot"] and r["member"] == row["member"]]
        layers = [r for r in prior if r["slot"] != row["slot"] and r[side]]
        score = lambda r: r[side] * r["peak"]
        yield dict(a, previous=max(map(score, own), default=0), current=score(row),
                   adjacent=sorted({r["slot"] for r in layers}),
                   coincident=sorted({r["slot"] for r in layers if abs(r["x"]-row["x"])<1
                                      and abs(r["y"]-row["y"])<1}))


def review_stack(report, moved):
    """Fail a preview with a surviving ownerless shadow from any slot.

    moved contains (field, tag) in the new layout. The report must come
    from a full new composite with both native and wide witnesses.
    """
    check(report["counts"]["detached"] == len(report["shadows"]), "truncated stack")
    check(report["counts"]["submitted"] >= len(moved) and moved, "missing ground submissions")
    failures = list(boundary_alerts(report))
    for r in report["shadows"]:
        if (r["field"], r["tag"]) in moved:
            check(r["left"] + r["right"] + r["middle"] == 0, "selected shadow still visible")
    return failures
