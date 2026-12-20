"""Check GS pairs from captured type-0 draws and all 19 packet writers."""

import argparse
from collections import Counter
import hashlib
import itertools
import json
import math
from pathlib import Path
import struct
import tempfile

from capture_sprites import (
    CASES,
    CORNERS,
    COUNT,
    CURSOR,
    DONE,
    ENTER,
    SOLID,
    SPANS,
    STRIDE,
    TEX,
    WATCH,
    cursor,
)
from check_world import (
    eq,
    field,
    image,
    joined_ranges,
    mem,
    records,
    specs_at,
    write,
)
from test_sprites import WRITERS, SpriteReplay, compare_draw, fixture, page_result, path

ALL = {p for group in WRITERS.values() for p in group}
FOUR = struct.Struct("<16f")


def sweep(engines, out):
    counts = Counter()
    sizes = Counter()
    digest = {pc: hashlib.sha256() for pc in ALL}
    # 19 bits plus two matrices. Reuse the independent page and vector inputs.
    for turned in (False, True):
        for flags in range(0, 128, 16):
            args, vertices = fixture(0, 0, flags, turned)
            icon = bytearray(args[0])
            for surface, shape, tfx in itertools.product(
                range(256), range(64), range(4)
            ):
                icon[28:31] = bytes((tfx, surface, shape))
                pc, packet = compare_draw(engines, (bytes(icon), *args[1:]), vertices)
                counts[pc] += 1
                sizes[pc] += len(packet)
                digest[pc].update(icon[28:32] + bytes([turned]) + packet)
        print("turned", turned, "cumulative", sum(counts.values()), flush=True)
    eq(set(counts), ALL, "packet writers")
    eq(sum(counts.values()), 1 << 20, "flag sweep size")
    write(
        out,
        [
            dict(
                pc=hex(pc),
                calls=counts[pc],
                size=sizes[pc],
                replay=digest[pc].hexdigest(),
            )
            for pc in sorted(ALL)
        ],
    )
    print("sweep", len(counts), "writers", sum(sizes.values()), "bytes MATCH")


def verify_call(engines, slot, stamp, rows, changes):
    a, d, c, b = rows
    f = a["frame"]
    eq([x["frame"] for x in rows], [f] * 4, "draw frame")
    eq(field(a, "ra"), 0x2FD0D4, "submit_bins")
    eq(field(a, "a0"), 0x68B5C0, "renderer")
    for row in rows[1:]:
        for saved, arg in zip(("s5", "s4", "s3"), ("a0", "a1", "a2")):
            eq(field(row, saved), field(a, arg), "renderer arguments")
    icon, pose, pages = (mem(a, k) for k in ("a1:64", "a2:192", "a0:516"))
    textured = not icon[29] & 64
    eq(
        [field(x, "pc") for x in rows],
        [ENTER, TEX if textured else SOLID, CORNERS[int(textured)], DONE],
        "draw path",
    )
    eq(icon[24:28], bytes(4), "draw type")
    eq(icon[31] & 128, 0, "draw enabled")
    pic = mem(d, "s7:32") if textured else bytes(32)
    eq((len(mem(d, CURSOR)), len(mem(b, CURSOR))), (4, 4), "cursor data")
    packet = bytes.fromhex(b["packet"])
    eq(cursor(b) - cursor(d), len(packet), "packet length")
    vs = mem(c, "sp:448")[384:]
    vertices = FOUR.unpack(vs)
    if not all(math.isfinite(v) and abs(v) < 1e6 for v in vertices):
        raise ValueError("unexpected VU range")
    writer = path(icon, vertices)
    expected_pages, keys = page_result(icon, pages, pic)
    eq(expected_pages, mem(b, "s5:516"), "final EE page tables")
    normal = None
    for engine in engines:
        xyz, tables, lookups, actual = engine.play(icon, pose, pages, pic)
        eq(xyz, vs, "four original VU corners")
        eq(tables, expected_pages, "native page tables")
        eq(lookups, keys, "native texture lookups")
        eq(actual, packet, "original GS pairs")
        control = engine.play(icon, pose, pages, pic, chop=False)
        if normal is not None:
            eq(control, normal, "nearest control between optimizations")
        normal = control
    default, other_pages, other_keys, other_packet = normal
    eq((other_pages, other_keys), (expected_pages, keys), "nearest page tables")
    peer = FOUR.unpack(default)
    other = path(icon, peer)
    for data in (
        icon,
        pose,
        pages,
        pic,
        vs,
        expected_pages,
        packet,
        default,
        other_packet,
    ):
        stamp.update(data)
    if writer != other:
        changes.append(
            dict(
                slot=slot,
                frame=f,
                object=hex(field(a, "a1")),
                x0=vertices[0],
                x2=vertices[8],
                nearest0=peer[0],
                nearest2=peer[8],
                size=len(packet),
                nearest_size=len(other_packet),
                pc=hex(writer),
                nearest=hex(other),
            )
        )
    return writer, Counter(
        calls=1,
        texture=int(textured),
        size=len(packet),
        corners=int(default != vs),
        different=int(other_packet != packet),
        switches=int(writer != other),
    )


def live(engines, traces, joined, out, switches):
    elf = joined.read_bytes()
    digest = hashlib.sha256(elf).hexdigest()
    ranges = joined_ranges(elf, image("jp"), *specs_at("RE1-Q"))
    checked = sum(map(len, ranges.values())) + sum(size for _, size in SPANS)
    result, changes = [], []
    for slot in CASES:
        folder = traces / f"st{slot}"
        meta = json.loads((folder / "meta.json").read_text())
        eq(
            (meta["slot"], meta["joined"], meta["checked"]),
            (slot, digest, checked),
            "capture inputs",
        )
        stamp = hashlib.sha256()
        counts, paths, frames = Counter(), Counter(), Counter()
        selected = loaded = 0
        stream = records(folder)
        for row in stream:
            pc = field(row, "pc")
            if pc in WATCH:
                if pc == 0x2ECED0:
                    eq(field(row, "t0"), slot, "ST slot")
                    selected += 1
                elif pc == 0x2E9170:
                    loaded += 1
                    stamp.update(mem(row, "a0:2048"))
                else:
                    raise ValueError("unexpected list exit")
                continue
            eq(pc, ENTER, "start of sprite")
            if selected != 1 or not loaded:
                raise ValueError("draw without ST load")
            items = [row, *itertools.islice(stream, 3)]
            eq(len(items), 4, "complete draw records")
            writer, totals = verify_call(engines, slot, stamp, items, changes)
            paths[writer] += 1
            frames[row["frame"]] += 1
            counts += totals
        eq(selected, 1, "ST selection")
        times = [
            meta["start"] + STRIDE * k + j
            for k in range(1, COUNT + 1)
            for j in range(2)
        ]
        eq(meta["samples"], [[t, frames[t]] for t in times], "adjacent sample pairs")
        eq(sum(frames[t] for t in times), counts["calls"], "all draw calls")
        result.append(
            dict(
                slot=slot,
                first=times[0],
                last=times[-1],
                samples=len(times),
                active=len(frames),
                loads=loaded,
                **{
                    k: counts[k]
                    for k in (
                        "calls",
                        "texture",
                        "size",
                        "corners",
                        "different",
                        "switches",
                    )
                },
                paths=" ".join(f"{pc:x}={n}" for pc, n in sorted(paths.items())),
                checked=checked,
                joined=digest,
                snapshot=stamp.hexdigest(),
            )
        )
        print("ST", slot, counts, "MATCH", flush=True)
    eq(len(changes), sum(r["switches"] for r in result), "rectangle switches")
    write(out, result)
    write(switches, changes)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("sweep", "traces", "joined", "live", "switches"):
        p.add_argument("--" + name, type=Path)
    a = p.parse_args()
    if not (a.sweep or a.live) or (
        a.live and not (a.traces and a.joined and a.switches)
    ):
        p.error(
            "use --sweep FILE or --traces DIR --joined RE1-Q.elf --live FILE --switches FILE"
        )
    with tempfile.TemporaryDirectory() as out:
        engines = [SpriteReplay(out, level) for level in ("-O0", "-O2")]
        if a.sweep:
            sweep(engines, a.sweep)
        if a.live:
            live(engines, a.traces, a.joined, a.live, a.switches)
