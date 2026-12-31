"""Find early appearances in the two new margins of a wide battle.

Read the actual mounted actors measured by the renderer. In contrast to an
isolated re-entry, an actor may already be visible when a cut starts, or may
wait through dialogue before moving into the picture. Keep both kinds of
intervals, including unknown boundaries and continuous, ordinary entrances.
No weapon index, patch table, or simulated clock rate is used for detection.
"""
from collections import defaultdict
import gzip

from baked_projection import spans
from baked_reentry import decode
from baked_review import check, digest


def cached(source, row):
    """Use only complete, sealed root and body observations from one run."""
    cfg = row["inputs"]
    check(row["end"] == 1 and cfg["format"] == 23 and cfg.get("edge_cache")
          and cfg.get("ground"), "need a complete wide run with edge measurements")

    def read(name):
        key = name + ".csv.gz"
        raw = (source / key).read_bytes()
        check(digest(raw) == row["artifacts"][key], f"changed {key}")
        return gzip.decompress(raw)

    clocks = spans(read("roots"))
    return decode(read("bodies"), clocks, row["frames"]), clocks


def boundary(point):
    if point.absent():
        return "empty"
    if point.pixels.middle:
        return "inside"
    return "unknown"


def runs(points, clocks):
    """Find all edge-only runs, with explicit evidence on each side."""
    groups = defaultdict(list)
    for p in points.values():
        groups[p.identity()].append(p)

    def gap(a, b):
        g, j, t = clocks[a.field]
        u, v, w = clocks[b.field]
        if (g, j) != (u, v) or w < t:
            return "cut"
        if b.field != a.field + 1:
            return "gap"
        return None

    for group in groups.values():
        group.sort(key=lambda p: p.field)
        i = 0
        while i < len(group):
            if not group[i].edge():
                i += 1
                continue
            start = i
            i += 1
            while i < len(group) and group[i].edge() and not gap(group[i-1], group[i]):
                i += 1
            before = ("start" if not start else gap(group[start-1], group[start])
                      or boundary(group[start-1]))
            after = ("end" if i == len(group) else gap(group[i-1], group[i])
                     or boundary(group[i]))
            yield before, group[start:i], after


def _pause(items, clocks):
    """Longest stationary interval and longest wait, measured in fields."""
    anchor = 0
    same = 0
    stop = frozen = 1
    for i, p in enumerate(items):
        a = items[anchor]
        if abs(a.x - p.x) > 3 or abs(a.y - p.y) > 3:
            anchor = i
        stop = max(stop, i - anchor + 1)
        if clocks[items[same].field] != clocks[p.field]:
            same = i
        frozen = max(frozen, i - same + 1)
    return stop, frozen


def _sides(items, clocks):
    """Keep every uninterrupted contribution on each side of the same actor.

    A cut can submit different parts of one object at opposite edges. The
    renderer reports one intensity for the field, so rank each side by its
    own area and leave the field intensity explicitly labelled as shared.
    """
    for side in ("left", "right"):
        i = 0
        while i < len(items):
            if not getattr(items[i].pixels, side):
                i += 1
                continue
            start = i
            while i < len(items) and getattr(items[i].pixels, side):
                i += 1
            part = items[start:i]
            peak = max(part, key=lambda p: getattr(p.pixels, side))
            a, b = part[0].field, part[-1].field
            yield dict(side=side, start=a, stop=b, fields=len(part),
                       first=clocks[a][2], last=clocks[b][2],
                       peak=peak.field, t=clocks[peak.field][2],
                       area=getattr(peak.pixels, side), field_power=peak.pixels.power)


def describe(points, clocks):
    """Keep the peak and the first visible field separately for direct replay."""
    for before, items, after in runs(points, clocks):
        first, last = items[0], items[-1]
        peak = max(items, key=lambda p: p.pixels.edges * p.pixels.power)
        group, scene, t = clocks[peak.field]
        stopped, frozen = _pause(items, clocks)
        if before == "empty" and after == "empty":
            kind = "flash"
        elif before == "inside":
            kind = "exit" if after != "inside" else "between"
        elif after == "inside":
            kind = "entry"
        elif after == "empty":
            kind = "vanish"
        else:
            kind = "margin"
        yield dict(group=group, scene=scene, tag=peak.tag, node=peak.node, slot=peak.slot,
                   role=peak.role, member=peak.member, kind=peak.kind, event=kind,
                   before=before, after=after, start=first.field, stop=last.field,
                   first=clocks[first.field][2], last=clocks[last.field][2], fields=len(items),
                   t=t, peak=peak.field, side="left" if peak.pixels.left >= peak.pixels.right else "right",
                   left=peak.pixels.left, right=peak.pixels.right,
                   sides=list(_sides(items, clocks)),
                   area=peak.pixels.edges, power=peak.pixels.power, x=peak.x, y=peak.y,
                   span_x=round(max(p.x for p in items)-min(p.x for p in items), 3),
                   span_y=round(max(p.y for p in items)-min(p.y for p in items), 3),
                   stopped=stopped, frozen=frozen,
                   integrated=sum(p.pixels.edges * p.pixels.power for p in items))


def for_review(points, clocks):
    """Flag edge fragments at a cut and a return shortly after a flash.

    A fragment can be dim for its entire lifetime. Consider the order of
    events before filtering on size. A fast return counts only if every
    intervening field witnesses the same actor absent in the same shot.
    Neither label is evidence that the animation needs editing.
    """
    last = {}
    for event in describe(points, clocks):
        actor = tuple(event[k] for k in ("tag", "node", "kind", "role", "member", "slot"))
        previous = last.get(actor)
        last[actor] = event
        reason = ""
        if event["event"] == "vanish" and event["before"] in ("start", "gap", "cut"):
            reason = "opening_fragment"
        elif (event["event"] == "entry" and event["before"] == "empty" and previous
              and previous["event"] in ("flash", "vanish")
              and 1 <= event["start"] - previous["stop"] - 1 <= 12
              and {s["side"] for s in event["sides"]} & {s["side"] for s in previous["sides"]}):
            a, b = previous["stop"], event["start"]
            if (all((p := points.get((f, actor))) is not None and p.absent()
                    for f in range(a + 1, b))
                    and all(clocks[i][:2] == clocks[i + 1][:2] and clocks[i][2] <= clocks[i + 1][2]
                            for i in range(a, b))):
                reason = "return_after_flash"
        yield dict(event, review=reason)
