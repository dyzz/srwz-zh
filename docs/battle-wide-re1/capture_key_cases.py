"""Trace JP theatre segments containing actor placement and inline shadow sizes."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

from capture_bindings import POINTS
from capture_phases import (
    Armsx2Session,
    BASE,
    CARD,
    DISCS,
    STATE,
    code_check,
    eq,
    field,
    image,
    read_trace,
    theatre,
)
from check_world import joined_ranges, specs_at

# Script indices and theatre slots are zero-based. The same TWP can have
# different sequences, side choices and opponents on different uses.
TARGETS = {
    7: {37: 407, 44: 407},
    9: {6: 833},
    14: {5: 443},
    19: {5: 469},
    21: {10: 336},
}
WATCH = {0x2ECED0: "", 0x2E9170: "a0:2048 " + STATE, 0x2E9C88: STATE, 0x143BA8: ""}
LOAD = {0x3049BC: "s0:1888", 0x304A2C: "a0:112"}


def trace(vm, active):
    vm.cmd("untrace")
    for pc, data in {**WATCH, **({**POINTS, **LOAD} if active else {})}.items():
        vm.cmd(f"trace {pc:x} {data}".rstrip())


def capture(out, joined, slot):
    jp = image("jp")
    ranges = joined_ranges(joined.read_bytes(), jp, *specs_at("RE1-S"))
    out.mkdir(parents=True, exist_ok=False)
    wanted = TARGETS[slot]
    with Armsx2Session(
        DISCS["jp"][0], CARD, out, renderer="sw", command_timeout=180
    ) as vm:
        theatre(vm, slot)
        eq(code_check(vm.read_ram(BASE, len(jp)), jp, ranges), [], "RAM vs RE1-S")
        trace(vm, False)
        start = vm.frame
        vm.press("circle")
        current = -1
        active = False
        finished = set()
        with gzip.open(out / "trace.jsonl.gz", "wt", compresslevel=2) as fp:
            while vm.frame - start < 400000 and finished != set(wanted):
                vm.run(120 if active else 240)
                for row in read_trace(vm, out / "part"):
                    pc = field(row, "pc")
                    if pc == 0x2ECED0:
                        eq((field(row, "a1"), field(row, "t0")), (4, slot), "theatre")
                    if pc == 0x143BA8:
                        raise ValueError("unexpected theatre exit")
                    if pc == 0x2E9170:
                        current += 1
                        print(slot, current, row["frame"] - start, flush=True)
                        if current in wanted and not active:
                            raise ValueError("missed first events")
                    if pc in WATCH or current in wanted:
                        fp.write(json.dumps(row, separators=(",", ":")) + "\n")
                    if pc == 0x2E9C88 and current in wanted:
                        finished.add(current)
                        if finished == set(wanted):
                            break
                need = any(current in (k - 1, k) for k in wanted if k not in finished)
                if active != need:
                    trace(vm, need)
                    active = need
        eq(finished, set(wanted), "theatre records")
    meta = dict(
        slot=slot,
        start=start,
        checked=sum(map(len, ranges.values())),
        joined=hashlib.sha256(joined.read_bytes()).hexdigest(),
    )
    (out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("joined", type=Path)
    p.add_argument("--only", type=int, nargs="+", choices=list(TARGETS))
    args = p.parse_args()
    for slot in args.only or TARGETS:
        capture(args.out.resolve() / f"st{slot}", args.joined, slot)
