"""Replay world cut-in programs, scene dispatch and object state without pixels."""

import argparse
import json
import struct
from collections import Counter
from copy import deepcopy
from pathlib import Path

from capture_cutin import CASES, CUTINS, CURSOR, PLAY
from check_nodes import ACTORS, regs, u32
from check_world import WORLD, byte, check, eq, field, image, mem, records, write
from core_graph import scenes
from test_world_traces import change

LAYERS = [WORLD + 14976 + 4432 * i for i in range(2)]
TIMELINE = 0x75DC00
COLUMNS = (
    "standardVisits splitVisits standardBuilds splitBuilds absent queued7 queued18 "
    "tripleGroups fileHeaders skipped7 loads7 loads18 installs7 installs18 "
    "bound7 bound8 wait8 wait19 direct fade fixed distance ticks"
).split()


def u16(data, offset):
    return struct.unpack_from("<H", data, offset)[0]


def program(layer):
    count, used, cursor = layer[824:827]
    if not (cursor < count <= 60 and used <= 40):
        raise ValueError("program bounds")
    return u16(layer, 24 + 8 * cursor)


def build(op, events, calls):
    """Recreate the program, including the untouched bytes in each 8-byte packet."""
    split = op == 12
    prefix = "split" if split else "standard"
    reg = "s2" if split else "s3"
    begin, end = events[0], events[-1]
    addr = field(begin, reg)
    eq(field(end, reg), addr, "cut-in layer")
    eq(addr in LAYERS, True, "layer address")
    before = mem(begin, reg + ":1888")
    after = mem(end, reg + ":1888")
    code = program(before)
    eq(field(begin, "a0"), code, "world command")
    eq(byte(end, CURSOR), byte(begin, CURSOR) + (code == 15), "world step")
    calls[prefix + "Visits"] += 1
    if code:
        eq(before, after, "unchanged scene")
        if code == 15:
            eq(mem(end, PLAY)[2], 0, "waiting cleared")
        return
    eq(mem(end, PLAY)[2], 1, "waiting set")
    calls[prefix + "Builds"] += 1
    by_pc = {field(r, "pc"): r for r in events}
    timeline = mem(events[1], "@75dc00:2816")
    i = u32(timeline, 2812)
    eq(i < 6, True, "turn index")
    base = 468 * i
    tag = before[10]
    eq(tag < 2, True, "layer tag")
    start = base + 16 + tag * 224
    shot = timeline[start : start + 224]
    source = events[2]
    info_reg = "s4" if split else "fp"
    selected = 0 if split else u32(shot, 112)
    eq(field(source, info_reg), u32(shot, 28 * selected + 24), "selected member")
    info = mem(source, info_reg + ":18")
    triple = not split and bool(field(source, "v0"))
    enabled = not before[1882]
    want = bytearray(before)
    want[824:827] = bytes(3)

    def push(k, payload=None):
        count, used = want[824:826]
        off = 24 + 8 * count
        struct.pack_into("<H", want, off, k)
        ptr = 0
        if payload is not None:
            slot = 504 + 8 * used
            ptr = addr + slot
            want[825] += 1
            for j, v in enumerate(payload):
                if v is not None:
                    want[slot + j] = v & 255
        struct.pack_into("<I", want, off + 4, ptr)
        want[824] += 1

    def bundle(side, n, slot):
        for k in (22, 23):
            push(k, (side, n, slot))

    def bank(data, n):
        push(26, (data[10], data[11], n))
        push(27)

    if split or enabled or triple:
        want[1870:1873] = (bytes(2) if triple else info[8:10]) + b"\x00"
        want[1878] = 2
    if triple and enabled:
        team = [r for r in events if field(r, "pc") == 0x30AE04]
        eq(len(team), 3, "three member sources")
        calls["tripleGroups"] += 1
        push(3)
        push(4)
        for j, row in enumerate(team):
            data = mem(row, "s4:18")
            eq(field(row, "s4"), u32(shot, 28 * j + 24), "team source")
            push(5, (data[8], data[9], j))
            push(6, (None, None, j, shot[28 * j]))
            bundle(0, j, j)
            bank(data, (1, 2, 4)[j])
    else:
        if enabled:
            push(2)
            push(1)
            bank(info, 1 + 2 * tag if split else 1)
        if enabled or not split:
            bundle(0, tag if split else 0, 0)
    if enabled:
        bundle(1, tag if split else 0, 0)
    if enabled or not split:
        push(25 if split else 24)
    queued = None
    if enabled or split:
        profile = by_pc[0x30B360 if split else 0x30B048]
        eq(field(profile, "s0" if split else "s1"), TIMELINE + start, "shot address")
        idx = struct.unpack_from("<h", mem(profile, "v0:32"), 18 if split else 12)[0]
        want[1040] = int(idx < 0)
        if idx >= 0:
            cmd = 18 if split else 7
            queued = (addr, cmd, idx & 255)
            push(cmd, (idx,))
            push(cmd + 1)
            calls["queued" + str(cmd)] += 1
        else:
            calls["absent"] += 1
        extra = by_pc[0x30B3D0 if split else 0x30B0B8]
        eq(field(extra, "v0"), u32(shot, 144 + 32 * u32(shot, 216)), "extra hit")
        if mem(extra, "v0:18")[5]:
            push(9)
            push(10)
    push(15)
    want[9] = want[12] = 0
    if u32(shot, 116):
        want[11] = timeline[base + 4]
        if u32(shot, 0) < 0x80000000:
            want[8] = shot[0]
    eq(after, bytes(want), "assembled cut-in")
    return queued


def bind(events, counts):
    first, last = events[0], events[-1]
    addr, bank = regs(first, "a0 a1")
    bank &= 255
    layer = mem(first, "a0:1048")
    attached = bool(not layer[1040] and bank in (7, 8) and not u32(layer, 1036))
    eq(regs(last, "s1 v0"), (addr, int(attached)), "bind decision")
    if not attached:
        eq(len(events), 2, "rejected bind")
        return
    eq(len(events), 3, "part attachment")
    row = events[1]
    ptr, parent = regs(row, "a0 a1")
    eq((parent, ptr), (addr + 1016, u32(mem(last, "s1:1048"), 1036)), "part pointers")
    part = mem(row, "a0:288")
    eq(
        (part[256:258], part[280], part[286]),
        (bytes([bank, layer[10]]), 0, 1),
        "part tags",
    )
    counts["bound" + str(bank)] += 1


def reset_actor(events, counts, ref):
    start, decision, end = events[0], events[-2], events[-1]
    addr = field(start, "t0")
    eq(field(end, "t0"), addr, "restore address")
    side = u32(mem(start, "s0:8"), 4)
    hit = mem(start, "a2:32")
    eq(ACTORS[addr], side ^ 1, "target side")
    eq(addr, WORLD + 1088 + 5312 * (side ^ 1) + 1296 * u32(hit, 0), "target index")
    eq(len(events), 3 if hit[28] else 4, "flag short circuit")
    restore = not hit[28] and not field(events[1], "a0")
    eq(field(decision, "a0"), int(restore), "restore decision")
    obj = bytearray(mem(start, "t0:1296"))
    eq(obj[672:864], obj[1056:1248], "target default")
    eq(obj[10], mem(start, "s1:16")[10], "target layer")
    eq(obj[16], 7, "target state")
    sign = 1 if side else -1
    h, _, scale, x, y, _, sx = struct.unpack_from("<7f", ref, 0x487AA4 - 0x100000)
    if restore:
        x, y, sx = 1.25 * struct.unpack_from("<f", obj, 1248)[0], h, scale
    struct.pack_into("<f", obj, 736, sx * sign)
    struct.pack_into("<ff", obj, 752, x * sign, y)
    eq(mem(end, "t0:1296"), bytes(obj), "stage 44 pose")
    counts["distance" if restore else "fixed"] += 1


def scene(seq, graph, queue, headers, hits, calls):
    begin, label, *body, end = seq
    addr, op = regs(begin, "s5 v0")
    before = mem(begin, "s5:828")
    after = mem(end, "s5:828")
    eq(program(before), op, "scene command")
    eq(regs(label, "s5 v0"), (addr, graph[op][0]), "scene label")
    eq(field(end, "s5"), addr, "scene owner")
    eq(addr in LAYERS, True, "scene layer")
    hits[op] += 1
    calls["ticks"] += 1
    delta = after[826] - before[826]
    by_pc = {field(r, "pc"): r for r in body}
    if op in (7, 8, 18, 19):
        entry = graph[op][1]
        eq(
            regs(body[0], "pc a0 ra"),
            (entry, addr, graph[op][0] + 8),
            "command handler",
        )
    if op == 1 and delta:
        event = by_pc[0x304AB0]
        meta = mem(event, "s2:8")
        flags = u32(meta, 0)
        attrs = bytes(
            [
                meta[4],
                bool(flags & 0x40000),
                meta[5],
                bool(flags & 0x20000),
                bool(flags & 0x10000),
            ]
        )
        eq(mem(event, "s5:1888")[1873:1878], attrs, "scene header")
        headers[addr] = attrs
        calls["fileHeaders"] += 1
    if op == 4 and delta:
        raw = mem(by_pc[0x304E10], "s0:1888")
        cleared = mem(by_pc[0x304E48], "s0:1888")
        eq(cleared[1873:1878], bytes(5), "triple clear")
        eq(
            raw[:1874] + raw[1878:],
            cleared[:1874] + cleared[1878:],
            "triple outside flags",
        )
        headers[addr] = bytes(5)
    if op not in (7, 8, 18, 19):
        return
    if op in (8, 19):
        eq(delta in (0, 1), True, "install wait")
        flag = 0x3045F8 if op == 8 else 0x304824
        eq(flag in by_pc, bool(delta), "install branch")
        if delta:
            row = by_pc[flag]
            eq(regs(row, "a0 a2"), (0x68C69C, before[10]), "catalog slot")
            eq(field(row, "a3") & 255, field(row, "v0") & 255, "imported index")
            calls["installs" + str(op - 1)] += 1
        else:
            calls["wait" + str(op)] += 1
        return
    standard = op == 7
    full = mem(body[0], "a0:1888")
    eq(full[:828], before, "command arguments")
    eq(full[1873:1878], headers[addr], "header retained")
    ptr = u32(before, 28 + 8 * before[826])
    eq(504 <= ptr - addr < 824, True, "payload pointer")
    idx = before[ptr - addr]
    eq(queue.pop(addr, None), (op, idx), "scheduled id")
    request = 0x304514 if standard else 0x30473C
    finish = by_pc[0x304538 if standard else 0x30475C]
    final = mem(finish, "s2:1888" if standard else "s0:1888")
    eq(final[:828], after, "scene after command")
    skip = standard and not full[1874]
    eq(delta, 2 if skip else 1, "command step")
    eq(request in by_pc, not skip, "resource request")
    if skip:
        eq(final[1040], 1, "disabled cut-in")
        calls["skipped7"] += 1
        return
    row = by_pc[request]
    eq(mem(row, "s1:8" if standard else "s3:8")[0], idx, "file selector")
    eq(field(row, "a3"), addr + 944, "request owner")
    eq(field(row, "t0"), u32(final, 1004 if standard else 1012), "allocated buffer")
    eq(field(row, "v0") > field(row, "a1"), True, "nonempty resource")
    calls["loads" + str(op)] += 1


def replay(stream, ref):
    graph = scenes(ref)
    calls = Counter()
    hits = Counter()
    queue = {}
    headers = {}
    request = []
    part = []
    scene_rows = []
    target = []
    swap = None
    stage = None
    for r in stream:
        pc = field(r, "pc")
        if pc not in CUTINS:
            continue
        if pc in (0x30AD18, 0x30B1C0):
            eq(len(request), 0, "nested stage")
            stage = 11 if pc == 0x30AD18 else 12
        if stage:
            request.append(r)
            if pc in (0x30B128, 0x30B440):
                eq(pc, 0x30B128 if stage == 11 else 0x30B440, "world return")
                scheduled = build(stage, request, calls)
                if scheduled:
                    addr, k, i = scheduled
                    eq(addr in queue, False, "overlapping cut-ins")
                    queue[addr] = (k, i)
                stage = None
                request = []
            continue
        if pc == 0x303270 or part:
            part.append(r)
            if pc == 0x303320:
                bind(part, calls)
                part = []
            continue
        if pc == 0x306684 or scene_rows:
            scene_rows.append(r)
            if pc == 0x3068C8:
                scene(scene_rows, graph, queue, headers, hits, calls)
                scene_rows = []
            continue
        if pc == 0x30BF68 or target:
            target.append(r)
            if pc == 0x30C010:
                reset_actor(target, calls, ref)
                target = []
        elif pc in (0x30BD88, 0x30BDF0):
            swap = r
            nxt = mem(r, "s3:1888")
            eq(nxt[1882], 0, "next layer unlocked")
            eq(bool(nxt[1877]), pc == 0x30BD88, "direct handoff")
            calls["direct" if pc == 0x30BD88 else "fade"] += 1
        elif pc == 0x30C040 and swap:
            if field(swap, "pc") == 0x30BD88:
                layer = mem(r, "s1:1888")
                eq(
                    (layer[824:827], u16(layer, 24), u16(layer, 32), layer[1879]),
                    (bytes([2, 0, 0]), 12, 15, 1),
                    "handoff script",
                )
            swap = None
    eq(
        bool(queue or request or target or scene_rows or part or swap),
        False,
        "incomplete replay",
    )
    for k in (7, 18):
        eq(hits[k], calls["queued" + str(k)], "queued command visits")
        eq(calls["loads" + str(k)], calls["installs" + str(k)], "install count")
    eq(
        calls["standardBuilds"] + calls["splitBuilds"],
        calls["absent"] + hits[7] + hits[18],
        "profile selection",
    )
    eq(calls["ticks"], sum(hits.values()), "scene dispatch total")
    return {k: calls[k] for k in COLUMNS}, hits


def run(root, cases):
    rows = []
    results = {}
    disc = {d: image(d) for d in ("jp", "v4")}
    for key in cases:
        path = root / key
        meta = json.loads((path / "meta.json").read_text())
        counts, hits = replay(records(path), disc[meta["disc"]])
        print(key, counts, flush=True)
        rows.append(
            dict(
                case=key,
                **counts,
                returned=meta["returned"],
                checked=meta["checked"],
                seed=meta["seed"],
                joined=meta["joined"],
            )
        )
        results[key] = hits
    write(root / "cutins.csv", rows)
    graph = scenes(disc["jp"])
    eq(scenes(disc["v4"]), graph, "test disc scene graph")
    write(
        root / "scene-commands.csv",
        [
            dict(
                op=n,
                label=hex(label),
                entry=hex(pc),
                **{k: h[n] for k, h in results.items()},
            )
            for n, (label, pc) in graph.items()
        ],
    )


def mutations(root):
    # Only the transient decoded rows are changed. Keep each failure diagnostic
    # specific so unrelated validation failures cannot make a control pass.
    probes = {
        "jp": [
            (0x3066A4, "v0", 0, "scene label"),
            (0x30B440, "s2:1888", 24, "assembled cut-in"),
            (0x30B048, "v0:32", 12, "assembled cut-in"),
            (0x304AB0, "s2:8", 2, "scene header"),
            (0x304514, "s1:8", 0, "file selector"),
            (0x304824, "a2", 0, "catalog slot"),
            (0x303314, "a0:288", 257, "part tags"),
            (0x30C010, "t0:1296", 752, "stage 44 pose"),
        ],
        "650": [
            (0x304E48, "s0:1888", 1874, "triple clear"),
            (0x304450, "a0:1888", 1874, "header retained"),
            (0x304538, "s2:1888", 1040, "disabled cut-in"),
        ],
    }
    for case, tests in probes.items():
        ref = image("jp" if case == "jp" else "v4")
        # All mutation sites occur early. Keep the prefix up to the last
        # relevant return to avoid repeatedly expanding an entire trace.
        data = []
        for r in records(root / case):
            if field(r, "pc") in CUTINS:
                data.append(r)
            if r["frame"] >= 2600:
                break
        for pc, key, offset, message in tests:
            i = next(i for i, r in enumerate(data) if field(r, "pc") == pc)
            modified = data.copy()
            modified[i] = deepcopy(data[i])
            change(modified[i], key, offset)
            try:
                replay(modified, ref)
            except ValueError as e:
                if message not in str(e):
                    raise
                print("detected", case, hex(pc), message)
            else:
                raise AssertionError(message)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("joined", type=Path)
    p.add_argument(
        "--through", help="checkpoint of the joint build used for RAM readback"
    )
    args = p.parse_args()
    check(args.root, args.joined, args.root, CASES, args.through)
    run(args.root, CASES)
    mutations(args.root)
