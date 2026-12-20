"""Connect a JP theatre record to its SEG request, loaded TWP and native node replay."""

import argparse
import hashlib
import json
import struct
import tempfile
from collections import Counter
from pathlib import Path

from capture_key_cases import TARGETS, STATE
from check_bindings import (
    BindingReplay,
    CUES,
    PART,
    Frame,
    check_cues,
    check_part,
    eq,
    field,
    image,
    joined_ranges,
    mem,
    one,
    pc,
    pointer,
    records,
    specs_at,
    write,
)
from check_demos import assets, groups
from script_assets import Archive, require, resource, tracks


def streams(archive, twp, data):
    by_offset = {}
    for bank, start, stop in archive.resources(twp, data):
        table = resource(data, start, stop).table
        for seq, (a, b) in enumerate(zip(table, table[1:])):
            require(a not in by_offset, "duplicate sequence start")
            by_offset[a] = (b, bank, seq)
    return by_offset


def match_script(events, group, twp, base, data, catalog, bound, digest):
    seq = field(group[1], "a0") - base
    if seq not in catalog:
        return []
    end, bank, number = catalog[seq]
    length = min(1028, end - seq)
    eq(
        mem(group[1], "a0:1028")[:length],
        data[seq : seq + length],
        "resident sequence vs TWP",
    )
    headers = [e for e in group if pc(e) == 0x2F2FE0]
    keys = [e for e in group if pc(e) == 0x2F3248]
    nodes = list(tracks(data, seq, end))
    eq((len(headers), len(keys)), (len(nodes), len(nodes)), "all track pointers")
    special = []
    where = {b["node"]: b for b in bound}
    for (i, addr, stop), header, first in zip(nodes, headers, keys):
        eq(field(header, "a1"), base + addr, "EE track pointer vs TWP")
        eq(mem(header, "a1:12"), data[addr : addr + 12], "track header vs TWP")
        kind = data[addr + 1]
        start = (
            addr + 4 + ({128: 4, 129: 8, 130: 4, 131: 4}.get(kind, 0) if i > 0 else 0)
        )
        eq(field(first, "s0"), base + start, "first key pointer vs TWP")
        length = min(64, stop - start)
        eq(
            mem(first, "s0:64")[:length],
            data[start : start + length],
            "first key bytes vs TWP",
        )
        if i <= 0 or kind not in (129, 131):
            continue
        b = where[i]
        x = y = z = side = ""
        if kind == 129:
            z, x, y = struct.unpack_from("<hhh", data, addr + 6)
            side = bytes.fromhex(b["tags"])[3]
            if b["valid"]:
                eq(
                    (b["x"], b["y"], b["z"]),
                    (-x if side else x, y, z),
                    "TWP and actor staging",
                )
        else:
            eq(
                (b["w"], b["h"]),
                struct.unpack_from("<HH", data, addr + 4),
                "inline shadow",
            )
        special.append(
            dict(
                case=events.case,
                frame=events.frame,
                twp=twp,
                bank=bank,
                sequence=number,
                node=i,
                parent=b["parent"],
                offset=hex(addr),
                kind=kind,
                side=side,
                valid=b["valid"],
                sourceX=x,
                x=b["x"],
                y=b["y"],
                z=b["z"],
                w=b["w"],
                h=b["h"],
            )
        )
    digest.update(data[seq:end])
    return special


def compare(segment, meta, engines, archive, twp):
    totals = Counter()
    attached, requests, special = [], [], []
    digest = hashlib.sha256()
    group = None
    pending = loaded = None
    target_loads = target_parts = 0
    for r in segment:
        at = pc(r)
        if at == 0x3049BC:
            eq(pending, None, "one outstanding TWP")
            raw = mem(r, "s0:1888")
            index = struct.unpack_from("<H", raw, 1870)[0]
            eq(
                one(r, "a1", "v0"),
                archive.offsets[index : index + 2],
                "TWP SEG offsets",
            )
            eq(field(r, "t0"), pointer(raw, 992), "load address")
            pending = (index, field(r, "t0"), field(r, "s0"))
            loaded = None
        elif at == 0x304A2C:
            require(pending is not None, "missing TWP request")
            index, base, scene = pending
            eq(one(r, "a0", "s5"), (base, scene), "loaded scene")
            data = archive.read(index)
            eq(mem(r, "a0:112"), data[:112], "loaded TWP header")
            loaded = (index, base, data, streams(archive, index, data))
            target_loads += int(index == twp)
            pending = None
        elif at in (CUES, PART):
            eq(group, None, "nested sequence")
            group = [r]
        elif group is not None:
            group.append(r)
            if at in (0x2FF338, 0x306204):
                batch = Frame(group, meta)
                if pc(group[0]) == CUES:
                    check_cues(batch, engines, totals, requests, digest)
                else:
                    first = len(attached)
                    check_part(batch, engines, totals, attached, digest)
                    if (
                        loaded
                        and loaded[0] == twp
                        and field(group[1], "a0") - loaded[1] in loaded[3]
                    ):
                        target_parts += 1
                        special.extend(
                            match_script(
                                batch, group, *loaded, attached[first:], digest
                            )
                        )
                group = None
    require(
        not group and not pending and target_loads > 0 and target_parts > 0,
        "incomplete TWP sample",
    )
    return dict(
        case=meta["case"],
        twp=twp,
        loaded=target_loads,
        matched=target_parts,
        nodes=totals["nodes"],
        parts=totals["parts"],
        views=totals["views"],
        commands=totals["commands"],
        requests=totals["requests"],
        placements=totals["type129"],
        inline=totals["type131"],
        verified=len(special),
        replay=digest.hexdigest(),
    ), special


def verify(root, joined, slots):
    jp = image("jp")
    elf = joined.read_bytes()
    ranges = joined_ranges(elf, jp, *specs_at("RE1-S"))
    demos = list(groups(jp, assets(), "ST"))
    archive = Archive("TWP")
    output, keys = [], []
    with tempfile.TemporaryDirectory() as d:
        engines = [BindingReplay(d, level) for level in ("-O0", "-O2")]
        for slot in slots:
            path = root / f"st{slot}"
            meta = json.loads((path / "meta.json").read_text())
            eq(meta["slot"], slot, "theatre index")
            eq(meta["joined"], hashlib.sha256(elf).hexdigest(), "joint link")
            eq(meta["checked"], sum(map(len, ranges.values())), "RAM check")
            want = TARGETS[slot]
            items = demos[slot][2]
            index = -1
            ended = -1
            data = []
            selected = False
            for row in records(path):
                at = pc(row)
                if at == 0x2ECED0:
                    eq(
                        (selected, *one(row, "a1", "t0")),
                        (False, 4, slot),
                        "selected list",
                    )
                    selected = True
                elif at == 0x2E9170:
                    require(selected and ended == index, "theatre order")
                    index += 1
                    state = mem(row, STATE)
                    off, raw = items[index]
                    eq(pointer(state, 8), index, "record index")
                    eq(field(row, "a0"), pointer(state, 36) + off, "record address")
                    eq(mem(row, "a0:2048")[: len(raw)], raw, "record on disc")
                elif at == 0x2E9C88:
                    eq(pointer(mem(row, STATE), 8), index, "end of record")
                    eq(ended, index - 1, "single cleanup")
                    ended = index
                    if index in want:
                        tag = f"ST{slot}.{index + 1}"
                        result, special = compare(
                            data, dict(meta, case=tag), engines, archive, want[index]
                        )
                        output.append(result)
                        keys.extend(special)
                        data = []
                        print(result, flush=True)
                elif index in want:
                    data.append(row)
            eq((index, ended), (max(want), max(want)), "final segment")
    return output, keys


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("joined", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--only", nargs="+", type=int, choices=list(TARGETS))
    args = p.parse_args()
    results, special = verify(args.root, args.joined, args.only or TARGETS)
    args.out.mkdir(parents=True, exist_ok=True)
    write(args.out / "key-cases.csv", results)
    if special:
        write(args.out / "key-arguments.csv", special)
