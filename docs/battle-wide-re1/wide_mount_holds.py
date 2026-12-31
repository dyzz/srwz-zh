"""Reviewed mounts beyond the edge, including short stops between moves.

Use the track number in the owning edition's unmodified TWP. The camera
clock can keep advancing while the unit waits. A large model may still
reach the margin even where an earlier displacement clears smaller ones.
"""
import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Hold:
    file: int
    sequence: int
    actor: int
    start: int
    first: int
    through: int
    end: int
    push: int

    def __post_init__(self):
        if (self.file <= 0 or self.sequence < 0 or self.actor <= 0
                or not 0 <= self.start <= self.first <= self.through <= self.end
                or not self.push):
            raise ValueError(f"invalid unit hold: {self}")

    def legs(self):
        """Do not repeat a clock or insert a zero key between adjacent legs."""
        low, high = self.first, self.through
        if self.start < low:
            yield self.start, low, "out", self.push
            low += 1
        if high == self.first and self.start < self.first and self.end > high:
            raise ValueError(f"single-clock peak with two ramps: {self}")
        if high < self.end:
            if low < high:
                yield low, high - 1, "all", self.push
            yield high, self.end, "in", self.push
        elif low <= high:
            yield low, high, "all", self.push


def held(edition, check=None):
    """Filter only after all windows have been checked for collisions.

    The model test attaches TRB parts explicitly. A prepared attacking
    part may have no child command at all and needs a real scene context.
    Both types use exactly the same bake path and the same track numbers.
    """
    result, modes = {}, {}
    if check not in (None, "scene", "model"):
        raise ValueError(f"unknown mount test {check}")
    with Path(__file__).with_name("wide-mount-holds.csv").open() as f:
        for row in csv.DictReader(f):
            if row["edition"] != edition:
                continue
            hold = Hold(*(int(row[k]) for k in Hold.__annotations__))
            others = result.setdefault(hold.file, [])
            if any(item.sequence == hold.sequence and item.actor == hold.actor
                   and item.start <= hold.end and hold.start <= item.end for item in others):
                raise ValueError(f"duplicate unit hold: {hold}")
            others.append(hold)
            mode = row.get("check", "model")
            if mode not in ("model", "scene"):
                raise ValueError(f"invalid mount test {mode}")
            modes[hold] = mode
    out = {}
    for n, items in result.items():
        group = tuple(h for h in items if not check or modes[h] == check)
        if group:
            out["TWP", n] = group
    return out


# The first unit in these TRICMN 2 cameras waits outside the frame
# during the second pilot's line. Its small green parts can reach the
# right edge even though the origin is at x=536. The two cameras have
# different track numbers in the unmodified file. All editions use SP's
# movement table for these shared scripts.
COMMON_HOLDS = (Hold(2, 8, 3, 154, 154, 157, 164, 80),
                Hold(2, 12, 4, 154, 154, 157, 164, 80))


def with_holds(rows, holds, archive="TWP"):
    """The wider clearance can extend a scan result on the same side.
    push_at uses the larger of the two movements at each clock.
    """
    result = list(rows)
    for hold in holds:
        key = archive, hold.file, 2, hold.sequence, hold.actor
        for r in result:
            if r[:5] == key and r[5] <= hold.end and r[6] >= hold.start and r[8] * hold.push <= 0:
                raise ValueError(f"opposite directions for {hold}")
        result.extend((*key, *leg) for leg in hold.legs())
    return sorted(result)

