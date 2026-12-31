"""Find a picture that stops horizontally outside the original aperture.

Measure the same isolated actor in two full raster runs, with its draw
enabled and suppressed. A wide-only silhouette can shake vertically when
the subject is parked. Anchor coordinates alone can also stay fixed while
the artwork actually enters, so only comparable rendered bounds are used.
A hit selects a shot for inspection, never an automatic displacement.
"""
from dataclasses import dataclass
from itertools import groupby


@dataclass(frozen=True)
class Measurement:
    field: int
    clock: int
    plain_pixels: int  # any RGB difference on the original aperture
    wide_pixels: int   # number reaching the chosen signal threshold
    left: int = 0
    right: int = 0


@dataclass(frozen=True)
class Pause:
    side: str
    first: int
    last: int
    start: int
    end: int
    left: int
    right: int
    peak_pixels: int


def pauses(measurements, *, width=640, margin=80, min_pixels=8, min_clocks=3,
           fields_per_clock=2, max_span=5):
    """Return maximal stable intervals for a single actor and camera.

    A clock with any plain exposure, a skipped field or a partial pair
    breaks the interval. Long repetitions of one clock count once. Use
    the same intensity threshold across the entire sequence. Overlapping
    intervals are retained if their union would violate the span limit.
    """
    if not (0 < 2 * margin < width and min_pixels > 0 and min_clocks >= 2
            and fields_per_clock >= 1 and max_span >= 0):
        raise ValueError("invalid aperture or hold thresholds")
    results = []
    window = []
    previous = None
    for clock, group in groupby(measurements, key=lambda q: q.clock):
        pair = list(group)
        if clock < 0:
            raise ValueError("negative clock")
        contiguous = True
        for q in pair:
            if q.field < 0 or (previous is not None and q.field <= previous):
                raise ValueError("unordered field")
            if (q.plain_pixels < 0 or q.wide_pixels < 0
                    or (q.wide_pixels and not 0 <= q.left <= q.right < width)):
                raise ValueError("invalid measured bounds")
            if previous is not None and q.field != previous + 1:
                if q is pair[0]:
                    window.clear()
                else:
                    contiguous = False
            previous = q.field
        if (not contiguous or len(pair) < fields_per_clock or
                any(q.plain_pixels or q.wide_pixels < min_pixels for q in pair)):
            window.clear()
            continue
        if all(q.right < margin for q in pair):
            side = "left"
        elif all(q.left >= width - margin for q in pair):
            side = "right"
        else:
            window.clear()
            continue
        if window and (window[-1][0] != side or window[-1][1] + 1 != clock):
            window.clear()
        window.append((side, clock, pair))
        while window:
            flat = [q for _, _, block in window for q in block]
            lo = min(q.left for q in flat)
            hi = max(q.right for q in flat)
            if max(q.left for q in flat) - lo <= max_span and hi - min(q.right for q in flat) <= max_span:
                break
            window.pop(0)
        if len(window) >= min_clocks:
            result = Pause(side, flat[0].clock, clock, flat[0].field, flat[-1].field,
                           lo, hi, max(q.wide_pixels for q in flat))
            if results and results[-1].start == result.start:
                results.pop()
            results.append(result)
    return results


def paired(wide, plain):
    """Adapt per-field (clock, full hash, isolated hash, deltas) records.

    Deltas contain peak channel difference and bounding boxes measured at
    thresholds 1, 8 and 24. The raw 4:3 mask is intentionally checked at
    threshold 1 to avoid discarding weak but legitimate visible art.
    """
    if not wide or wide.keys() != plain.keys():
        raise ValueError("need both apertures for every field")
    for key in sorted(wide, key=int):
        t, _, _, w = wide[key]
        u, _, _, p = plain[key]
        if t != u:
            raise ValueError("unmatched camera clock")
        count, *box = w[2]
        if len(box) != (4 if count else 0):
            raise ValueError("malformed wide mask")
        yield Measurement(int(key), t, p[1][0], count, *box[:2])
