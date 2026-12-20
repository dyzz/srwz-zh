"""Static SP camera, quad and actor checks. No VM, frame advance or rasterizer.

The input snapshots identify sequence offsets and script clocks, never absolute
VM frames. Decisions are made before looking at the saved PNGs.
"""

import argparse
from collections import Counter
import csv
import ctypes as ct
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

from check_wide_independent import DOC, ROOT, require
from script_assets import Archive, resource, tracks

sys.path.insert(0, str(ROOT / "decomp/sp/matching"))
from test_bindings import native_adapter  # noqa: E402
from test_key_streams import KeyReplay, stream  # noqa: E402

WIDE = 640 / 3
CROP = (0, 48, 96, 144, 192, 240, 288, 336, 356)


def rows(path):
    with path.open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def record(data, path, write):
    if write:
        with path.open("w") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(data)
    require(rows(path) == [{k: str(v) for k, v in q.items()} for q in data], path.name)


def fmt(data, offset, layout):
    return struct.unpack_from("<" + layout, data, offset)


class Scripts:
    def __init__(self, cache):
        self.archive = Archive("TWP")
        self.source = {
            int(r["index"]): r["source"]
            for r in rows(DOC / "key-streams.csv")
            if r["archive"] == "TWP"
        }
        self.files = {}
        if cache:
            self.files = {
                n: cache / f"{i}-{lo}.dat"
                for i, name, n, lo, *_ in json.loads((cache / "meta.json").read_bytes())
                if name == "TWP"
            }

    def get(self, n):
        d = self.files[n].read_bytes() if self.files else self.archive.read(n)
        blocks = list(self.archive.resources(n, d))
        h = sha256()
        for bank, s, e in blocks:
            h.update(struct.pack("<III", bank, s, e))
            h.update(d[s:e])
        require(h.hexdigest() == self.source[n], f"TWP{n:04d} script bytes")
        return d, blocks


def decode(d, idx, p, end):
    _, k, n = fmt(d, p, "BBH")
    start = p + 4 + ({128: 4, 129: 8, 130: 4, 131: 4}.get(k, 0) if idx > 0 else 0)
    packed = bytearray()
    stream(d, start, end, packed, Counter())
    require(n and len(packed) == 60 * n, "key count")
    return struct.pack("<III", p, start, end), bytes(packed)


@dataclass
class Node:
    offset: int
    parent: int
    kind: int
    image: bytes
    start: int
    stop: int

    @property
    def flags(self):
        return fmt(self.image, 28, "I")[0]

    @property
    def scene(self):
        return bool(self.flags & 0x400000)


class Geometry:
    def __init__(self, tmp, opt):
        self.reader = KeyReplay(tmp, opt)
        self.c = native_adapter(tmp, opt, "wide_geometry")
        u, f, p = ct.c_ushort, ct.c_float, ct.c_void_p
        self.c.sample_key.argtypes = [p, p, u, u, u, p]
        self.c.bounds.argtypes = [p, f, f, p]
        self.c.project_chain.argtypes = [p, p, ct.c_int, f, p]
        self.c.sample_key.restype = self.c.bounds.restype = (
            self.c.project_chain.restype
        ) = None

    def sample(self, keys, t):
        times = [fmt(keys, i, "H")[0] for i in range(0, len(keys), 60)]
        require(
            times[0] == 0 and all(a < b for a, b in zip(times, times[1:])),
            "key ordering",
        )
        j = max(i for i, x in enumerate(times) if x <= t)
        a = 60 * j
        b = (a + 60) % len(keys)
        result = ct.create_string_buffer(52)
        start, end = times[j], times[b // 60]
        self.c.sample_key(
            keys[a + 8 : a + 60], keys[b + 8 : b + 60], start, end, t, result
        )
        return result.raw, start, end

    def sequence(self, d, s, e, t):
        parts = []
        nodes = {}
        for i, p, last in tracks(d, s, e):
            desc, keys = decode(d, i, p, last)
            parts.append((desc, keys))
            raw, start, end = self.sample(keys, t)
            nodes[i] = Node(p, d[p], d[p + 1], raw, start, end)
        expected = b"".join(q[1] for q in parts)
        actual = self.reader.keys(d, b"".join(q[0] for q in parts), len(expected) // 60)
        require(expected == actual, "C/Python retained key disagreement")
        require(-1 in nodes and 0 in nodes, "requires camera")
        return nodes

    def bounds(self, camera, half, face=1):
        out = (ct.c_short * 4)()
        self.c.bounds(camera, face, half, out)
        return tuple(out)

    def project(self, nodes, i, face=1):
        chain = [i]
        while chain[-1] > 0:
            chain.append(nodes[chain[-1]].parent)
        data = b"".join(nodes[j].image for j in reversed(chain))
        out = (ct.c_float * 12)()
        self.c.project_chain(nodes[-1].image, data, len(chain), face, out)
        return tuple(out)


def plates(model, nodes):
    """Axis-aligned coverage over the top 357 lines, before compositing."""
    for i, n in nodes.items():
        if i <= 0 or n.kind != 2 or fmt(n.image, 24, "I")[0] or n.flags & 0x800C0000:
            continue
        if not n.image[23]:
            continue
        q = model.project(nodes, i)
        x = [320 + v * 0.75 for v in q[4::2]]
        y = [224 + v * 2 for v in q[5::2]]
        if abs(x[1] - x[0]) > 0.01 and abs(y[1] - y[0]) > 0.01:
            continue
        if abs(x[2] - x[0]) > 0.01 and abs(y[2] - y[0]) > 0.01:
            continue
        left, right = min(x), 640 - max(x)
        if (
            max(left, right) <= 0.5
            or max(left, right) > 80.01
            or min(y) > 0.01
            or max(y) < 356.99
        ):
            continue
        yield f"{i}@{n.offset} {max(0, left):.2f}/{max(0, right):.2f}"


def inspect(model, d, s, e, t):
    nodes = model.sequence(d, s, e, t)
    camera = nodes[-1].image
    cx, cy = fmt(camera, 0, "2h")
    sx, sy, rot = (x / 4096 for x in fmt(camera, 8, "3f"))
    theta = math.radians(rot)
    base = model.bounds(camera, 160)
    wide = model.bounds(camera, WIDE)
    for half, b in ((160, base), (WIDE, wide)):
        dy = abs(sx * half * math.sin(theta)) + abs(sy * 112 * math.cos(theta))
        require(
            abs(b[2] - cy + dy) < 1.002 and abs(b[3] - cy - dy) < 1.002,
            "view vs analytic envelope",
        )
        require(model.bounds(camera, half, -1)[2:] == b[2:], "mirror Y bounds")
    return nodes, dict(
        camera_x=cx,
        camera_y=cy,
        scale_x=f"{sx:.6f}",
        scale_y=f"{sy:.6f}",
        degrees=f"{rot:.3f}",
        old_top=base[2],
        old_bottom=base[3],
        wide_top=wide[2],
        wide_bottom=wide[3],
        plates=" | ".join(plates(model, nodes)),
    )


def script_case(models, scripts, anchor):
    n = int(anchor["anchor"].split("-")[0])
    s, t = int(anchor["seq"]), int(anchor["clock"])
    d, blocks = scripts.get(n)
    for bank, lo, hi in blocks:
        parsed = resource(d, lo, hi)
        if s in parsed.table[:-1]:
            index = parsed.table.index(s)
            e = parsed.table[index + 1]
            require(
                index in {i for i, _ in parsed.items} and t <= fmt(d, s + 2, "H")[0],
                "sequence",
            )
            cases = [inspect(model, d, s, e, t) for model in models]
            require(cases[0] == cases[1], "host optimisation disagreement")
            nodes, metrics = cases[0]
            return dict(
                anchor=anchor["anchor"],
                bank=bank,
                sequence=index,
                seq=s,
                clock=t,
                **metrics,
            ), nodes
    raise ValueError("unknown script block")


def tiles_from_seed(root, sample):
    """Confirm the ordinary scene basis and layer-zero map layout, not the live
    phase/contents at the later screenshot. Some states predate the camera cut."""
    import zipfile

    name = sample["anchor"]
    (path,) = root.glob("fresh*/" + name + ".p2s")
    require(
        sha256(path.read_bytes()).hexdigest() == sample["state"], "state hash " + name
    )
    header = json.loads(path.with_suffix(".json").read_bytes())
    require(
        header["state"] == sample["state"]
        and [int(sample["seq"]), int(sample["clock"])] in header["cursor"],
        "seed timeline",
    )
    with zipfile.ZipFile(path) as z:
        b = z.read("eeMemory.bin")

    def u32(a):
        return fmt(b, a, "I")[0]

    # SceneLayer.info, LayerInfo.pose, MapState.maps and the first TileMap.
    layer = u32(0x6892F0 + 1044)
    require(
        fmt(b, layer + 208 + 96, "16f")
        == (2, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 2048, 2048, 0, 1)
        and not b[layer + 2160]
        and fmt(b, layer + 1600 + 520, "f") == (1.0,),
        "ordinary scene",
    )
    maps = u32(layer + 1600 + 528)
    head, tiles, entries, grid = fmt(b, maps, "4I")
    require(tiles == head + 4 and b[head + 1] > 0, "map header")
    x, y, rate, _, dx, dy, n, w, h, cols, lines, alpha, flags = fmt(b, tiles, "2h4fH6B")
    require(
        entries == tiles + 36 and grid == entries + 8 * n and cols * w and lines * h,
        "map layout",
    )
    ids = fmt(b, grid, f"{cols * lines}H")
    valid = [str(j) for j in range(lines) if max(ids[j * cols : (j + 1) * cols]) < n]
    shift = fmt(b, layer + 1600 + 4, "f")[0]
    return dict(
        anchor=name,
        lead=header["advance"],
        x=x,
        y=y,
        w=w,
        h=h,
        cols=cols,
        lines=lines,
        dy=dy,
        seed_y=shift,
        mask=flags & 15,
        valid_rows=" ".join(valid),
    )


def first_row(tile, top):
    # The first row can be shorter after scroll. Only apply the equal-pitch
    # formula on a fixed, unshifted base, as in emit_mesh.c:73-103.
    if float(tile["dy"]) or float(tile["seed_y"]):
        return None
    y, h, n = (int(tile[k]) for k in ("y", "h", "lines"))
    for i in range(n):
        if y + (i + 1) * h >= top:
            return i, y + i * h
    return None


def mesh_prediction(q, tile):
    """Solve the leftmost source coordinates analytically for a single map.
    Negative-space deficit before alpha, foreground, v21 adjustments or rounding.
    """
    a = math.radians(float(q["degrees"]))
    c, s = math.cos(a), math.sin(a)
    sx, sy = float(q["scale_x"]), float(q["scale_y"])
    x, y = q["camera_x"], q["camera_y"]
    old = first_row(tile, q["old_top"])
    new = first_row(tile, q["wide_top"])
    left = int(tile["x"])
    # For positive c*sx, visible screen columns start after this intercept.
    # For positive s*sx, an omitted row also gives a left-hand boundary.
    edges = []
    fixed = []
    for row in CROP:
        v = row / 2 - 112
        col = (left - x + sy * v * s) / (c * sx) if c * sx > 1e-5 else -math.inf

        def cut(selected):
            top = (
                (selected[1] - y - sy * v * c) / (s * sx)
                if selected and s * sx > 1e-5
                else -math.inf
            )
            return max(0, 320 + 1.5 * max(col, top))

        edges.append(cut(old))
        fixed.append(cut(new))

    def compact(v):
        return " ".join(f"{p:.1f}" for p in v) if max(v) > 0.05 else ""

    return dict(
        first_y=old[1] if old else "",
        expanded_y=new[1] if new else "",
        left_deficit=compact(edges),
        after_y_only=compact(fixed),
    )


def focus_actor(model, nodes):
    """Trace the previously isolated silhouette. Do not treat the origin as a pixel."""
    a = nodes[10]
    require(
        (a.offset, a.parent, a.kind, a.scene) == (23164, 9, 128, False), "actor branch"
    )
    parent = nodes[a.parent]
    require(parent.kind == 1 and not parent.scene and parent.parent == 0, "controller")
    require(
        fmt(parent.image, 0, "3h") == (0, 0, 0)
        and fmt(parent.image, 8, "3f") == (4096.0, 4096.0, 0.0)
        and parent.image[20:24] == bytes((1, 1, 1, 128)),
        "tint-only at sample",
    )
    require(
        nodes[6].kind == 130
        and nodes[6].parent == 0
        and nodes[14].kind == 1
        and nodes[14].parent == 0,
        "sibling tracks",
    )
    for i in (6, 9, 10, 14):
        n = nodes[i]
        x, y = fmt(n.image, 0, "2h")
        wx, wy, xx, xy = model.project(nodes, i)[:4]
        if i == 10:
            require(
                (x, y) == (244, -159)
                and 444.87 < wx < 444.9
                and xy
                and min(abs(wx), abs(wy) - 224) <= 240,
                "rotated gate",
            )
        yield dict(
            node=i,
            offset=n.offset,
            parent=n.parent,
            kind=n.kind,
            first=n.start,
            next=n.stop,
            local_x=x,
            local_y=y,
            world_x=f"{wx:.3f}",
            world_y=f"{wy:.3f}",
            parent_xx=f"{xx:.5f}",
            parent_xy=f"{xy:.5f}",
            bit6=int(n.scene),
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--cache", type=Path, help="optional decoded archive, checked against RE1-S"
    )
    p.add_argument(
        "--states", type=Path, help="optional work/widesim for old .p2s maps"
    )
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    samples = rows(DOC / "wide-samples.csv")
    centered = [s for s in samples if s["delta"] == "0"]
    require(
        len({s["anchor"] for s in centered}) == len(centered) == 21
        and len({(s["anchor"], s["clock"]) for s in samples}) == len(samples) == 26,
        "anchor coverage",
    )
    maps = DOC / "wide-maps.csv"
    if args.states:
        record([tiles_from_seed(args.states, s) for s in centered], maps, args.write)
    tiles = {q["anchor"]: q for q in rows(maps)}
    require(tiles.keys() == {s["anchor"] for s in samples}, "seed layouts")
    out = []
    actors = []
    with TemporaryDirectory() as tmp:
        scripts = Scripts(args.cache)
        models = [Geometry(tmp, k) for k in ("-O0", "-O2")]
        for a in samples:
            q, nodes = script_case(models, scripts, a)
            q.update(mesh_prediction(q, tiles[q["anchor"]]))
            if q["anchor"] == "316-1873":
                actors = list(focus_actor(models[0], nodes))
                require(actors == list(focus_actor(models[1], nodes)), "actor poses")
            out.append(q)
    record(out, DOC / "wide-geometry.csv", args.write)
    record(actors, DOC / "wide-actor.csv", args.write)
    print(
        len(centered),
        "anchors,",
        len(out),
        "script clocks,",
        sum(bool(r["plates"]) for r in out),
        "with candidate quads,",
        sum(bool(r["left_deficit"]) for r in out),
        "with a base-map deficit",
    )


if __name__ == "__main__":
    main()
