"""Validate SP TBG structure, tile packets and native playback against EE.

The static scans use synthetic transforms and no image output. The live checks
compare only the captured display lists, excluding DMA texture uploads.
"""

import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import struct
import tempfile

from capture_menu import JP, member_map, scan_iso9660
from capture_tiles import CASES, SAMPLES, SPANS, STATE
from check_demos import assets, groups, u32
from check_world import eq, field, image, joined_ranges, mem, records, specs_at, write
from srwz.codec import decode_production
from srwz.tim2 import parse_tim2
from test_tiles import TileReplay, fixture, oracle

EMPTY = {88, 117, 139}
MAPS = 0x688D38
SCANS = {
    "whole": ((-8192, 8192, -8192, 8192), False, (0, 0)),
    "normal": ((-160, 160, -112, 112), False, (0, 0)),
    "wide": ((-214, 214, -112, 112), False, (0, 0)),
    "turned": ((-224, 224, -192, 192), True, (-17, 33)),
}
HEADER = struct.Struct("<hhffffH6B4B4x")
ENTRY = struct.Struct("<HH4B")


@dataclass
class Layer:
    x: int
    y: int
    rate: float
    dx: float
    dy: float
    w: int
    h: int
    nx: int
    ny: int
    blend: int
    mask: int
    rgba: tuple
    grid: tuple
    tiles: dict
    table: int
    mapping: int
    count: int


@dataclass
class Background:
    block: bytes
    headers: bytes
    layers: list
    alias: int

    @property
    def capacity(self):
        return sum((m.nx + 1) * (m.ny + 1) for m in self.layers)


def background(data, index):
    """Interpret the same two chunks that load_background passes to read_maps."""
    eq(struct.unpack_from("<4I", data), (2, 32, 0, 16), "TBG directory")
    eq(u32(data, 24) + 32, len(data), "outer length")
    eq(u32(data, 20) + 48, len(data), "inner length")
    a, b, c = struct.unpack_from("<3I", data, 32)
    flags = u32(data, 48)
    eq((a, b), (0, 16), "map start")
    block = data[48 + b : 48 + c]
    if index in EMPTY:
        eq((flags, c + 48, any(block)), (1, len(data), False), "empty background")
        # 88 has no map header at all. Do not read a count past the end.
        eq(len(block), 0 if index == 88 else 16, "empty map size")
        return Background(block, b"", [], 0)
    eq(flags, 0x101, "single TIM2 bank")
    end = 48 + u32(data, 44)
    mt = parse_tim2(data, offset=48 + c, limit=end)
    eq((mt.end, end), (len(data), len(data)), "end of textures")
    if not 1 <= len(mt.pictures) <= 8 or not 1 <= block[1] <= 64:
        raise ValueError("texture or layer capacity")
    headers = b"".join(data[p.offset : p.offset + 32] for p in mt.pictures)
    palettes = (mt.pictures[0].clut_color_count + 255) // 256
    if not 1 <= palettes <= 8:
        raise ValueError("palette capacity")
    for p in mt.pictures:
        eq((p.image_type, p.width, p.height), (5, 512, 256), "image page size")
    at = 4
    layers = []
    alias = 0
    for i in range(block[1]):
        x, y, rate, _, dx, dy, n, w, h, nx, ny, blend, mask, *color = (
            HEADER.unpack_from(block, at)
        )
        at += HEADER.size
        if min(nx, ny, w, h, n) <= 0 or max(nx * w, ny * h) > 8192:
            raise ValueError("unsafe layer size")
        if (
            min(x, y) < -4096
            or max(x + nx * w, y + ny * h) > 4096
            or mask & 15 not in (1, 2, 4, 8)
        ):
            raise ValueError("unexpected tile extent or pass")
        grid_at = at + n * ENTRY.size
        grid = struct.unpack_from(f"<{nx * ny}H", block, grid_at)
        tiles = {}
        for ident, uses in Counter(grid).items():
            if ident >= n:
                eq(
                    (index in (37, 38), i, n, ident, uses),
                    (True, 0, 3, 3, 8),
                    "descriptor overlap",
                )
                eq(grid[24:], (3,) * 8, "last map row")
                eq(
                    block[grid_at : grid_at + 8],
                    bytes(8),
                    "overlap with first grid cells",
                )
                alias += uses
            tile = ENTRY.unpack_from(block, at + ident * ENTRY.size)
            u, v, group, picture, palette, extra = tile
            if group or extra or picture >= len(mt.pictures) or palette >= palettes:
                raise ValueError("unknown texture reference")
            p = mt.pictures[picture]
            if u + w > p.width or v + h > p.height:
                raise ValueError("UV outside texture")
            tiles[ident] = tile
        layers.append(
            Layer(
                x,
                y,
                rate,
                dx,
                dy,
                w,
                h,
                nx,
                ny,
                blend,
                mask,
                tuple(color),
                grid,
                tiles,
                at,
                grid_at,
                n,
            )
        )
        at = grid_at + ((nx * ny + 1) // 2) * 4
    if not 0 <= len(block) - at < 16:
        raise ValueError("map padding")
    eq(alias, 8 if index in (37, 38) else 0, "overlap count")
    return Background(block, headers.ljust(256, b"\0"), layers, alias)


def load():
    members = member_map(scan_iso9660(JP))
    seg, blob = (members["BTL/TBG." + kind] for kind in ("SEG", "BIN"))
    with JP.open("rb") as f:
        f.seek(seg.extent_lba * 2048)
        offsets = [v for (v,) in struct.iter_unpack("<I", f.read(seg.size))]
        eq(
            (len(offsets), offsets[0], offsets[-1]),
            (156, 0, blob.size),
            "TBG directory",
        )
        for i, (a, b) in enumerate(zip(offsets, offsets[1:])):
            if not a < b or (a | b) & 15:
                raise ValueError("TBG offset order")
            f.seek(blob.extent_lba * 2048 + a)
            decoded = decode_production(f.read(b - a)).output
            yield i, background(decoded, i)


def spans(origin, step, count, offset, lo, hi):
    """Subdivide an interval at the translated tile boundaries, then intersect."""
    extent = count * step
    cuts = [0] + list(range(step - offset % step, extent, step)) + [extent]
    for a, b in zip(cuts, cuts[1:]):
        if origin + a <= hi and origin + b >= lo:
            tile, local = divmod((a + offset) % extent, step)
            yield tile, local, origin + a, b - a


def rectangles(m, bounds, shift):
    x0, x1, y0, y1 = bounds
    cols = list(spans(m.x, m.w, m.nx, shift[0], x0, x1))
    for row, v, y, h in spans(m.y, m.h, m.ny, shift[1], y0, y1):
        for col, u, x, w in cols:
            ident = m.grid[row * m.nx + col]
            a, b, _, picture, palette, _ = m.tiles[ident]
            yield x, y, w, h, a + u, b + v, picture, palette


def scan_packets(bg, mode, pages, packet):
    """Reconstruct every register word without reading the C emitter's internals."""
    bounds, rotated, shift = SCANS[mode]

    def screen(x, y):
        return (8192 - y, 8192 + x) if rotated else (8192 + x, 8192 + y)

    size = 288 if rotated else 224
    eq(len(packet) * 16, len(pages) * size, "packet count")
    expected = bytearray()
    i = 0
    for m in bg.layers:
        red, green, blue, alpha = m.rgba
        for x, y, w, h, u, v, pic, pal in rectangles(m, bounds, shift):
            off = i * 16
            eq(pages[off : off + 4], bytes((17, 0, pic, 4)), "image key")
            eq(pages[off + 8 : off + 12], bytes((17, 0, pal, 2)), "palette key")
            base, colors = struct.unpack_from("<H6xH", pages, off + 6)
            tex = struct.unpack_from("<Q", bg.headers, pic * 32 + 24)[0]
            tex = (
                (tex & 0x00F80003FC0FC000) | base | (colors << 37) | 0x2000000401300000
            )
            clamp = (
                10 | (u << 4) | ((u + w - 1) << 14) | (v << 24) | ((v + h - 1) << 34)
            )
            records = [
                (0x1000000000000007, 14),
                (0, 63),
                (tex, 6),
                (96 if m.mask & 16 else 0, 20),
                (clamp, 8),
                (0, 73),
                (m.blend, 66),
                (0x5000F, 71),
                (0x90AA400000008001, 0x434343431)
                if rotated
                else (0x50AB400000008001, 0x43431),
                (red | green << 32, blue | alpha << 32),
            ]
            corners = [(0, 0), (w, 0), (0, h), (w, h)] if rotated else [(0, 0), (w, h)]
            for dx, dy in corners:
                sx, sy = screen(x + dx, y + dy)
                records.extend(
                    [((u + dx) << 4 | (v + dy) << 36, 0), (sx << 4 | sy << 36, 0x7E0C0)]
                )
            expected.extend(
                struct.pack(
                    f"<{2 * len(records)}Q",
                    *(value for pair in records for value in pair),
                )
            )
            i += 1
    eq(bytes(expected), packet, mode + " independent packet")
    return i


def offline(out, engines):
    result = []
    for i, bg in load():
        digest = hashlib.sha256(bg.block)
        layers = bg.layers
        count = {mode: 0 for mode in SCANS}
        if layers:
            for mode, (bounds, turn, shift) in SCANS.items():
                inputs = (
                    *fixture(bounds, rotated=turn, shift=shift),
                    bg.headers,
                    bg.block,
                    bg.capacity,
                )
                state, keys, packet = engines[0].play(*inputs)
                eq(engines[1].play(*inputs), (state, keys, packet), "O0 vs O2")
                eq(u32(state, 512), 1, "scroll counter")
                for j, m in enumerate(layers):
                    expected = (shift[0] + 0.5 * m.rate + m.dx, shift[1] + m.dy)
                    actual = struct.unpack_from("<ff", state, j * 8)
                    if any(abs(a - b) > 0.00001 for a, b in zip(actual, expected)):
                        raise ValueError("shift mismatch")
                count[mode] = scan_packets(bg, mode, keys, packet)
                digest.update(state + keys + packet)
        extents = Counter(m.w * m.nx for m in layers)
        result.append(
            dict(
                slot=i,
                layers=len(layers),
                entries=sum(m.count for m in layers),
                overlap=bg.alias,
                **count,
                widths=" ".join(f"{w}x{extents[w]}" for w in sorted(extents)),
                replay=digest.hexdigest(),
            )
        )
    eq(sum(r["whole"] for r in result), 98183, "all cells")
    eq(sum(r["layers"] for r in result), 4343, "layers")
    write(out, result)
    print(
        "offline",
        len(result),
        {k: sum(r[k] for r in result) for k in ("layers", "overlap", *SCANS)},
    )


def choose(events, pc):
    return [r for r in events if field(r, "pc") == pc]


def single(events, pc):
    (r,) = choose(events, pc)
    return r


def page_checks(events, engines, stamp):
    before = None
    counts = Counter()
    for r in events:
        pc = field(r, "pc")
        if pc == 0x2FE1A0:
            if before is not None:
                raise ValueError("nested texture page lookup")
            before = r
        if pc != 0x2FE460:
            continue
        if before is None:
            raise ValueError("missing texture page entry")
        entry = before
        before = None
        ra = field(entry, "ra")
        owner, table = {
            0x2FC4B4: ("map", 0x68B5C0),
            0x2FC50C: ("map", 0x68B6C2),
            0x2F87C8: ("sprite", 0x68B5C0),
            0x2F8828: ("sprite", 0x68B6C2),
        }[ra]
        eq(
            (entry["frame"], field(entry, "a0"), field(r, "a0"), field(r, "ra")),
            (r["frame"], table, table, ra),
            "page caller",
        )
        key = bytes(field(entry, k) & 255 for k in ("a1", "a2", "a3", "t0"))
        pages = mem(entry, "a0:258")
        slot, expect = oracle(pages, key)
        eq(field(r, "v0"), table + slot * 8, "selected page")
        eq(mem(r, "a0:258"), expect, "page contents")
        for engine in engines:
            eq(engine.page(pages, key), (slot, expect), "host page selection")
        counts[owner] += 1
        counts["miss" if expect[slot * 8 + 6] == 0 else "hit"] += 1
        stamp.update(pages + key + bytes((slot,)) + expect)
    if before is not None:
        raise ValueError("unterminated lookup")
    return counts


def check_pass(bg, events, engines, stamp):
    begin = single(events, 0x2FBBA0)
    end = single(events, 0x2FD000)
    block = single(events, 0x2FBBF0)
    sprite = mem(begin, "a1:40")
    pose = mem(begin, "a2:192")
    mask = u32(sprite, 36)
    state = mem(block, "v1:560")
    eq(
        (field(begin, "a0"), field(block, "v1"), u32(state, 528), u32(state, 532)),
        (0x68B5C0, u32(sprite, 32), MAPS, 17),
        "renderer map state",
    )
    eq((u32(sprite, 24), begin["frame"]), (1, end["frame"]), "map pass")
    heads = choose(events, 0x2FBC80)
    eq(len(heads), len(bg.layers), "layer visits")
    bank_base = field(heads[0], "v1") - 4
    for j, (m, row) in enumerate(zip(bg.layers, heads)):
        eq(field(row, "fp"), MAPS + 4 + 12 * j, "map pointer")
        h, a, g = struct.unpack("<III", mem(row, "fp:12"))
        eq(
            (h, a, g),
            (bank_base + m.table - 36, bank_base + m.table, bank_base + m.mapping),
            "packed layer",
        )
        eq(mem(row, "v1:36"), bg.block[m.table - 36 : m.table], "tile header")
        eq(field(row, "a0"), mask, "layer pass")
    before = choose(events, 0x2FE1A0)
    after = choose(events, 0x2FE460)
    hits = choose(events, 0x2FC404)
    grid = choose(events, 0x2FC3F8)
    output = choose(events, 0x2FC538)
    total = len(hits)
    eq(
        (len(grid), len(output), len(before), len(after)),
        (total, total, 2 * total, 2 * total),
        "tile events",
    )
    initial = (
        b"".join(mem(e, "a0:258") for e in before[:2])
        if total
        else fixture((0, 0, 0, 0))[3]
    )
    inputs = state, sprite, pose, initial, bg.headers, bg.block, bg.capacity
    updated, keys, host = engines[0].play(*inputs)
    eq(engines[1].play(*inputs), (updated, keys, host), "host optimizations")
    eq(u32(updated, 512), u32(state, 512) + u32(state, 536), "map time step")
    eq(len(keys), total * 16, "two selected pages per tile")
    stride = 288 if any(struct.unpack_from("<f", pose, i)[0] for i in (4, 16)) else 224
    alias = 0
    packet = bytearray()
    for i, (src, ref, draw) in enumerate(zip(grid, hits, output)):
        j = (field(src, "fp") - MAPS - 4) // 12
        m = bg.layers[j]
        eq(field(src, "fp"), MAPS + 4 + 12 * j, "map index")
        eq(mem(src, "fp:12"), mem(heads[j], "fp:12"), "grid owner")
        eq(mem(ref, "fp:12"), mem(heads[j], "fp:12"), "tile owner")
        eq(field(ref, "t1"), bank_base + m.table, "table base")
        eq(field(ref, "t2"), bank_base + m.mapping, "grid base")
        offset = field(src, "a2") - field(ref, "t2")
        if not m.mask & mask or offset % 2 or not 0 <= offset < len(m.grid) * 2:
            raise ValueError("grid index or mask")
        ident = m.grid[offset // 2]
        eq(mem(src, "a2:2"), struct.pack("<H", ident), "tile number")
        eq(field(ref, "a2"), ident * 8, "descriptor stride")
        addr = bank_base + m.table + 8 * ident
        eq((field(ref, "s3"), field(draw, "s3")), (addr, addr), "descriptor address")
        tile = ENTRY.pack(*m.tiles[ident])
        eq(mem(ref, "s3:8"), tile, "descriptor fetch")
        eq(mem(draw, "s3:8"), tile, "descriptor use")
        if ident == m.count:
            alias += 1
            eq(
                (j, addr, mem(ref, "t2:8")),
                (0, field(ref, "t2"), bytes(8)),
                "descriptor in grid",
            )
        pic = m.tiles[ident][3]
        eq(mem(draw, "s2:32"), bg.headers[32 * pic : 32 * pic + 32], "picture header")
        for k in (0, 1):
            entry, ret = before[2 * i + k], after[2 * i + k]
            eq(field(entry, "ra"), (0x2FC4B4, 0x2FC50C)[k], "page use")
            group = "s7" if not k else "s1"
            eq(field(draw, group), field(ret, "v0"), "page address")
            idx = (field(ret, "v0") - field(ret, "a0")) // 8
            page = mem(ret, "a0:258")[idx * 8 : idx * 8 + 8]
            eq(
                mem(draw, group + ":8"),
                page[:6] + b"\x01" + page[7:],
                "texture resident",
            )
            key = bytes(field(entry, z) & 255 for z in ("a1", "a2", "a3", "t0"))
            off = i * 16 + k * 8
            eq(
                keys[off : off + 8],
                key + bytes((idx, page[6])) + page[:2],
                "host page sequence",
            )
        raw = bytes.fromhex(draw["packet"])[:stride]
        eq(len(raw), stride, "complete tile packet")
        packet.extend(raw)
    eq(host, bytes(packet), "ARMSX2 vs host GS packets")
    stamp.update(sprite + pose + state + keys + host)
    return mask, state, updated, total, alias, len(packet)


def live(root, joined, out, engines):
    jp = image("jp")
    blob = joined.read_bytes()
    ranges = joined_ranges(blob, jp, *specs_at("RE1-P"))
    for pc, size in SPANS:
        ranges[pc] = jp[pc - 0x100000 : pc - 0x100000 + size]
    checked = sum(map(len, ranges.values()))
    maps = {k: b for k, b in load() if k in (37, 38)}
    lists = {i: r for i, _, r in groups(jp, assets(), "ST")}
    result = []
    for slot, want in CASES.items():
        path = root / f"st{slot}"
        meta = json.loads((path / "meta.json").read_text())
        eq(
            (meta["slot"], meta["target"], meta["checked"], meta["joined"]),
            (slot, want, checked, hashlib.sha256(blob).hexdigest()),
            "recording metadata",
        )
        trace = list(records(path))
        mode = single(trace, 0x2ECED0)
        eq((field(mode, "a1"), field(mode, "t0")), (4, slot), "ST mode")
        for i, r in enumerate(choose(trace, 0x2E9170)):
            eq(u32(mem(r, STATE), 8), i, "theatre position")
            raw = lists[slot][i][1]
            eq(mem(r, "a0:2048")[: len(raw)], raw, "theatre record")
        frames = {}
        index = -1
        for r in trace:
            pc = field(r, "pc")
            if pc == 0x2E9170:
                index += 1
                active = None
            if pc == 0x2FF8DC:
                active = field(r, "v0")
            if pc in SAMPLES:
                eq(index, want, "captured record")
                frames.setdefault((r["frame"], active), []).append(r)
        eq([n for _, n in frames], [38, 37] if slot == 24 else [38], "map order")
        eq(sorted(n for _, n in frames), meta["samples"], "requested maps")
        for (frame, n), events in frames.items():
            sha = hashlib.sha256()
            counts = page_checks(events, engines, sha)
            start = [i for i, r in enumerate(events) if field(r, "pc") == 0x2FBBA0]
            ends = [i + 1 for i, r in enumerate(events) if field(r, "pc") == 0x2FD000]
            eq((len(start), len(ends)), (2, 2), "opening and closing pass")
            passes = [
                check_pass(maps[n], events[a:b], engines, sha)
                for a, b in zip(start, ends)
            ]
            a, b = passes
            eq((a[0], b[0]), (7, 8), "pass masks")
            eq(a[2], b[1][:516], "scroll state between passes")
            eq(a[4] + b[4], 4, "visible fourth descriptor count")
            eq(counts["map"], 2 * (a[3] + b[3]), "page count")
            result.append(
                dict(
                    slot=slot,
                    record=want,
                    background=n,
                    frame=frame,
                    left=struct.unpack_from("<h", a[1], 540)[0],
                    right=struct.unpack_from("<h", a[1], 542)[0],
                    opening=a[3],
                    closing=b[3],
                    overlap=a[4] + b[4],
                    packet=a[5] + b[5],
                    tile_pages=counts["map"],
                    sprite_pages=counts["sprite"],
                    hit=counts["hit"],
                    miss=counts["miss"],
                    checked=checked,
                    joined=meta["joined"],
                    snapshot=sha.hexdigest(),
                )
            )
            print(
                "ST", slot, want, "TBG", n, frame, counts, "bytes", a[5] + b[5], "MATCH"
            )
    write(out, result)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--maps", type=Path)
    p.add_argument("--traces", type=Path)
    p.add_argument("--joined", type=Path)
    p.add_argument("--live", type=Path)
    args = p.parse_args()
    if not (args.maps or args.live) or (
        args.live and not (args.traces and args.joined)
    ):
        p.error("use --maps FILE or --live FILE --traces DIR --joined RE1-P.elf")
    with tempfile.TemporaryDirectory() as tmp:
        engines = [TileReplay(tmp, level) for level in ("-O0", "-O2")]
        if args.maps:
            offline(args.maps, engines)
        if args.live:
            live(args.traces, args.joined, args.live, engines)


if __name__ == "__main__":
    main()
