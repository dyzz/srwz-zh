"""Collect original SP tile and page lookups without changing EE state."""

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
    STATE,
    code_check,
    field,
    image,
    read_trace,
    theatre,
)
from check_world import eq, joined_ranges, specs_at

# Zero-based script indices. ST24 contains both backgrounds. In ST25
# both teams use 38. Capture the request as well as the actual scan.
CASES = {24: 21, 25: 7}
SPANS = ((0x2FBBA0, 5268), (0x2FE1A0, 712), (0x487A10, 112))
WATCH = {
    0x2ECED0: "",
    0x2E9170: "a0:2048 " + STATE,
    0x2FF8DC: "",
    0x143BA8: "",
}
SAMPLES = {
    0x2FBBA0: "a1:40 a2:192",
    0x2FBBF0: "v1:560",
    0x2FBC80: "v1:36 fp:12",
    0x2FC3F8: "a2:2 fp:12",
    0x2FC404: "s3:8 t1:24 t2:8 fp:12",
    0x2FE1A0: "a0:258",
    0x2FE460: "a0:258",
    0x2FC538: "s3:8 s7:8 s1:8 s2:32",
    0x2FCE30: "",
    0x2FD000: "",
}


def trace(vm, detailed):
    vm.cmd("untrace")
    for pc, spec in {**WATCH, **(SAMPLES if detailed else {})}.items():
        vm.cmd(f"trace {pc:x} {spec}".rstrip())


def capture(out, joined, slot):
    jp = image("jp")
    ranges = joined_ranges(joined.read_bytes(), jp, *specs_at("RE1-P"))
    for pc, size in SPANS:
        ranges[pc] = jp[pc - BASE : pc - BASE + size]
    out.mkdir(parents=True, exist_ok=False)
    want = CASES[slot]
    with Armsx2Session(
        DISCS["jp"][0], CARD, out, renderer="sw", command_timeout=180
    ) as vm:
        theatre(vm, slot)
        eq(code_check(vm.read_ram(BASE, len(jp)), jp, ranges), [], "code and tables")
        trace(vm, False)
        start = vm.frame
        vm.press("circle")
        index, current, sampled = -1, None, set()
        capturing = False
        with gzip.open(out / "trace.jsonl.gz", "wt", compresslevel=2) as log:
            while vm.frame - start < 150000:
                vm.run(1 if capturing else 60 if index >= want - 1 else 300)
                hits = read_trace(vm, out / "part")
                seen, buffers = False, []
                for row in hits:
                    pc = field(row, "pc")
                    if pc in WATCH:
                        if pc == 0x2ECED0:
                            eq(field(row, "t0"), slot, "theatre slot")
                        elif pc == 0x2E9170:
                            index += 1
                            current = None
                            print(slot, index, "record", row["frame"], flush=True)
                        elif pc == 0x2FF8DC:
                            current = field(row, "v0")
                            print(
                                slot,
                                index,
                                "request",
                                current,
                                row["frame"],
                                flush=True,
                            )
                        elif pc == 0x143BA8:
                            raise ValueError("unexpected end of list")
                    elif pc == 0x2FC404 and field(row, "s3") == field(row, "t2"):
                        seen = True
                    elif pc == 0x2FC538:
                        buffers.append(field(row, "t2"))
                if seen and current in (37, 38) and current not in sampled:
                    # output points into the EE's 0x30000000 alias. The
                    # runner's dump command takes a physical RAM offset.
                    lo, hi = min(buffers), max(buffers) + 304
                    if not 0x30100000 <= lo < hi <= 0x32000000 or hi - lo > 0x200000:
                        raise ValueError("unexpected packet addresses")
                    ram = vm.read_ram(lo - 0x30000000, hi - lo)
                    for row in hits:
                        if field(row, "pc") == 0x2FC538:
                            pos = field(row, "t2") - lo
                            row["packet"] = ram[pos : pos + 304].hex()
                        log.write(json.dumps(row, separators=(",", ":")) + "\n")
                    sampled.add(current)
                    print(
                        slot,
                        index,
                        "sample",
                        current,
                        vm.frame,
                        len(buffers),
                        flush=True,
                    )
                else:
                    for row in hits:
                        if field(row, "pc") in WATCH:
                            log.write(json.dumps(row, separators=(",", ":")) + "\n")
                if index > want or (slot == 25 and sampled):
                    break
                need = index == want and current in (37, 38) and current not in sampled
                if need != capturing:
                    trace(vm, need)
                    capturing = need
            else:
                raise TimeoutError(slot)
    meta = dict(
        slot=slot,
        target=want,
        start=start,
        samples=sorted(sampled),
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
    for slot in [args.slot] if args.slot else CASES:
        capture(args.out.resolve() / f"st{slot}", args.joined, slot)
