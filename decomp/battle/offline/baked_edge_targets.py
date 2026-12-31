"""Screen actor traces for a pause within a longer entrance or departure.

The coarse captures store actor origins and side-specific pixel counts.
A candidate here needs a paired raster measurement (baked_edge_pause) to
tell motion within an animation, such as an explosion, from a parked sprite.
"""
from dataclasses import dataclass
from itertools import groupby


@dataclass(frozen=True)
class Candidate:
    side: str
    first: int
    last: int
    start: int
    end: int
    x_min: float
    x_max: float
    peak: int


def intervals(event, *, min_clocks=3, min_fields=2, min_power=8, min_area=8,
              max_motion=3.0):
    """Return maximal consecutive runs within the absolute motion bound.

    A span is measured across the whole candidate, never by discarding
    sub-pixel steps individually.  The surrounding motion of the actor
    outside the span is immaterial.  Long repeats count as one clock.
    """
    if min_clocks < 2 or min_fields < 1 or min_power < 1 or min_area < 1 or max_motion < 0:
        raise ValueError("invalid screening thresholds")
    start, end = event["start"], event["end"]
    samples = event["comparison"]["fields"]
    anchors = [q for q in event["anchors"] if start <= q[0] <= end]
    if not anchors or len(samples) != len(anchors) or end - start + 1 != len(anchors):
        raise ValueError("incomplete trace")
    results, window = [], []
    for i, (a, s) in enumerate(zip(anchors, samples)):
        if s["field"] != start + i or a[0] != s["field"] or a[1] < 0:
            raise ValueError("unpaired fields")
        if (min(s["left"], s["middle"], s["right"], s["plain"], s["power"]) < 0
                or s["wide"] != s["left"] + s["middle"] + s["right"]):
            raise ValueError("invalid pixel counts")
    for t, pairs in groupby(zip(anchors, samples), key=lambda r: r[0][1]):
        pts = list(pairs)
        if len(pts) < min_fields or any(s["plain"] or s["power"] < min_power
                                        or s["middle"] for _, s in pts):
            window.clear()
            continue
        if all(s["left"] >= min_area and not s["right"] for _, s in pts):
            side = "left"
        elif all(s["right"] >= min_area and not s["left"] for _, s in pts):
            side = "right"
        else:
            window.clear()
            continue
        if window and (window[-1][0] != side or window[-1][1] + 1 != t):
            window.clear()
        window.append((side, t, pts))
        while window:
            points = [q for _, _, block in window for q in block]
            lo, hi = min(q[0][2] for q in points), max(q[0][2] for q in points)
            if hi - lo <= max_motion:
                break
            window.pop(0)
        if len(window) >= min_clocks:
            result = Candidate(side, window[0][1], t, points[0][0][0], points[-1][0][0],
                               lo, hi, max(s["wide"] for _, s in points))
            if results and result.start == results[-1].start:
                results.pop()
            results.append(result)
    return results
