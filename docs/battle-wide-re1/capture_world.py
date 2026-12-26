"""Trace normal SP battles, with no EE edits or image capture."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

from capture_menu import (
    CARD,
    DISCS,
    ROOT,
    Armsx2Session,
    V4_STATES,
    ensure_viewer,
    image,
)
from check_menu import code_check, eq, field
from entry_control import read_trace

from match import joined_ranges, specs  # check_menu adds the matching directory

from world_graph import BASE, stages

WORLD = 0x685870
MASK = WORLD + 14656
MIST = WORLD + 14288
PLAY = "@75a900:8"
CURSOR = f"@{WORLD + 1026:x}:1"
FADE = f"@{MASK + 288:x}:24"
STATE = f"@{MASK + 16:x}:1"
LAYER = f"@{WORLD + 14976 + 826:x}:1"
NEXT = f"@{WORLD + 14976 + 4432 + 826:x}:1"
PROBES = {
    0x440720: "",
    0x143BA8: "",
    0x432048: "",
    0x30E88C: CURSOR,
    0x30E8A8: "",
    0x30EBE8: CURSOR,
    0x30EF20: PLAY + " @75e740:4",
    0x30EFC8: PLAY,
    0x301760: "",
    0x301890: f"{PLAY} {FADE} {STATE}",
    0x3018C8: f"{FADE} {STATE}",
    0x308644: f"{FADE} {STATE} s0:4",
    0x30EFB0: f"{FADE} {STATE}",
    0x301C40: f"{PLAY} @{MIST + 360:x}:6",
    0x301CC8: f"@{MIST + 360:x}:6 @{MIST + 16:x}:1",
    0x30B91C: "",
    0x30C190: "",
    0x30C1C4: LAYER + " " + NEXT,
    0x30C428: LAYER + " " + NEXT,
    0x30C35C: "t7:1344 a1:32 s0:8",
    0x30C378: "",
    0x30C380: "",
    0x30C410: "t7:1344",
    0x30B978: "",
    0x30C258: "",
}


def capture(out, joined, case, seed, *, extra=None, world=True, selection=None):
    disc = "jp" if case.startswith("jp") else "v4"
    iso = DISCS[disc][0]
    jp = image("jp")
    target = jp if disc == "jp" else image("v4")
    table = stages(jp)
    eq(stages(target), table, "v4 routing")
    layout, tables = specs(True) if selection is None else selection
    ranges = joined_ranges(joined.read_bytes(), jp, layout, tables)
    out.mkdir(exist_ok=False, parents=True)
    with Armsx2Session(iso, CARD, out, renderer="sw", command_timeout=180) as vm:
        vm.run(180)
        vm.cmd("load " + str(seed.resolve()))
        ensure_viewer(vm)
        diffs = code_check(vm.read_ram(BASE, len(target)), target, ranges)
        if disc == "jp":
            eq(diffs, [], "original disc vs joint build")
        points = {0x440720: "", 0x143BA8: "", 0x432048: ""}
        if world:
            points.update({pc: "" for label, pc in table.values()})
            points.update(PROBES)
        if extra:
            points.update(extra)
        if world and (case.startswith("jp-") or extra):
            points[0x2FD840] = "@75a900:10 @62514c:4"
            points[0x2FD878] = "@75a900:10"
        for pc, captures in points.items():
            vm.cmd(f"trace {pc:x} {captures}".rstrip())
        start = vm.frame
        vm.press("start")
        finished = False
        with gzip.open(out / "trace.jsonl.gz", "wt", compresslevel=2) as log:
            for tick in range(240, 16801, 240):
                if tick == 1920 and case == "jp-circle":
                    vm.press("circle", 180)
                elif tick == 1920 and case.startswith("jp-"):
                    vm.press(case.split("-", 1)[1])
                vm.run(start + tick - vm.frame)
                for row in read_trace(vm, out / "part"):
                    pc = field(row, "pc")
                    log.write(json.dumps(row, separators=(",", ":")) + "\n")
                    if pc == 0x143BA8:
                        finished = True
                    if finished and pc == 0x432048 and field(row, "s0") == 0:
                        eq(field(row, "v0"), 0x42EB20, "settings dispatch")
                        break
                else:
                    continue
                break
            else:
                raise TimeoutError(case)
        ensure_viewer(vm)
    meta = dict(
        case=case,
        disc=disc,
        start=start,
        returned=row["frame"] - start,
        seed=hashlib.sha256(seed.read_bytes()).hexdigest(),
        joined=hashlib.sha256(joined.read_bytes()).hexdigest(),
        checked=sum(map(len, ranges.values())),
        differences=diffs,
    )
    (out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(case, meta["returned"], len(diffs), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("joined", type=Path)
    p.add_argument(
        "--jp", type=Path, default=ROOT / "work/re1/match/re1b/rt/batch/boot/pre.p2s"
    )
    p.add_argument("--v4", type=Path, default=ROOT / "work/re1")
    p.add_argument("--only", nargs="+")
    args = p.parse_args()
    seeds = {
        "jp": args.jp,
        "jp-cross": args.jp,
        "jp-start": args.jp,
        **{str(k): args.v4 / v / "pre.p2s" for k, v in V4_STATES.items()},
    }
    for case in args.only or seeds:
        capture(args.out.resolve() / case, args.joined, case, seeds[case])
