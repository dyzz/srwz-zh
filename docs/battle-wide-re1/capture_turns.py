"""Read the SP animation planner input and result. Stop at the first world tick."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

from capture_world import (
    BASE,
    CARD,
    DISCS,
    ROOT,
    V4_STATES,
    Armsx2Session,
    code_check,
    ensure_viewer,
    eq,
    field,
    image,
    joined_ranges,
    read_trace,
    specs,
)

CASES = ["jp", *map(str, V4_STATES)]
TABLE = "@75dc00:2816"
CONTEXT = "@75a970:4"
POINTS = {
    0x30D8F0: f"{TABLE} {CONTEXT}",
    # The runner allows 4096 bytes per capture. The second team starts
    # at +1708, so the second read covers the remaining 2588 bytes.
    0x30D964: "v0:4096",
    0x30D978: "v0:2588",
    0x2EED30: "a0:28",
    0x2EEDA0: "a0:32",
    0x2EEE30: "a0:32",
    0x2EEFF0: "",
    0x2EF3B0: "",
    0x2EF610: "",
    0x30E160: f"{TABLE} {CONTEXT}",
    0x30E190: "",
    0x30E7B0: "",
}


def capture(out, joined, case, state):
    disc = "jp" if case == "jp" else "v4"
    target = image(disc)
    layout, tables = specs(True)
    ranges = joined_ranges(joined.read_bytes(), image("jp"), layout, tables)
    out.mkdir(parents=True, exist_ok=False)
    with Armsx2Session(
        DISCS[disc][0], CARD, out, renderer="sw", command_timeout=180
    ) as vm:
        vm.run(180)
        vm.cmd("load " + str(state.resolve()))
        ensure_viewer(vm)
        diffs = code_check(vm.read_ram(BASE, len(target)), target, ranges)
        if disc == "jp":
            eq(diffs, [], "JP EE vs joint build")
        for pc, args in POINTS.items():
            vm.cmd(f"trace {pc:x} {args}".rstrip())
        start = vm.frame
        vm.press("start")
        events = []
        for tick in range(90, 3601, 90):
            vm.run(start + tick - vm.frame)
            for event in read_trace(vm, out / "part"):
                events.append(event)
                if field(event, "pc") == 0x30E7B0:
                    break
            else:
                continue
            break
        else:
            raise TimeoutError(case)
    meta = dict(
        case=case,
        disc=disc,
        start=start,
        seed=hashlib.sha256(state.read_bytes()).hexdigest(),
        joined=hashlib.sha256(joined.read_bytes()).hexdigest(),
        checked=sum(map(len, ranges.values())),
        differences=diffs,
    )
    (out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    with gzip.open(out / "trace.jsonl.gz", "wt") as fp:
        for event in events:
            fp.write(json.dumps(event, separators=(",", ":")) + "\n")
    print(
        case, len(events), "trace events,", len(diffs), "disc differences", flush=True
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("joined", type=Path)
    p.add_argument(
        "--jp", type=Path, default=ROOT / "work/re1/match/re1b/rt/batch/boot/pre.p2s"
    )
    p.add_argument("--v4", type=Path, default=ROOT / "work/re1")
    p.add_argument("--only", choices=CASES, nargs="+")
    args = p.parse_args()
    for case in args.only or CASES:
        state = args.jp if case == "jp" else args.v4 / V4_STATES[int(case)] / "pre.p2s"
        capture(args.out.resolve() / case, args.joined, case, state)
