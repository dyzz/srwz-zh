"""Identify prolonged, visible shadows of missing defenders in the new margins.

Only consider physical submissions, including both rear positions. A match
requires an isolated shadow, no matching body in either format, a real change
in visible RGB, and no pixels in the corresponding 4:3 draw. Never merge
across a slot change, a cut, a return into the old aperture or a clock reset.
This is a review and planning tool. Key edits require a separate two-aperture
render and a check of all other cameras.
"""
from collections import defaultdict
from math import isfinite

from baked_review import check


def actors(owners):
    for row in owners.split():
        tag, node, slot, pixels = map(int, row.split("/"))
        check(tag >= 0 and node > 0 and pixels >= 0, "invalid actor witness")
        yield tag, node, slot, pixels


def wing(r):
    """A real edge shadow, even if it uses a valid but unexpected owner."""
    check(isfinite(r["x"]) and isfinite(r["plain_x"]) and
          min(r[k] for k in ("left", "middle", "right", "plain", "peak")) >= 0,
          "bad subtraction")
    if (r["role"] != 1 or r["member"] not in (0, 1, 2)
            or r["kind"] != 130 or r["plain"] or r["middle"] or r["verdict"] != "new"):
        return None
    if not r["actors"] or any(mark[3] for key in ("actors", "plain_actors") for mark in actors(r[key])):
        return None
    # Some cameras face the opposite way. The sign is in scene space
    # while "left" and "right" describe the picture. Check the native
    # position before admitting a mirrored site.
    if r["left"] and not r["right"] and (r["x"] < -320 or min(r["x"], r["plain_x"]) > 320):
        return "left"
    if r["right"] and not r["left"] and (r["x"] > 320 or max(r["x"], r["plain_x"]) < -320):
        return "right"
    return None


def runs(report):
    """One result per continuous range of fields for the same physical track."""
    traces = defaultdict(list)
    observed = set()
    for r in report["shadows"]:
        key = r["field"], r["tag"]
        check(key not in observed, "duplicate rear shadow observation")
        observed.add(key)
        side = wing(r)
        if side:
            traces[(r["group"], r["scene"], r["tag"], r["slot"], r["member"], side)].append(r)
    for key in sorted(traces):
        seq = []
        for r in sorted(traces[key], key=lambda v: v["field"]):
            if seq and (r["field"] != seq[-1]["field"] + 1 or r["clock"] - seq[-1]["clock"] not in (0, 1)):
                yield key, seq
                seq = []
            seq.append(r)
        if seq:
            yield key, seq


def detached(report, *, min_clocks=4, min_power=8, min_score=3000, min_fields=4, held_fields=24):
    """Rank by the length of the visible part, not by a single bright pixel."""
    check(min_clocks >= 1 and min_fields >= 1 and min_power >= 0 and min_score >= 0 and held_fields >= min_fields, "invalid thresholds")
    for (group, scene, tag, slot, member, side), seq in runs(report):
        strong = [r for r in seq if r["peak"] >= min_power and r[side] * r["peak"] >= min_score]
        if len(strong) < min_fields:
            continue
        moving = len({r["clock"] for r in strong}) >= min_clocks
        hold = longest = 0
        last = None
        for r in strong:
            if last is None or r["field"] != last["field"] + 1 or r["clock"] != last["clock"]:
                hold = 0
            hold += 1
            longest = max(longest, hold)
            last = r
        if not moving and longest < held_fields:
            continue
        peak = max(strong, key=lambda r: r[side] * r["peak"])
        yield dict(group=group, scene=scene, tag=tag, slot=slot, member=member, side=side,
                   begin=seq[0]["field"], end=seq[-1]["field"], first=seq[0]["clock"], last=seq[-1]["clock"],
                   onset=strong[0]["clock"], offset=strong[-1]["clock"], bright=len(strong),
                   mass=sum(r["peak"] * r[side] for r in seq), focus=peak["field"], power=peak["peak"],
                   held=longest, mirrored=(peak["x"] > 0) == (side == "left"),
                   area=peak[side], x=peak["x"], closest=min(abs(r["x"]) for r in seq),
                   farthest=max(abs(r["x"]) for r in seq), actors=sorted({a[0] for r in seq for a in actors(r["actors"])}))
