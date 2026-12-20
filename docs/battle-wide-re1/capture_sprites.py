"""Collect original SP type-0 draw packets and their input data on ARMSX2."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

from capture_phases import (
    Armsx2Session,
    BASE,
    CARD,
    DISCS,
    code_check,
    field,
    image,
    read_trace,
    theatre,
)
from check_world import eq, joined_ranges, mem, specs_at

CURSOR = "@68c9cc:4"
CASES = (7, 15, 16, 17, 19, 21)
STRIDE = 157
COUNT = 32
# Keep a code check tied to the joint link immediately before the renderer.
SPANS = ((0x2F5810, 24992), (0x2FE1A0, 712))
ENTER = 0x2F5810
SOLID = 0x2F5858
TEX = 0x2F8850
CORNERS = (0x2F5A20, 0x2F8C08)
DONE = 0x2FB980
SAMPLES = {
    ENTER: "a0:516 a1:64 a2:192",
    SOLID: CURSOR,
    TEX: CURSOR + " s7:32",
    CORNERS[0]: "sp:448",
    CORNERS[1]: "sp:448",
    DONE: CURSOR + " s5:516",
}
WATCH = {0x2ECED0: "", 0x2E9170: "a0:2048", 0x143BA8: ""}


def trace(vm, detailed):
    vm.cmd("untrace")
    for pc, args in {**WATCH, **(SAMPLES if detailed else {})}.items():
        vm.cmd(f"trace {pc:x} {args}".rstrip())


def cursor(row):
    return int.from_bytes(mem(row, CURSOR), "little")


def read_packets(vm, hits):
    # At the two starts any texture DMA upload has already completed.
    # The EE writes GS pairs through the uncached 0x30000000 alias.
    starts = [r for r in hits if field(r, "pc") in (SOLID, TEX)]
    ends = [r for r in hits if field(r, "pc") == DONE]
    eq(len(ends), len(starts), "complete packet spans")
    if not starts:
        return 0
    lo, hi = cursor(starts[0]), cursor(ends[-1])
    if not 0x30100000 <= lo < hi <= 0x32000000 or hi - lo > 0x200000:
        raise ValueError((hex(lo), hex(hi)))
    data = vm.read_ram(lo - 0x30000000, hi - lo)
    last = lo
    for start, end in zip(starts, ends):
        a, b = cursor(start), cursor(end)
        if not last <= a < b <= hi or (a | b) % 16 or b - a > 512:
            raise ValueError((hex(last), hex(a), hex(b)))
        last = b
        end["packet"] = data[a - lo : b - lo].hex()
    return len(starts)


def capture(out, joined, slot):
    jp = image("jp")
    ranges = joined_ranges(joined.read_bytes(), jp, *specs_at("RE1-Q"))
    for pc, size in SPANS:
        ranges[pc] = jp[pc - BASE : pc - BASE + size]
    out.mkdir(parents=True, exist_ok=False)
    with Armsx2Session(
        DISCS["jp"][0], CARD, out, renderer="sw", command_timeout=180
    ) as vm:
        theatre(vm, slot)
        eq(code_check(vm.read_ram(BASE, len(jp)), jp, ranges), [], "code and tables")
        trace(vm, False)
        start = vm.frame
        vm.press("circle")
        samples = []
        with gzip.open(out / "trace.jsonl.gz", "wt", compresslevel=3) as log:

            def record(hits):
                for r in hits:
                    if field(r, "pc") == 0x2ECED0:
                        eq(field(r, "t0"), slot, "theatre slot")
                    if field(r, "pc") == 0x143BA8:
                        raise ValueError("unexpected end of list")
                    log.write(json.dumps(r, separators=(",", ":")) + "\n")

            for step in range(1, COUNT + 1):
                vm.run(start + STRIDE * step - vm.frame - 1)
                record(read_trace(vm, out / "part"))
                trace(vm, True)
                for _ in range(2):
                    vm.run(1)
                    hits = read_trace(vm, out / "part")
                    n = read_packets(vm, hits)
                    samples.append((vm.frame, n))
                    record(hits)
                trace(vm, False)
                print(slot, step, samples[-2:], flush=True)
    meta = dict(
        slot=slot,
        start=start,
        samples=samples,
        checked=sum(map(len, ranges.values())),
        joined=hashlib.sha256(joined.read_bytes()).hexdigest(),
    )
    (out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("joined", type=Path)
    parser.add_argument("--slot", type=int, choices=CASES)
    args = parser.parse_args()
    for slot in [args.slot] if args.slot is not None else CASES:
        capture(args.out.resolve() / f"st{slot}", args.joined, slot)
