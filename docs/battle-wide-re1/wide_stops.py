"""Reviewed holds at the two ends of a shot.

A camera may remain on its first or last clock after the script stops
advancing. An off-screen run can therefore be a single clock long and still
last dozens of fields. For these reviewed runs only, ease a ground mark and
its optional mounted actor together. Clock numbers and track numbers are
those of the original TWP of the edition that owns the data.
"""
import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class Stop:
    file: int
    sequence: int
    shadow: int
    actor: int  # zero if only the mark needs moving
    edge: str
    last: int
    full: int  # nearest clock to the action at which it must be wholly clear
    ramp: int  # number of clocks in the transition, including full
    x: int  # rounded anchor position in GS space, before any displacement
    push: int  # displacement in scene units

    def __post_init__(self):
        if (self.file <= 0 or self.sequence < 0 or self.shadow < 0 or self.actor < 0
                or not (self.shadow or self.actor) or self.actor == self.shadow
                or self.edge not in ("in", "out") or not 0 <= self.full <= self.last
                or self.ramp < 1 or not 0 <= self.near <= self.last
                or abs(self.x) <= 320 or self.push * self.x <= 0):
            raise ValueError(f"invalid hold: {self}")

    @property
    def near(self):
        return self.full + (self.ramp - 1) * (1 if self.edge == "in" else -1)

    @property
    def anchor(self):
        return 0 if self.edge == "in" else self.last

    def legs(self):
        """The ramp includes one full displacement, never a zero clock."""
        if self.edge == "in":
            if self.full:
                yield 0, self.full - 1, "all", self.push
            yield self.full, self.near, "in", self.push
        else:
            yield self.near, self.full, "out", self.push
            if self.full < self.last:
                yield self.full + 1, self.last, "all", self.push

    def shadow_lines(self):
        for first, last, how, far in self.legs():
            step = round(far / (last - first + 1))
            yield first, last, step if how == "out" else far, step if how == "in" else far

    def validate(self, clock, x, zoom):
        """Reject a stale time window, a changed pose or the wrong side."""
        if (clock != self.last or abs(x - self.x) > 1 or zoom <= 0
                or abs(x + zoom * self.push) < 426.667):
            raise ValueError(f"changed boundary for TWP {self.file}/{self.sequence}")


@lru_cache(maxsize=3)
def reviewed(edition):
    result = {}
    with Path(__file__).with_name("wide-stops.csv").open() as f:
        for row in csv.DictReader(f):
            if row["edition"] != edition:
                continue
            item = Stop(*(row[k] if k == "edge" else int(row[k]) for k in Stop.__annotations__))
            others = result.setdefault(item.file, [])
            for earlier in others:
                if earlier.sequence != item.sequence:
                    continue
                shared = {item.shadow, item.actor} & {earlier.shadow, earlier.actor} - {0}
                if shared and (item.edge == earlier.edge or
                               (item.near >= earlier.near if item.edge == "in" else earlier.near >= item.near)):
                    raise ValueError(f"overlapping holds: {item}")
            others.append(item)
    return {n: tuple(items) for n, items in result.items()}


def add_mounts(rows, stops):
    """Append reviewed movement only on tracks without a competing move."""
    out = list(rows)
    for item in stops:
        if not item.actor:
            continue
        key = ("TWP", item.file, 2, item.sequence, item.actor)
        for a, b, how, far in item.legs():
            if any(row[:5] == key and row[5] <= b and row[6] >= a for row in out):
                raise ValueError(f"overlapping unit moves: {item}")
            out.append((*key, a, b, how, far))
    return sorted(out)
