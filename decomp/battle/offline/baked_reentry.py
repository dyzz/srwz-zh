"""Find units that flash back between a completed exit and a later entry.

The detector uses submitted actor instances, with no displacement table
or list of weapon IDs. A gap must be witnessed on both sides. A hidden
or skipped sample, a new shot, or a reused node is not such a witness.
"""
from collections import defaultdict
from dataclasses import dataclass
import math

from baked_guard import probe
from baked_mounts import verify
from baked_projection import spans
from baked_review import check
from baked_detached import Pixels


@dataclass(frozen=True)
class Presence:
    field: int
    tag: int
    node: int
    kind: int
    role: int
    member: int
    slot: int
    x: float
    y: float
    parts: int
    mode: int
    pixels: Pixels

    @classmethod
    def parse(cls, line):
        r = line.split(b",")
        check(len(r) == 15, "presence columns")
        v = cls(*map(int, r[:7]), *map(float, r[7:9]), *map(int, r[9:11]), Pixels(*map(int, r[11:])))
        check(v.field > 0 and 0 <= v.tag < 0x2000000 and v.node > 0 and v.kind in (128, 129)
              and v.parts >= 0 and math.isfinite(v.x) and math.isfinite(v.y), "invalid presence")
        check(v.mode in (0, 1, 2, 3) and (v.mode == 0 or v.parts > 0)
              and (v.mode >= 2 or not v.pixels.total), "unmeasured presence")
        if v.mode == 2:
            check(v.pixels.middle >= 8 and v.pixels.power >= 8 and v.pixels.total <= 200, "interior proof")
        return v

    def identity(self):
        return self.tag, self.node, self.kind, self.role, self.member, self.slot

    def absent(self):
        return self.mode == 0 or self.mode == 3 and not self.pixels.total

    def edge(self):
        return self.mode == 3 and self.pixels.edges > 0 and not self.pixels.middle


def decode(data, fields, selected=None):
    lines = data.splitlines()
    check(lines, "missing presence trace")
    label, count, total = lines.pop().split(b",")
    expected = len(fields) if selected is None else selected
    check(label == b"end" and int(count) == expected and int(total) == len(lines),
          f"incomplete presence trace {count}/{expected}, {len(lines)}/{total}")
    points = {}
    for line in lines:
        v = Presence.parse(line)
        k = (v.field, v.identity())
        check(v.field in fields and k not in points, f"ambiguous presence {k} {v.field in fields}")
        points[k] = v
    return points


def intervals(points, clocks):
    """Isolated visits to a wing. Keep all fields, including repeated clocks."""
    paths = defaultdict(list)
    for p in points.values():
        group, scene, _ = clocks[p.field]
        paths[group, scene, p.identity()].append(p)

    def follows(a, b):
        return b.field == a.field + 1 and clocks[b.field][2] >= clocks[a.field][2]

    for path in paths.values():
        path.sort(key=lambda v: v.field)
        start = None
        for i, p in enumerate(path):
            continuous = bool(i and follows(path[i - 1], p))
            if not continuous:
                start = None
            if p.edge():
                if start is None and continuous and path[i - 1].absent():
                    start = i
            else:
                if start is not None and p.absent():
                    yield path[start:i]
                start = None


def capture(cmd, env, folder, files, row, control=None):
    target = folder / "edge-presence"
    target.unlink(missing_ok=True)
    clock = spans(files[1])
    options = dict(env, MOTION_BODIES=str(target))
    command = list(cmd)
    if control is not None:
        check(control and set(control) <= clock.keys(), "invalid control fields")
        request = folder / "edge-fields"
        request.write_text("".join(f"{f}\n" for f in sorted(control)))
        options["MOTION_FIELDS"] = str(request)
        command[3] = "0"
    result = probe(command, options, folder)
    if control is None:
        verify(files, row, result)
    else:
        check(result[0]["size"] == row["size"] and result[1] == files[0] and spans(result[2]) == clock,
              "changed aperture control")
    return decode(target.read_bytes(), clock if control is None else control, row["frames"] if control is None else None)


def describe(segments, plain, clocks):
    for visits in segments:
        peak = max(visits, key=lambda p: p.pixels.edges * p.pixels.power)
        group, scene, _ = clocks[peak.field]
        raw = []
        for v in visits:
            other = plain.get((v.field, v.identity()))
            check(other is not None and other.mode in (0, 3), "unresolved original instance")
            raw.append(other.pixels.total)
        yield dict(group=group, scene=scene, tag=peak.tag, slot=peak.slot, node=peak.node, kind=peak.kind,
                   role=peak.role, member=peak.member, first=clocks[visits[0].field][2], last=clocks[visits[-1].field][2],
                   start=visits[0].field, stop=visits[-1].field, peak=peak.field, x=peak.x, y=peak.y,
                   side="left" if peak.pixels.left else "right",
                   area=peak.pixels.edges, power=peak.pixels.power,
                   fields=len(visits), added=raw.count(0), plain=max(raw))


def inspect(cmd, env, folder, files, row):
    points = capture(cmd, env, folder, files, row)
    return classify(cmd, env, folder, files, row, points)


def classify(cmd, env, folder, files, row, points):
    clock = spans(files[1])
    runs = list(intervals(points, clock))
    fields = {p.field for items in runs for p in items}
    plain = capture(cmd, env, folder, files, row, fields) if fields else {}
    return len(points), list(describe(runs, plain, clock))
