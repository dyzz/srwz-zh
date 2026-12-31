"""Review rear shadows with a weak native edge, including a single cut.

The previous detector uses a zero-pixel native control.  Rasterization can
leave a few fringe pixels there when the wide view still has a dark patch.
This supplementary screen uses relative area and contrast.  It only queues
observations.  Moving a track requires checking native and wide renders and
any other formations using the same camera, including at adjacent clocks.
"""
from collections import defaultdict
from math import isfinite

from baked_rear_ground import actors
from baked_review import check


def boundary_side(r, *, continuation=False):
    """A one-sided edge with an identified, invisible rear unit in the wide draw."""
    check(all(isfinite(r[k]) for k in ("x", "plain_x")) and
          all(r[k] >= 0 for k in ("left", "right", "middle", "peak", "plain")),
          "invalid edge measurement")
    if r["kind"] != 130 or r["role"] != 1 or r["member"] not in (1, 2):
        return None
    if r["verdict"] not in ("new", "both", "lost_owner"):
        return None
    witness = list(actors(r["actors"]))
    if not witness or any(pixels for _, _, _, pixels in witness):
        return None
    if not any(slot == r["slot"] for _, _, slot, _ in witness):
        return None
    if sum(p for _, _, _, p in actors(r["plain_actors"])) > 32:
        return None
    if bool(r["left"]) == bool(r["right"]):
        return None
    side = "left" if r["left"] else "right"
    # The x coordinate is in scene space. A camera may face the opposite way.
    if abs(r["x"]) <= 320 or r["x"] * r["plain_x"] <= 0:
        return None
    # Enter only on a clear edge. Once anchored, follow the same unseen
    # actor while the fringe is at least as large as either control area.
    factor = 1 if continuation else 4
    if factor * max(r["plain"], r["middle"]) > r[side]:
        return None
    return side


def windows(report, *, continuation=False):
    """Keep the physical track, member, field order, clock and cut boundaries."""
    traces = defaultdict(list)
    seen = set()
    for r in report["shadows"]:
        point = r["field"], r["tag"]
        check(point not in seen, "duplicate shadow observation")
        seen.add(point)
        side = boundary_side(r, continuation=continuation)
        if side:
            key = (r["group"], r["scene"], r["tag"], r["slot"], r["member"], side, r["x"] > 0)
            owners = tuple(sorted((a, slot) for a, _, slot, _ in actors(r["actors"])))
            traces[key, owners].append(r)
    for key, owners in sorted(traces):
        current = []
        for r in sorted(traces[key, owners], key=lambda z: z["field"]):
            if current and (r["field"] != current[-1]["field"] + 1 or
                            r["clock"] - current[-1]["clock"] not in (0, 1)):
                yield key, current
                current = []
            current.append(r)
        if current:
            yield key, current


def boundary_alerts(report):
    """A dark flash in both fields of a cut, or a less intense sustained patch."""
    triggers = {}
    for key, seq in windows(report):
        side = key[5]
        strong = [p for p in seq if p[side] >= 90 and p["peak"] >= 28 and p[side] * p["peak"] >= 9000]
        dark = {p["field"] for p in strong if p["peak"] >= 56}
        flash = any(f + 1 in dark for f in dark)
        if flash or len(strong) >= 6:
            for p in strong:
                triggers[p["field"], p["tag"]] = flash
    if not triggers:
        return
    # A zoom can take the same ownerless shadow across the area cutoff
    # several times. Never switch its visibility on and off on those crossings.
    for key, seq in windows(report, continuation=True):
        group, scene, tag, slot, member, side, positive = key
        strong = [p for p in seq if (p["field"], tag) in triggers]
        if not strong:
            continue
        flash = any(triggers[p["field"], tag] for p in strong)
        best = max(strong, key=lambda p: p[side] * p["peak"])
        yield dict(group=group, scene=scene, tag=tag, slot=slot, member=member, side=side,
                   first=seq[0]["clock"], last=seq[-1]["clock"],
                   begin=seq[0]["field"], end=seq[-1]["field"],
                   onset=strong[0]["clock"], offset=strong[-1]["clock"],
                   focus=best["field"], power=best["peak"], x=best["x"], area=best[side],
                   plain=best["plain"], middle=best["middle"], verdict=best["verdict"],
                   mass=sum(p[side]*p["peak"] for p in seq), bright=len(strong),
                   mirrored=positive == (side == "left"), flash=flash,
                   actors=sorted({a[0] for p in seq for a in actors(p["actors"])}))
