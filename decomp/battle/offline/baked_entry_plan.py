"""Propose coupled off-screen displacements for a measured wide-screen entry.

This module performs no writes to game data or the source tables. A proposal
is only an input to the ordinary baker. Re-render all affected contexts and
check the original picture, clock order and actual shadow before accepting it.
"""
from dataclasses import asdict, dataclass
from itertools import groupby
from math import ceil, isfinite

from baked_review import check


@dataclass(frozen=True)
class Sample:
    field: int
    clock: int
    x: float
    wide: int
    plain: int
    left: int
    right: int
    power: int

    def __post_init__(self):
        check(self.field > 0 and self.clock >= 0 and isfinite(self.x), "invalid time or pose")
        check(0 <= self.left and 0 <= self.right and self.left + self.right <= self.wide
              and self.plain >= 0 and 0 <= self.power <= 255, "invalid visibility")

    def strong(self):
        return (self.power >= 8 and self.wide - self.plain >= 64
                and self.left + self.right >= 64 and self.wide >= 3 * self.plain)


@dataclass(frozen=True)
class Beat:
    """Keep every field on a clock. Any real original appearance protects it."""
    t: int
    x: float
    fields: tuple

    def marginal(self, side):
        return (side * self.x >= 300 and all(
            not (p.right if side < 0 else p.left)
            and p.plain <= 64 and (p.plain <= 8 or p.plain * 8 <= p.wide)
            for p in self.fields))

    def original(self):
        return any(p.plain > 0 for p in self.fields)

    def present(self):
        return any(p.wide > 0 for p in self.fields)


def beats(samples):
    """Only combine one instance, one camera visit and a contiguous clock."""
    result = []
    for t, q in groupby(samples, key=lambda s: s.clock):
        fields = tuple(q)
        if result:
            check(t == result[-1].t + 1, "missing or reversed clock")
        check(all(p.field == fields[0].field + j for j, p in enumerate(fields)),
              "missing or duplicate field")
        if result:
            check(fields[0].field == result[-1].fields[-1].field + 1, "gap between clocks")
        check(max(p.x for p in fields) - min(p.x for p in fields) <= 4, "unstable repeated clock")
        result.append(Beat(t, fields[0].x, fields))
    return result


@dataclass(frozen=True)
class Window:
    side: int
    first: int
    last: int
    release: int
    anchor: int
    visible: int
    strong: int
    episodes: tuple


def select(samples, first, last, *, minimum=10, bridge=16):
    """Refine a transfer seed using both views, including its previous wing.

    The first nonzero original pixel during a sustained inward move belongs
    to the entry. A stationary glint alone is a poor entry marker. Allow a
    prior exposure across a brief invisible interval, but never cross a
    departed body, another margin, or an outward leg.
    """
    check(minimum > 0 and bridge >= 0 and first <= last, "invalid seed")
    trail = beats(samples)
    view = {b.t: b for b in trail}
    check({first-1, first, last, last+1} <= view.keys(), "need both sides of the seed")
    side = -1 if view[first].x < 0 else 1
    if view[first-1].present() or abs(view[last].x - view[last+1].x) < 120:
        return None
    if any(side * view[t].x < 300 for t in range(first, last+1)):
        return None
    inside = [b for b in trail if last < b.t <= last+2 and abs(b.x) < 300]
    if abs(view[last+1].x) >= 300 or not any(b.original() for b in inside):
        return None

    def speed(t):
        return side * (view[t-1].x - view[t].x)

    entry = last + 1
    for t in range(first, last + 1):
        if view[t].original() and view[t+1].original() and speed(t) >= 12 and speed(t+1) >= 12:
            entry = t
            break
    # Never use the incoming central body as evidence for a premature visit.
    if entry == first or any(not view[t].marginal(side) for t in range(first, entry)):
        return None
    if sum(p.strong() for t in range(first, entry) for p in view[t].fields) < minimum:
        return None
    start = first
    for t in range(first-1, trail[0].t, -1):
        if not view[t].marginal(side) or speed(t) < -1 or start-t > bridge + 1:
            break
        if view[t].present():
            start = t
    if start == trail[0].t + 1 and view[start-1].marginal(side) and view[start-1].present():
        return None  # left boundary was truncated
    release = entry
    if entry < last + 1:
        # End before the actor reaches the original aperture. Do not
        # interpolate across the transfer or a change of direction.
        while release <= last and side * view[release].x > 380:
            if speed(release) < 0 or not view[release].original():
                return None
            release += 1
    episodes = []
    for visible, group in groupby(range(start, entry), key=lambda t: view[t].present()):
        part = list(group)
        if visible:
            episodes.append((part[0], part[-1]))
    probes = [p for t in range(start, entry) for p in view[t].fields]
    return Window(side, start, entry-1, release, last+1,
                  sum(bool(p.wide) for p in probes), sum(p.strong() for p in probes), tuple(episodes))


def bind(tracks, tag, role, member):
    """Match actual submitted offsets to raw tracks, without relying on adjacency."""
    chosen = [i for i, off, kind, r, m in tracks
              if (off, kind, r, m) == (tag, 128, role, member)]
    check(len(chosen) == 1 and chosen[0] > 0, "missing or ambiguous body")
    siblings = [(i, kind) for i, off, kind, r, m in tracks if (r, m) == (role, member)]
    ground = [i for i, kind in siblings if kind == 130]
    check(len(ground) <= 1 and all(k in (128, 130) for _, k in siblings)
          and sum(k == 128 for _, k in siblings) == 1, "ambiguous shadow owner")
    return chosen[0], ground[0] if ground else None


def clearance(window, depths, *, padding=8, step=4, gain=1):
    """Piecewise constant clearance, joined only while the body is absent.

    depths are measured in 640-pixel framebuffer columns on the near edge.
    Convert the narrowed projection back to script units, then round OUT.
    A real re-bake is required because camera scale and key interpolation
    can change the effective displacement.
    """
    check(gain > 0 and step > 0 and padding >= 0, "invalid clearance settings")
    legs = []
    for start, end in window.episodes:
        width = max(depths[t] for t in range(start, end+1))
        check(0 < width < 320, "missing or interior footprint")
        amount = window.side * step * ceil((width + padding) * 4 * gain / (3 * step))
        if legs:
            lo, x = legs[-1][1]+1, legs[-1][3]
            gap = start-lo
            check(gap > 0, "overlapping exposure")
            a = round(x + (amount-x)/(gap+1))
            b = round(amount - (amount-x)/(gap+1))
            if gap == 1:
                b = a
            legs.append((lo, start-1, a, b))
        legs.append((start, end, amount, amount))
    check(legs and legs[0][0] == window.first and legs[-1][1] == window.last,
          "missing endpoint")
    n = window.release-window.last
    if n > 1:
        dx = legs[-1][-1]
        legs.append((window.last+1, window.release-1, round(dx*(n-1)/n), round(dx/n)))
    check(all(x*window.side > 0 and y*window.side > 0 and abs(x) < 1000 and abs(y) < 1000
              for _, _, x, y in legs), "invalid displacement")
    return legs


def extend(window, hold):
    """Keep an established outward hold if only its return ramp was premature."""
    from dataclasses import replace

    if (window.release == window.anchor == window.last+1 and len(window.episodes) == 1
            and hold.push * window.side > 0 and hold.first <= hold.through <= window.first <= hold.end
            and hold.end <= window.last):
        return replace(hold, through=window.last, end=window.last)
    return None


def track_map(arc, n, raw, baked, camera):
    """Return raw indices and submitted offsets for a camera, in actor order."""
    from script_assets import resource, tracks

    def read(data):
        for bank, lo, hi in arc.resources(n, data):
            if bank == 2:
                index = resource(data, lo, hi).table
                check(0 <= camera < len(index)-1, "missing camera")
                a, b = index[camera:camera+2]
                return [(i + int(bool(data[a+1])), p, data[p+1], data[p+4], data[p+5])
                        for i, p, _ in tracks(data, a, b) if i >= 0 and data[p+1] in (128, 129, 130, 131)]
        raise ValueError("missing camera bank")

    source, result = read(raw), read(baked)
    check([x[2:] for x in source] == [x[2:] for x in result], "changed actor order")
    return [(x[0], *y[1:]) for x, y in zip(source, result, strict=True)]


def contours(cmd, env, folder, files, row, samples, tag, slot, window):
    """Measure the actor's actual contribution by subtracting its own draws.

    The impossible unaligned ground offset selects no shadow. The simultaneous
    render then omits just the submitted actor in this slot. Interlaced
    neighbours are retained, so this is a conservative starting estimate.
    """
    import numpy as np
    from baked_guard import probe
    from baked_mounts import verify

    check(0 <= tag < 0x1ffffff and 0 <= slot < 8, "unsupported participant")
    opts = dict(env, GROUND_SKIP=str(0x1ffffff), GROUND_PAIR="1", GROUND_PARTNER=f"{tag},{slot}")
    fields = [p for p in samples if window.first <= p.clock <= window.last]
    # Keep exit fields in both interlacing histories. Suppressing the actor
    # earlier would count trails of a legitimate fly-by as an enormous tip.
    opts["GROUND_FROM"] = str(fields[0].field)
    depth = {}
    for start in range(0, len(fields), 96):
        chunk = fields[start:start+96]
        run = probe(cmd, opts, folder, [p.field for p in chunk])
        verify(files, row, run)
        frames = np.frombuffer(run[3], np.uint8).reshape(len(chunk), 2, 448, 640, 4)
        for p, (original, isolated) in zip(chunk, frames, strict=True):
            changed = np.any(original[:, :, :3] != isolated[:, :, :3], axis=(0, 2))
            x = np.flatnonzero(changed)
            inward = (int(x[-1])+1 if window.side < 0 else 640-int(x[0])) if len(x) else 0
            depth[p.clock] = max(inward, depth.get(p.clock, 0))
    return depth


def paired_samples(event, clocks, wide, plain, selected):
    """Keep the contiguous life of the seed. Never join two casts of the same node."""
    identity = tuple(event[k] for k in ("tag", "node", "kind", "role", "member", "slot"))
    timeline = {}
    for f in selected:
        a, b = wide.get((f, identity)), plain.get((f, identity))
        if a is None and b is None:
            continue
        check(a is not None and b is not None and a.mode in (0, 3) and b.mode in (0, 3),
              "partial actor measurement")
        g, j, t = clocks[f]
        check((g, j) == (event["group"], event["camera"]), "crossed a camera boundary")
        w = a.pixels
        timeline[f] = Sample(f, t, a.x, w.total, b.pixels.total, w.left, w.right, w.power)
    low, high = event["start"], event["end"]
    check(set(range(low, high+1)) <= timeline.keys(), "missing seed fields")
    while low-1 in timeline and timeline[low-1].clock <= timeline[low].clock:
        low -= 1
    while high+1 in timeline and timeline[high+1].clock >= timeline[high].clock:
        high += 1
    return [timeline[f] for f in range(low, high+1)]


def examine(cmd, env, folder, files, row, points, clocks, arc, raw, baked, *, holds=(), minimum=10):
    """Derive candidates without knowing weapon numbers or expected release times."""
    from baked_interrupted_entry import measure, turns
    from baked_partial_entrance import sample_pair

    seeds = [z for z in turns(points, clocks) if z["count"] >= minimum]
    if not seeds:
        return []
    def marks(z):
        return {f for f, (g, j, t) in clocks.items()
                if (g, j) == (z["group"], z["camera"]) and z["first"] - 40 <= t <= z["last"] + 5}
    selected = set().union(*(marks(z) for z in seeds))
    pair = sample_pair(cmd, env, folder, files, row, selected)
    output = []
    for z in measure(seeds, *pair):
        if z["increased"] < minimum:
            continue
        camera, tag, slot, role, member = (z[k] for k in ("camera", "tag", "slot", "role", "member"))
        note = dict(camera=camera, tag=tag, role=role, member=member, slot=slot,
                    group=z["group"], seed=[z["first"], z["last"]], increased=z["increased"])
        output.append(note)
        samples = paired_samples(z, clocks, *pair, marks(z))
        note["samples"] = [asdict(p) for p in samples]
        window = select(samples, *note["seed"], minimum=minimum)
        if window is None:
            note["review"] = "protected original or ambiguous approach"
            continue
        note["window"] = asdict(window)
        tracks = track_map(arc, row["n"], raw, baked, camera)
        try:
            actor, shadow = bind(tracks, tag, role, member)
        except ValueError as exc:
            note["review"] = str(exc)
            continue
        note.update(actor=actor, shadow=shadow)
        eligible = [hold for hold in holds if (hold.file, hold.sequence, hold.actor) ==
                    (row["n"], camera, actor) and hold.start <= window.last and hold.end >= window.first]
        if eligible:
            replacement = extend(window, eligible[0]) if len(eligible) == 1 else None
            if replacement is None:
                note["review"] = "overlapping hold"
            else:
                note["prior"] = asdict(eligible[0])
                note["hold"] = asdict(replacement)
            continue
        depth = contours(cmd, env, folder, files, row, samples, tag, slot, window)
        note["depth"] = depth
        try:
            note["legs"] = clearance(window, depth)
        except ValueError as exc:
            note["review"] = str(exc)
    return output
