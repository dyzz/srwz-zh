"""Locate candidate pauses in already recorded battle frames.

Use the sealed format-23 receipt to skip texture decoding and game execution.
Each hit still needs an isolated draw at both aspect ratios. The observed
horizontal position belongs to the actor, which may have animated children.
"""
from itertools import groupby
from pathlib import Path
import gzip

from baked_entrance import runs
from baked_projection import spans
from baked_reentry import Presence
from baked_review import check, digest


def selected(point, *, area=8, power=8):
    p = point.pixels
    return (point.edge() and p.power >= power and p.total >= area
            and not (p.left and p.right))


def edge_rows(raw, frames, *, area=8, power=8):
    """Prefilter a trusted capture. Only selected rows are decoded here.

    Use baked_entrance.cached for validation of arbitrary capture contents.
    The fast path requires the canonical decimal syntax of the renderer.
    """
    if frames < 1 or area < 1 or power < 1:
        raise ValueError("invalid frame count or visibility threshold")
    lines = raw.splitlines()
    check(lines, "missing actor trace")
    footer = lines.pop()
    check(footer == f"end,{frames},{len(lines)}".encode(), "incomplete actor trace")
    points = {}
    for line in lines:
        if b",3," not in line:
            continue
        _, mode, left, right, middle, intensity = line.rsplit(b",", 5)
        if mode != b"3" or middle != b"0" or (left == b"0") == (right == b"0"):
            continue
        if int(intensity) < power or int(right if left == b"0" else left) < area:
            continue
        p = Presence.parse(line)
        key = p.field, p.identity()
        check(key not in points and selected(p, area=area, power=power),
              "duplicate or invalid edge sighting")
        points[key] = p
    return points, len(lines)


def _windows(group, clocks, motion, minimum, fields):
    window, hits = [], []
    for clock, items in groupby(group, key=lambda q: clocks[q.field][2]):
        pair = list(items)
        if len(pair) < fields or not (all(q.pixels.left for q in pair)
                                      or all(q.pixels.right for q in pair)):
            window.clear()
            continue
        side = "left" if pair[0].pixels.left else "right"
        if window and (window[-1][0] + 1 != clock or window[-1][1] != side):
            window.clear()
        window.append((clock, side, min(q.x for q in pair), max(q.x for q in pair),
                       pair[0].field, pair[-1].field,
                       max(q.pixels.total for q in pair), max(q.pixels.power for q in pair)))
        while window and max(r[3] for r in window) - min(r[2] for r in window) > motion:
            window.pop(0)
        if len(window) >= minimum:
            start = window[0][4]
            if hits and hits[-1][2] == start:
                hits.pop()
            hits.append([window[0][0], clock, start, pair[-1].field, side,
                         min(r[2] for r in window), max(r[3] for r in window),
                         max(r[6] for r in window), max(r[7] for r in window)])
    return hits


def candidates(points, clocks, *, motion=3, minimum=3, fields=2):
    """Keep maximal runs across adjacent clocks of the same camera and actor.

    The input must consist only of selected edge sightings. The entire
    edge visit is returned so a subsequent paired render can check the
    approach and departure, even when only the end contains a pause.
    """
    if motion < 0 or minimum < 2 or fields < 1:
        raise ValueError("invalid pause threshold")
    for _, group, _ in runs(points, clocks):
        if len(group) < fields * minimum:
            continue
        windows = _windows(group, clocks, motion, minimum, fields)
        if windows:
            g, camera, first = clocks[group[0].field]
            yield dict(group=g, scene=camera, track=group[0].identity(),
                       start=group[0].field, end=group[-1].field, first=first,
                       last=clocks[group[-1].field][2], windows=windows)


def scan(folder, receipt, *, area=8, power=8, motion=3, minimum=3, fields=2):
    """Read two authenticated artifacts and return observations and candidates."""
    cfg = receipt["inputs"]
    check(receipt["end"] == 1 and cfg["format"] == 23
          and cfg.get("edge_cache") and cfg.get("ground"), "need complete edge data")

    def read(name):
        key = name + ".csv.gz"
        raw = (Path(folder) / key).read_bytes()
        check(digest(raw) == receipt["artifacts"][key], f"changed {key}")
        return gzip.decompress(raw)

    points, total = edge_rows(read("bodies"), receipt["frames"], area=area, power=power)
    clocks = spans(read("roots"))
    check(all(f in clocks for f, _ in points), "actor outside camera timeline")
    visits = list(candidates(points, clocks, motion=motion, minimum=minimum, fields=fields))
    return total, points, clocks, visits
