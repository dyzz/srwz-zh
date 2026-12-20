"""Check normal-battle object captures against the reconstructed EE fields."""

import argparse
import json
import struct
from collections import Counter
from copy import deepcopy
from pathlib import Path

from capture_nodes import CASES, NODES
from check_world import WORLD, check, eq, field, image, mem, records, write

RENDERER = 0x68B5C0
SHADOWS = RENDERER + 0xCC490
PORTRAITS = 0x75E770
SLOTS = 0x487A80
ACTORS = {
    WORLD + 1040 + 5312 * side + 48 + 1296 * index: side
    for side in range(2)
    for index in range(4)
}


def u32(buf, start):
    return struct.unpack_from("<I", buf, start)[0]


def regs(row, names):
    return tuple(field(row, key) for key in names.split())


def actor(before, after, const):
    a = field(before, "a0")
    eq(field(after, "s0"), a, "actor identity")
    sign = -1 if ACTORS[a] else 1
    expected = bytearray(mem(before, "a0:1296"))
    staged = bool(expected[271] or expected[269] >= 128)
    expected[16] = 5 if staged else 4
    if staged:
        expected[864:1056] = mem(before, "@69be90:192")
        height, depth, scale = const
        sx, sy = struct.unpack_from("<ff", expected, 928)
        _, y, z = struct.unpack_from("<fff", expected, 944)
        distance = struct.unpack_from("<f", expected, 1248)[0]
        struct.pack_into("<ff", expected, 928, sx * scale * sign, sy * scale)
        struct.pack_into("<fff", expected, 944, distance * sign, y + height, z + depth)
        expected[1260:1263] = bytes([0, 1, 0])
        expected[1264] = 1
        expected[1266:1268] = bytes([0, 1])
    eq(mem(after, "s0:1296"), bytes(expected), "actor staging transform")
    return "staged" if staged else "ready"


def shadow(before, after):
    slot, parent, owner, mode = regs(before, "a0 a1 a2 a3")
    eq((field(after, "v0"), owner, mode), (slot, parent + 32, 0), "shadow links")
    expected = bytearray(mem(before, "a0:304"))
    struct.pack_into("<II", expected, 0, owner, parent)
    expected[8:16] = mem(before, "a1:16")[8:16]
    expected[17] = 10
    w, h, z = struct.unpack_from("<HHh", expected, 288)
    sx, sy = struct.unpack(
        "<hh", struct.pack("<HH", (w * 32) & 65535, (h * 32) & 65535)
    )
    struct.pack_into("<4h3f", expected, 224, 0, 0, z, 0, sx, sy, 0)
    expected[244:248] = bytes([128] * 4)
    struct.pack_into("<II6h", expected, 248, 0, 0, 128, 128, 0, 0, -64, -64)
    expected[268:276] = bytes([66, 0, 57, 5, 0, 0, 0, 0])
    struct.pack_into("<I", expected, 284, 11)
    eq(mem(after, "v0:304"), bytes(expected), "shadow sprite")
    return "actorShadows" if parent in ACTORS else "otherShadows"


def direction(before, after):
    timeline = mem(before, "@75dc00:2816")
    index = u32(timeline, 2812)
    eq(index < 6, True, "turn index")
    reverse = u32(mem(before, "@75e730:12"), 0)
    if field(before, "pc") == 0x2ED460:
        reverse = field(before, "a1")
    side = u32(timeline, 468 * index + 4)
    # At jr ra the store to +0xd3178 in its delay slot is still pending.
    eq(regs(after, "a2 a1 v1"), (index, reverse, reverse ^ side), "turn direction")
    eq(field(after, "at") + 12664, RENDERER + 0xD3178, "direction write address")


def upload(seq, ref):
    begin, palette, source, image_block, pixels, dirty, done = seq
    state = mem(begin, "a0:156")
    base = u32(state, 0)
    slot, _, index = state[4:7]
    eq((field(begin, "a0"), state[152]), (PORTRAITS, 1), "dirty portrait")
    eq(slot < 4 and index < 12, True, "portrait bounds")
    data = base + index * (512 + 64 * 64 * 4)
    placed = SLOTS + slot * 8
    eq(regs(palette, "s1 s0"), (PORTRAITS, placed), "VRAM slot")
    eq(mem(palette, "s1:156"), state, "portrait source")
    entry = ref[placed - 0x100000 : placed - 0x100000 + 8]
    eq(mem(palette, "s0:8"), entry, "VRAM parameters")
    texture, clut, x, y = struct.unpack("<4h", entry)
    eq(regs(palette, "a1 a2 a3 t0 t1 t2 t3"), (clut, 1, 2, 0, 0, 16, 16), "CLUT")
    eq(field(source, "s2"), data, "portrait base")
    # t3 receives t2 in the image setup call's delay slot.
    eq(regs(image_block, "a1 a2 a3 t0 t1 t2"), (texture, 2, 0, x, y, 64), "texture")
    eq(field(pixels, "a1"), data + 512, "portrait pixels")
    eq(mem(dirty, "s1:156"), state, "pre-upload state")
    expected = bytearray(state)
    expected[152] = 0
    eq(mem(done, "s1:156"), bytes(expected), "portrait flag")
    eq(field(done, "v0"), 1, "upload result")
    return slot


def replay(stream, ref):
    const = struct.unpack_from("<3f", ref, 0x487AA4 - 0x100000)
    sequences = {
        "actor": (0x3022F0, 0x302448),
        "shadow": (0x2ED500, 0x2ED560, 0x306C60, 0x306D10),
        "direction": (0x2ED460, 0x2ED4A8),
        "refresh": (0x2ED4B0, 0x2ED4EC),
        "upload": (
            0x2FE810,
            0x2FE870,
            0x2FE880,
            0x2FE8BC,
            0x2FE8D0,
            0x2FE8EC,
            0x2FE8F4,
        ),
    }
    by_pc = {pc: label for label, seq in sequences.items() for pc in seq}
    eq(by_pc.keys(), NODES.keys(), "probe coverage")
    active = {k: [] for k in sequences}
    slots = set()
    counts = Counter()
    for r in stream:
        pc = field(r, "pc")
        kind = by_pc.get(pc)
        if not kind:
            if pc == 0x2FD878:
                status = mem(r, "@75a900:10")
                eq(status[8], 0, "normal playback")
                counts["input"] += 1
                counts["circle"] += status[3]
                counts["locked"] += status[7]
            continue
        seq = active[kind]
        expected = sequences[kind]
        eq(pc, expected[len(seq)], "probe order " + kind)
        seq.append(r)
        if len(seq) != len(expected):
            continue
        begin, end = seq[0], seq[-1]
        if kind == "actor":
            counts[actor(begin, end, const)] += 1
        elif kind == "shadow":
            _, found, before, _ = seq
            eq(field(begin, "a0"), RENDERER, "shadow context")
            pool = mem(begin, "@757a50:2736")
            free = next((i for i in range(9) if not u32(pool, 304 * i + 4)), None)
            if free is None:
                raise ValueError("shadow pool exhausted")
            ptr = SHADOWS + free * 304
            eq(
                (field(found, "v0"), field(before, "a0")),
                (ptr, ptr),
                "first free shadow",
            )
            eq(
                mem(found, "v0:304"),
                pool[304 * free : 304 * (free + 1)],
                "shadow source",
            )
            counts[shadow(before, end)] += 1
        elif kind == "upload":
            slots.add(upload(seq, ref))
        else:
            eq(field(begin, "a0"), RENDERER, "direction context")
            direction(begin, end)
        counts[kind] += 1
        seq.clear()
    eq(any(active.values()), False, "incomplete object calls")
    eq(all(counts[k] for k in sequences), True, "missing object calls")
    return {
        k: counts[k]
        for k in "input circle locked ready staged actorShadows otherShadows direction refresh upload".split()
    } | {"slots": len(slots)}


def mutations(path, ref):
    for pc, key, offset, message in [
        (0x302448, "s0:1296", 944, "actor staging transform"),
        (0x306D10, "v0:304", 4, "shadow sprite"),
        (0x306D10, "v0:304", 232, "shadow sprite"),
        (0x2ED4A8, "v1", 0, "turn direction"),
        (0x2FE870, "s0:8", 0, "VRAM parameters"),
        (0x2FE8D0, "a1", 0, "portrait pixels"),
        (0x2FE8F4, "s1:156", 152, "portrait flag"),
    ]:

        def modified():
            altered = False
            for r in records(path):
                if not altered and field(r, "pc") == pc:
                    altered = True
                    r = deepcopy(r)
                    if key in r:
                        r[key] = hex(field(r, key) ^ 1)
                    else:
                        changed = bytearray(mem(r, key))
                        changed[offset] ^= 1
                        r["mem"][key] = changed.hex()
                yield r

        try:
            replay(modified(), ref)
        except ValueError as e:
            if message not in str(e):
                raise
        else:
            raise AssertionError(message)
        print("detected", hex(pc), key, offset, message)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("joined", type=Path)
    parser.add_argument("--through", help="limit to the original joint link (RE1-D)")
    args = parser.parse_args()
    check(args.root, args.joined, None, CASES, args.through)
    pristine = image("jp")
    rows = []
    for case in CASES:
        path = args.root / case
        meta = json.loads((path / "meta.json").read_text())
        result = replay(records(path), pristine)
        eq(result["circle"], 180 if case == "jp-circle" else 0, "fast playback ticks")
        rows.append(
            dict(
                case=case,
                **result,
                returned=meta["returned"],
                checked=meta["checked"],
                seed=meta["seed"],
                joined=meta["joined"],
            )
        )
        print(case, result)
    for name in ("seed", "joined", "checked"):
        eq(len({r[name] for r in rows}), 1, "one " + name)
    mutations(args.root / "jp", pristine)
    write(args.root / "nodes.csv", rows)
