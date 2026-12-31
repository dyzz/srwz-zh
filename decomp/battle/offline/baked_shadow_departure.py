"""Find short attacker shadow tails on the way out of the native aperture.

Use baked_edges traces. Match a reviewed motion across scripts by the path
of the shadow, independently of the camera number and the unit ID. A match
is a review candidate only. Render with GROUND_FROM set to the first field
of the tail when removing the shadow to preserve interlacing history.
"""
from collections import defaultdict
from math import isfinite

from baked_rear_ground import actors


def _track(row):
    owners = tuple(sorted((tag, node, slot) for tag, node, slot, _ in actors(row["actors"])))
    return (row["group"], row["scene"], row["tag"], row["slot"], row["member"], owners)


def _edge(row):
    if row["kind"] != 130 or row["role"] != 0 or row["verdict"] != "new":
        return False
    if row["plain"] or row["middle"] or bool(row["left"]) == bool(row["right"]):
        return False
    owners = list(actors(row["actors"]))
    return (any(a[2] == row["slot"] for a in owners)
            and not any(a[3] for a in owners)
            and not any(a[3] for a in actors(row["plain_actors"]))
            and abs(row["x"]) > 320 and row["x"] * row["plain_x"] > 0)


def departures(report):
    """Yield the native reference field and the continuous visible tail.

    An exit can be bright for just one clock and faint for another. Include
    the faint end, stopping at a turn, a side change or a missing field.
    """
    tracks = defaultdict(list)
    for row in report["shadows"]:
        if row["kind"] == 130 and row["role"] == 0:
            if not all(isfinite(row[k]) for k in ("x", "y", "plain_x")):
                raise ValueError("non-finite shadow coordinate")
            tracks[_track(row)].append(row)
    for samples in tracks.values():
        samples.sort(key=lambda r: r["field"])
        for i, prev in enumerate(samples[:-1]):
            if prev["verdict"] != "both" or not prev["plain"]:
                continue
            tail = []
            for j in range(i + 1, len(samples)):
                a, b = samples[j - 1], samples[j]
                if (b["field"] != a["field"] + 1 or b["clock"] - a["clock"] not in (0, 1)
                        or b["x"] * a["x"] <= 0 or abs(b["x"]) < abs(a["x"])
                        or not _edge(b) or tail and bool(b["left"]) != bool(a["left"])):
                    break
                tail.append(b)
            if (tail and abs(tail[0]["x"]) > abs(prev["x"])
                    and any(q["peak"] >= 8 and q["left"] + q["right"] >= 50 for q in tail)):
                yield prev, tail


def motion(event):
    """One pose per clock. Mirror horizontal motion and ignore held fields."""
    prev, rows = event
    poses = {}
    for p in rows:
        poses.setdefault(p["clock"] - rows[0]["clock"], (abs(p["x"]), p["y"]))
    return ((abs(prev["x"]), prev["y"]), *poses.values())


def same_motion(first, second, tolerance=3):
    """Compare the full exit including the last pose in the native aperture."""
    a, b = motion(first), motion(second)
    return len(a) == len(b) and all(abs(x - u) <= tolerance and abs(y - v) <= tolerance
                                   for (x, y), (u, v) in zip(a, b))
