"""Scope two independent visual checks to exact, reviewed battle data.

A picture and its ground mark can cross the narrow border on different
clocks. Moving the picture may expose the old ground *proposal* even if
no ground pixels survive in the finished sequence. Keep the original
wait table and the paired return separate. An earlier motion, a different
shot or different decoded bytes must still go through ordinary review.
"""
import csv
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from pathlib import Path


@dataclass(frozen=True)
class Return:
    scene: int
    ground: int
    first: int
    last: int
    tip: int
    original: str
    baked: str

    def matches(self, original, baked):
        return (sha256(original).hexdigest() == self.original
                and sha256(baked).hexdigest() == self.baked)

    def entering(self, hit):
        # A three-clock tip on an already moving actor in the return shot.
        # All fields of the hit matter, even the track and camera of origin.
        return self.tip > 0 and tuple(hit) == (
            "waits", 2, self.scene, self.tip, "", "right", 2, self.scene,
            self.last + 1, 3, 14, 0, 347)

    def hidden(self, waits, where, clocks):
        if where != (2, self.scene, self.ground) or not len(clocks):
            return False
        # Require the old reviewed stop too. An unrelated stationary pose
        # cannot be treated as a continuation of this ground trajectory.
        return (any(w.sequence == self.scene and w.shadow == self.ground
                    and w.first + 1 == self.first and w.through < w.end <= self.last
                    and w.first <= min(clocks) <= w.through for w in waits)
                and all(self.first <= t <= self.last for t in clocks))


@lru_cache(maxsize=1)
def table():
    result = {}
    with Path(__file__).with_name("wide-return-checks.csv").open() as f:
        for r in csv.DictReader(f):
            key = r["edition"], int(r["file"])
            row = Return(*(int(r[k]) for k in ("scene", "ground", "first", "last", "tip")),
                         r["original"], r["baked"])
            others = result.setdefault(key, [])
            if (row.first < 0 or row.first > row.last or row.ground <= 0
                    or any(x.scene == row.scene for x in others)
                    or any(len(bytes.fromhex(h)) != 32 for h in (row.original, row.baked))):
                raise ValueError(f"invalid reviewed return {key}: {row}")
            others.append(row)
    return {k: tuple(v) for k, v in result.items()}


def reviews(edition, number):
    return table().get((edition, number), ())
