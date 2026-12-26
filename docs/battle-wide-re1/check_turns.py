"""Compare full EE timeline snapshots against native execution of the matched C."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile

from capture_turns import CASES, CONTEXT, POINTS, TABLE
from check_world import (
    WORLD,
    code_check,
    eq,
    field,
    image,
    joined_ranges,
    mem,
    records,
    specs_at,
    write,
)
from test_turns import compile_planner

HERE = Path(__file__).resolve().parent


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def snapshot(events):
    pcs = [field(r, "pc") for r in events]
    eq(pcs[:5], [0x30D8F0, 0x30D964, 0x30D978, 0x30D964, 0x30D978], "team reads")
    eq(pcs[-3:], [0x30E160, 0x30E190, 0x30E7B0], "build, opening and tick")
    eq(set(pcs) - POINTS.keys(), set(), "unexpected trace site")
    eq(len({e["frame"] for e in events[:-2]}), 1, "one planning pass")
    for e in (events[0], events[-2], events[-1]):
        eq(field(e, "a0"), WORLD, "active battle")
    pointer = mem(events[0], CONTEXT)
    eq(pointer, mem(events[-3], CONTEXT), "stable planner context")
    (base,) = struct.unpack("<I", pointer)
    for r, offset in zip(events[1:5], [0, 80, 0, 1708]):
        eq(field(r, "v0"), base + offset, "team address")
    head = mem(events[1], "v0:4096")
    tail = mem(events[4], "v0:2588")
    eq(head[80:2668], mem(events[2], "v0:2588"), "first team overlap")
    eq(head[1708:], tail[:2388], "second team overlap")
    src = head[:1708] + tail
    before, after = mem(events[0], TABLE), mem(events[-3], TABLE)
    eq((len(src), len(before), len(after)), (4296, 2816, 2816), "snapshot sizes")
    return pointer, src, before, after


def compare(events, meta, programs):
    pointer, src, before, after = snapshot(events)
    for program in programs:
        result = subprocess.check_output([program], input=pointer + src + before)
        eq(result, after, f"timeline {meta['case']} {program.name}")
    kinds = [0]
    (count,) = struct.unpack_from("<I", src, 4256)
    for i in range(count):
        if src[3344 + 304 * i + 284]:
            kinds.append(1)
        kinds.append(2)
    kinds.append(3)
    eq(struct.unpack_from("<ii", after, 2808), (len(kinds), 0), "size and cursor")
    eq([after[468 * i + 12] for i in range(len(kinds))], kinds, "turn kinds")
    pcs = [field(e, "pc") for e in events]
    eq(kinds.count(1), pcs.count(0x2EEFF0), "split calls")
    eq(
        pcs.count(0x2EEE30),
        pcs.count(0x2EEDA0) if src[4272] else 0,
        "reaction selector",
    )
    selected = []
    for e in events:
        if field(e, "pc") == 0x2EF610 and field(e, "ra") in [0x30DF6C, 0x30DF8C]:
            idx = int(field(e, "ra") == 0x30DF8C)
            eq((field(e, "a2"), field(e, "a3")), (0, idx), "retained target index")
            selected.append(str(idx))
    return dict(
        case=meta["case"],
        disc=meta["disc"],
        actions=count,
        kinds="/".join(map(str, kinds)),
        splits=pcs.count(0x2EEFF0),
        sources=pcs.count(0x2EED30),
        targets=pcs.count(0x2EEDA0),
        reactions=pcs.count(0x2EEE30),
        retained="/".join(selected) or "-",
        planned=events[0]["frame"] - meta["start"],
        first=events[-1]["frame"] - meta["start"],
        size=len(result),
        changed=sum(a != b for a, b in zip(before, after)),
        checked=meta["checked"],
        differences=len(meta["differences"]),
        seed=meta["seed"],
        joined=meta["joined"],
        context=digest(src),
        before=digest(before),
        actual=digest(after),
        native=digest(result),
    )


def check(root, joined, out, through):
    discs = {k: image(k) for k in ("jp", "v4")}
    elf = joined.read_bytes()
    ranges = joined_ranges(elf, discs["jp"], *specs_at(through))
    with (HERE / "world-routes.csv").open() as f:
        seeds = {r["case"]: r["seed"] for r in csv.DictReader(f)}
    results = []
    with tempfile.TemporaryDirectory() as d:
        programs = [compile_planner(d, level, replay=True) for level in ("-O0", "-O2")]
        for case in CASES:
            path = root / case
            meta = json.loads((path / "meta.json").read_text())
            disc = "jp" if case == "jp" else "v4"
            eq(
                (meta["case"], meta["disc"], meta["seed"]),
                (case, disc, seeds[case]),
                "state identity",
            )
            eq(meta["joined"], digest(elf), "joint link")
            eq(meta["checked"], sum(map(len, ranges.values())), "byte count")
            target = discs[disc]
            eq(
                meta["differences"],
                [list(x) for x in code_check(target, target, ranges)],
                "disc changes",
            )
            row = compare(list(records(path)), meta, programs)
            results.append(row)
            print(
                case,
                row["kinds"],
                "HP/EN",
                row["targets"],
                "changed",
                row["changed"],
                "MATCH",
            )
    if out:
        write(out, results)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("joined", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--through", help="original joint-build milestone")
    args = parser.parse_args()
    check(args.root, args.joined, args.out, args.through)
