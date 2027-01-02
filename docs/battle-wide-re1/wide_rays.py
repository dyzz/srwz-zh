"""Keep the seams of a fan of single-texel strips on one side of each GS sample.

An expanding light is drawn in short quads of increasing height. Neighbouring
quads touch along a line but their endpoints differ. The GS truncates each
vertex independently. Moving one join along the clamped texture axis changes
neither the sampled column nor the outside width of the fan. The table records
subpixel displacements measured on both fields, in units of width / 4096.
Only the inside joins are listed, from the original picture outwards.
Where no such cut works on both grids, span lists the affected strip
indices and changes to their perpendicular scale in units of 1/4096.
Keep each of these endpoint changes within a quarter of a source texel.
"""
import csv
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from script_assets import require
from wide_strips import SIDES
from wide_tracks import MODE


class Fit(NamedTuple):
    side: int
    width: int
    align: bool  # use the original edge as the baseline before the optional span correction
    shifts: tuple
    span: tuple = ()


def numbers(text):
    """Lists of integers and closed intervals, e.g. 0-4 9."""
    require(bool(text.strip()), "missing sequence or clock")
    for item in text.split():
        start, sep, end = item.partition("-")
        require(start.isdecimal() and (not sep or end.isdecimal()), "invalid sequence or clock")
        a, b = int(start), int(end or start)
        require(0 <= a <= b < 32768, "invalid sequence or clock range")
        yield from range(a, b + 1)


def validate(fit):
    require(0 <= fit.side < len(SIDES) and fit.width > 0 and len(fit.shifts) >= 2 and
            fit.shifts[0] == fit.shifts[-1] == 0, "open ray chain")
    require(len(dict(fit.span)) == len(fit.span), "repeated ray strip")
    for role, step in fit.span:
        require(0 <= role < len(fit.shifts) - 1 and 0 < abs(step) <= 1024,
                "invalid ray span")
    for u, v in zip(fit.shifts, fit.shifts[1:]):
        require(abs(u) * fit.width * 5 <= 4096 * 2, "ray displacement exceeds 0.4 texel")
        require((u == v == 0) or (u != v and fit.width * u % (v - u) == 0), "non-integral ray origin")


@lru_cache(maxsize=1)
def table():
    files = defaultdict(dict)
    with Path(__file__).with_name("wide-ray-joins.csv").open() as f:
        for row in csv.DictReader(f):
            group = files[row["archive"], int(row["member"])]
            require(row["align"] in ("0", "1"), "invalid ray alignment")
            fit = Fit(SIDES.index(row["side"]), int(row["width"]), bool(int(row["align"])),
                      (0, *map(int, row["shifts"].split()), 0),
                      tuple(tuple(map(int, item.split("="))) for item in row["span"].split()))
            validate(fit)
            for seq in numbers(row["sequences"]):
                key = int(row["bank"]), seq, int(row["track"])
                clocks = group.setdefault(key, {})
                for t in numbers(row["clocks"]):
                    require(t not in clocks, "two adjustments to a single ray join")
                    clocks[t] = fit
    return dict(files)


def joins_for(twin, member):
    """Translate the SP track numbers for the matching sequence on this disc."""
    joins = table().get(twin, {})
    if twin != ("TWP", 659) or member != 645:
        return joins
    # Original and The Best have one fewer track before the rays in
    # camera 0. The keys, strip counts and clocks of the rays agree.
    return {(bank, seq, track - 1 if (bank, seq) == (2, 0) else track): clocks
            for (bank, seq, track), clocks in joins.items()}


def place(q, role, fit):
    """Keep the outer ends fixed on the clamped axis. Bound corrections across it."""
    axis, end = divmod(fit.side, 2)
    pos, extent, across = "xy"[axis], "uv"[axis], "yx"[axis]
    origin, scale = "c" + pos, "s" + pos
    require(int(q["b"]) & MODE == 0x100 and int(q[extent]) == fit.width and q[scale] == 4096
            and q["m"][5 + 2 * axis] == fit.width, "unexpected clamped strip")
    if role == 0 and fit.align:
        require(q[across] == 0 and 4096 <= q["s" + across] <= 4256, "unexpected first ray")
        q["s" + across] = 4096
    if fit.span and (step := dict(fit.span).get(role)):
        start, length = int(q["c" + across]), int(q["vu"[axis]])
        require(length > 0 and max(abs(start), abs(start + length)) * abs(step) <= 1024,
                "ray endpoint moved more than a quarter texel")
        q["s" + across] += step
    u, v = fit.shifts[role:role + 2]
    if not end:
        u, v = -v, -u
    if u == v == 0:
        return
    # A new scale 4096 + (v-u) moves the second end by (v-u)*width
    # more than the first in 12-bit fractions. Choose the origin so the
    # displacements are exactly u*width and v*width at the two ends.
    c = fit.width * u // (v - u)
    at = int(q[pos]) + int(q[origin]) - c
    require(-32768 <= c < 32768 and -32768 <= at < 32768, "ray origin overflow")
    q[pos], q[origin], q[scale] = at, c, 4096 + v - u
