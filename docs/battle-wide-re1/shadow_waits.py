"""Ground marks reviewed with the same camera both with and without the draw.

These may wait in the middle of a shot. The source can move a few GS units
during the wait. The screen-space width depends on the selected member and
the node transform. No new decision is made by the game.
"""
import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class Wait:
    file: int
    sequence: int
    shadow: int
    last: int     # original length minus one
    start: int    # first displaced clock, including approach
    first: int    # first fully displaced clock
    through: int  # last fully displaced clock
    end: int      # last displaced clock, including return
    x: int        # rounded original screen x at first
    width: int    # submitted ground width before the view and node transforms
    push: int     # in scene units

    def __post_init__(self):
        if (self.file <= 0 or self.sequence < 0 or self.shadow <= 0
                or not 0 <= self.start <= self.first <= self.through <= self.end <= self.last
                or abs(self.x) <= 320 or self.width <= 0 or self.x * self.push <= 0):
            raise ValueError(f"invalid ground wait: {self}")

    def lines(self):
        """Consecutive, disjoint segments. One displaced clock is valid."""
        if self.start < self.first:
            count = self.first - self.start + 1
            yield self.start, self.first - 1, round(self.push / count), round(self.push * (count - 1) / count)
        yield self.first, self.through, self.push, self.push
        if self.through < self.end:
            count = self.end - self.through + 1
            yield self.through + 1, self.end, round(self.push * (count - 1) / count), round(self.push / count)

    def check(self, last, clock, x, scale, zoom):
        if (last != self.last or zoom <= 0 or x * self.push <= 0 or abs(x) < 319
                or clock == self.first and abs(x - self.x) > 1):
            raise ValueError(f"changed ground track at {clock}: {self}")
        if self.first <= clock <= self.through:
            inside = abs(x + self.push * zoom) - abs(scale) * self.width / 2
            if inside < 1280 / 3 + 2:
                raise ValueError(f"ground wait still reaches {inside:.1f} at {clock}: {self}")


@lru_cache(maxsize=3)
def waits(edition):
    result = {}
    with Path(__file__).with_name("wide-shadow-waits.csv").open() as f:
        for row in csv.DictReader(f):
            if row["edition"] != edition:
                continue
            item = Wait(*(int(row[k]) for k in Wait.__annotations__))
            others = result.setdefault(item.file, [])
            if any(o.sequence == item.sequence and o.shadow == item.shadow
                   and o.start <= item.end and item.start <= o.end for o in others):
                raise ValueError(f"overlapping ground waits: {item}")
            others.append(item)
    return {key: tuple(entries) for key, entries in result.items()}


def vertically_clear(y, xy, yy):
    """Conservative GS bounds, including shear and vertical wrap.
    The widest submitted strip is 250 by 32. Allow 256 by 64 before
    the node transform, plus two scanlines at either end of the view.
    """
    radius = 128 * abs(xy) + 32 * abs(yy)
    return abs(y) > 114 + radius and abs(y) + radius < 2046


def covered_motion(legs, track, poses):
    """Avoid proposing a second curve over a reviewed moving section.
    The actual painted width is checked separately by baked_edges.py.
    A disjoint stop on the same track still requires a full review.
    """
    if not poses:
        return False
    for clock, x, zoom in poses:
        part = [(a, b, p, q) for _, shadow, a, b, p, q in legs if shadow == track and a <= clock <= b]
        if len(part) != 1:
            return False
        a, b, p, q = part[0]
        shift = p + (q - p) * (clock - a) / max(1, b - a)
        if zoom <= 0 or x * shift <= 0 or abs(x + shift * zoom) < 1280 / 3 + 2:
            return False
    return True


def handled(waits, where, rest):
    """Was the whole stationary interval reviewed on this track?

    A displaced unit can uncover the ground a second time in the automatic
    pass. Its proposed speed-up includes the complete entrance and return.
    Never combine the two curves or mask a second, unreviewed stop.
    """
    matches = [w for w in waits if where == (2, w.sequence, w.shadow)]
    return bool(matches) and len(rest) > 0 and all(
        any(item.first <= clock <= item.through for item in matches) for clock in rest
    )


def add_waits(rows, items):
    out = list(rows)
    for item in items:
        key = ("TWP", item.file, 2, item.sequence, item.shadow)
        if any(r[:5] == key and r[5] <= item.end and item.start <= r[6] for r in out):
            raise ValueError(f"competing ground moves: {item}")
        out.extend((*key, *line) for line in item.lines())
    return sorted(out)
