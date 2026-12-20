"""Verify OP, ST and direct SP entry points against original-disc ARMSX2 traces."""

import argparse
import csv
import hashlib
import json
import tempfile
from pathlib import Path

from capture_phases import HEAD, OPTIONS, RECORD, STATE, TABLE, TAIL
from check_demos import (
    CTX,
    IndexedReplay,
    assets,
    check_edge,
    groups,
    lookup,
    native_check,
    native_tools,
    shape,
    u32,
)
from check_world import eq, field, image, joined_ranges, mem, records, specs_at, write

CASES = {
    "viewer": (2, [None]),
    "op": (3, [0, 1, 2]),
    "st9": (4, [9]),
    "st21": (4, [21]),
}
HERE = Path(__file__).resolve().parent


def verify_options(jp, mode, slot, select, opened):
    eq((field(select, "a0"), field(select, "a1")), (CTX, mode), "selector")
    eq((field(opened, "a0"), field(opened, "a1")), (CTX, 12224), "open")
    initial = bytearray(mem(select, OPTIONS))
    start = 0x4B3C20 - 0x100000 + 16 * mode
    initial[:11] = jp[start : start + 11]
    initial[17] = int(mode >= 3)
    if slot is not None:
        initial[18] = int(mode == 3)
        eq(field(select, "t0"), slot, "indexed list")
    for k, reg in ((16, "a2"), (19, "a3"), (20, "t0"), (21, "t1")):
        initial[k] = field(select, reg) & 255
    eq(mem(opened, OPTIONS), bytes(initial), "mode bytes")


def sequence(events, jp, files, replay, tools, mode, slot, meta):
    indexed = slot is not None
    kind = {2: "viewer", 3: "OP", 4: "ST"}[mode]
    rows = list(groups(jp, files, kind))[slot][2] if indexed else [None]
    cursor = 0

    def take(pc):
        nonlocal cursor
        if cursor >= len(events):
            raise ValueError(f"missing trace site {pc:#x}")
        row = events[cursor]
        eq(field(row, "pc"), pc, f"trace event {cursor}")
        cursor += 1
        return row

    selected = take(0x2ECED0)
    opened = take(0x2E9DF0)
    verify_options(jp, mode, slot, selected, opened)
    waits = 0
    while cursor < len(events) and field(events[cursor], "pc") == 0x2E95D0:
        eq(u32(mem(take(0x2E95D0), STATE), 0), 0x2E95D0, "phase_wait")
        waits += 1
    eq(waits > 0, indexed, "wait route")
    if mode == 3:
        eq(field(take(0x2E8F90), "a0"), 0x685850, "OP texture")
    digest = hashlib.sha256()
    calls = actions = native = 0
    edge = "-"
    previous_end = None
    for i, record in enumerate(rows):
        prepare = take(0x2E9670)
        saved = mem(prepare, STATE)
        eq(u32(saved, 0), 0x2E9670, "phase_prepare")
        if previous_end is not None:
            eq(prepare["frame"], previous_end + 1, "next prepare")
        if indexed:
            eq(u32(saved, 8), i, "demo cursor")
            offset, raw = record
            start = take(0x2E9170)
            header = take(0x2E9174)
            finish = take(0x2E95A8)
            tail = take(0x2E95AC)
            ptr = u32(saved, 36) + offset
            eq((field(start, "a0"), field(start, "a1")), (ptr, CTX), "decoder pointers")
            eq(field(finish, "s3"), ptr + len(raw), "end of packed record")
            eq(mem(header, RECORD)[: len(raw)], raw, "EE source vs ISO")
            initial = mem(start, HEAD) + mem(header, TAIL)
            decoded = mem(finish, HEAD) + mem(tail, TAIL)
            _, packed, teams = shape(raw)
            eq(
                replay.decode(raw, ptr, initial, trace=4 in teams),
                decoded,
                "full decoded context",
            )
            actions += len(packed)
            for k, a in enumerate(packed):
                if not a[6]:
                    eq((kind, slot, i, k), ("ST", 9, 15, 1), "empty record")
                    pos = 3344 + 304 * k
                    eq(
                        decoded[pos : pos + 64],
                        initial[pos : pos + 64],
                        "preserved source bytes",
                    )
                    eq(u32(decoded, pos + 264), 1, "fallback count")
                    edge = "source=0"
        eq(field(take(0x2ED1A0), "a0"), 0x68B5C0, "renderer")
        build = take(0x30D8F0)
        eq(field(build, "a0"), 0x685870, "world")
        before = mem(build, TABLE)
        planned = mem(take(0x30E160), TABLE)
        released = take(0x2F2E20)
        eq(field(released, "a0"), 0x75A974, "asset index")
        loaded = mem(released, HEAD) + mem(take(0x2E9BB0), TAIL)
        if indexed:
            eq(replay.plan(decoded, before, trace=4 in teams), planned, "full timeline")
            four = any(
                u32(decoded, 3344 + 304 * k + 268) == 4 for k in range(len(packed))
            )
            if four:
                eq((kind, slot, i), ("ST", 21, 20), "four targets")
                check_edge(replay, decoded, planned)
                edge = "targets=4>3"
            native_check(tools, ptr, raw, initial, decoded, before, planned, four=four)
            native += int(not four)
            eq(lookup(files, decoded), loaded, "context after the four index lookups")
            digest.update(initial + decoded)
        else:
            eq((u32(planned, 2808), u32(planned, 2812)), (6, 0), "viewer turns")
            actions = u32(loaded, 4256)
        digest.update(planned + loaded)
        eq(field(take(0x30E190), "a0"), 0x685870, "opening")
        playback = take(0x2E9BDC)
        eq(u32(mem(playback, STATE), 0), 0x2E9C10, "phase_play")
        end = take(0x2E9C88)
        eq(field(end, "v1"), 1, "battle_tick finished")
        keys = mem(end, "@75a900:10")
        eq((keys[0], keys[8]), (1, int(indexed)), "normal step")
        if not indexed:
            eq((keys[4], keys[5]), (1, 1), "cross ended playback")
            eq(end["frame"] > meta["key"], True, "terminal after input")
        closer = take(0x2ED3C0)
        eq(field(closer, "a0"), 0x68B5C0, "renderer cleanup")
        decision = take(
            (0x2E9D58 if i + 1 == len(rows) else 0x2E9D78) if indexed else 0x2E9D90
        )
        if indexed:
            eq(u32(mem(decision, STATE), 8), i + 1, "post-step cursor")
        previous_end = end["frame"]
        eq(
            (closer["frame"], decision["frame"]),
            (previous_end, previous_end),
            "cleanup frame",
        )
        calls += 1
    returned = take(0x143BA8)
    eq(cursor, len(events), "extra events")
    result = field(returned, "a0")
    eq(
        (returned["frame"], result),
        (previous_end, 2 if indexed else 1),
        "external status",
    )
    return dict(
        kind=kind,
        slot=slot if indexed else "-",
        mode=mode,
        records=calls,
        actions=actions,
        waits=waits,
        again=calls - 1,
        result=result,
        first=opened["frame"],
        last=previous_end,
        decoded=calls if indexed else 0,
        native=native,
        edge=edge,
        checked=meta["checked"],
        joined=meta["joined"],
        snapshot=digest.hexdigest(),
    )


def check(root, joined, through, cases):
    jp = image("jp")
    files = assets()
    replay = IndexedReplay(jp)
    blob = joined.read_bytes()
    ranges = joined_ranges(blob, jp, *specs_at(through))
    with (HERE / "turns.csv").open() as f:
        seed = next(r["seed"] for r in csv.DictReader(f) if r["case"] == "jp")
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        tools = native_tools(tmp)
        for case in cases:
            mode, slots = CASES[case]
            path = root / case
            meta = json.loads((path / "meta.json").read_text())
            eq(meta["case"], case, "route")
            eq(meta["seed"], seed if mode == 2 else None, "ordinary seed")
            eq(meta["joined"], hashlib.sha256(blob).hexdigest(), "joint digest")
            eq(meta["checked"], sum(map(len, ranges.values())), "joint byte count")
            eq(meta["ends"], len(slots), "route count")
            data = list(records(path))
            starts = [0] + [
                i + 1 for i, v in enumerate(data) if field(v, "pc") == 0x143BA8
            ]
            eq(
                (len(starts), starts[-1]),
                (1 + len(slots), len(data)),
                "terminal events",
            )
            eq(
                sum(field(v, "pc") == 0x2E9170 for v in data),
                meta["decoded"],
                "decodes",
            )
            for slot, a, b in zip(slots, starts, starts[1:]):
                row = sequence(data[a:b], jp, files, replay, tools, mode, slot, meta)
                print(
                    row["kind"],
                    row["slot"],
                    row["records"],
                    row["edge"],
                    "MATCH",
                    flush=True,
                )
                out.append(row)
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("joined", type=Path)
    p.add_argument("--through", default="RE1-O")
    p.add_argument("--only", nargs="+", choices=CASES)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    results = check(args.root, args.joined, args.through, args.only or CASES)
    if args.out:
        write(args.out, results)
