"""Trace direct and indexed SP battle entry, decode, playback and cleanup.

No EE writes. OP starts automatically. ST uses the original theatre list.
"""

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

HEAD = "@5a2c30:4096"
TAIL = "@5a3c30:200"
OPTIONS = "@5a3ce0:22"
STATE = "@685840:40"
TABLE = "@75dc00:2816"
RECORD = "a0:2048"
POINTS = {
    0x2ECED0: OPTIONS,
    0x2E9DF0: OPTIONS,
    0x2E95D0: STATE,
    0x2E8F90: STATE,
    0x2E9670: STATE,
    0x2E9170: HEAD,
    0x2E9174: TAIL + " " + RECORD,
    0x2E95A8: HEAD,
    0x2E95AC: TAIL,
    0x2ED1A0: "",
    0x30D8F0: TABLE,
    0x30E160: TABLE,
    0x2F2E20: HEAD,
    0x2E9BB0: TAIL,
    0x30E190: "",
    0x2E9BDC: STATE,
    0x2E9C88: "@75a900:10",
    0x2E9DA8: "@75a900:10",
    0x2ED3C0: "",
    0x2E9CF0: STATE,
    0x2E9D58: STATE,
    0x2E9D78: STATE,
    0x2E9D90: STATE,
    0x143BA8: STATE,
}


def theatre(vm, slot):
    vm.run(1800)
    for key, delay in [
        ("start", 150),
        ("down", 55),
        ("circle", 240),
        *(("down", 55) for _ in range(3)),
        ("circle", 155),
        *(("right", 45) for _ in range(slot // 11)),
        *(("down", 24) for _ in range(slot % 11)),
    ]:
        vm.press(key)
        vm.run(delay)


def capture(out, joined, case, state):
    jp = image("jp")
    ranges = joined_ranges(joined.read_bytes(), jp, *specs(True))
    out.mkdir(exist_ok=False, parents=True)
    with Armsx2Session(
        DISCS["jp"][0], CARD, out, renderer="sw", command_timeout=180
    ) as vm:
        if case == "viewer":
            vm.run(180)
            vm.cmd("load " + str(state.resolve()))
            ensure_viewer(vm)
        elif case.startswith("st"):
            theatre(vm, int(case[2:]))
        else:
            vm.run(1800)
        eq(
            code_check(vm.read_ram(BASE, len(jp)), jp, ranges),
            [],
            "JP RAM vs joint link",
        )
        for pc, items in POINTS.items():
            vm.cmd(f"trace {pc:x} {items}".rstrip())
        start = vm.frame
        if case != "op":
            vm.press("start" if case == "viewer" else "circle")
        ends = decoded = 0
        key_frame = None
        with gzip.open(out / "trace.jsonl.gz", "wt") as log:
            for tick in range(300, 650001, 300):
                vm.run(start + tick - vm.frame)
                for row in read_trace(vm, out / "part"):
                    pc = field(row, "pc")
                    log.write(json.dumps(row, separators=(",", ":")) + "\n")
                    if pc == 0x2ECED0:
                        print(
                            case,
                            "mode",
                            field(row, "a1"),
                            "list",
                            field(row, "t0"),
                            flush=True,
                        )
                        if case.startswith("st"):
                            eq(field(row, "t0"), int(case[2:]), "theatre cursor")
                    elif pc == 0x2E9170:
                        decoded += 1
                        print(
                            case, "record", decoded, "frame", row["frame"], flush=True
                        )
                    elif pc == 0x143BA8:
                        ends += 1
                        print(
                            case,
                            "end",
                            ends,
                            field(row, "a0"),
                            row["frame"],
                            flush=True,
                        )
                        if ends == (3 if case == "op" else 1):
                            break
                else:
                    if case == "viewer" and tick == 900:
                        key_frame = vm.frame
                        vm.press("cross")
                    elif case.startswith("st") and not decoded and tick >= 1200:
                        raise ValueError("no indexed animation")
                    continue
                break
            else:
                raise TimeoutError(case)
    meta = dict(
        case=case,
        start=start,
        ends=ends,
        decoded=decoded,
        key=key_frame,
        seed=hashlib.sha256(state.read_bytes()).hexdigest()
        if case == "viewer"
        else None,
        joined=hashlib.sha256(joined.read_bytes()).hexdigest(),
        checked=sum(map(len, ranges.values())),
    )
    (out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("joined", type=Path)
    p.add_argument("--only", nargs="+", choices=["op", "viewer", "st9", "st21"])
    p.add_argument(
        "--jp", type=Path, default=ROOT / "work/re1/match/re1b/rt/batch/boot/pre.p2s"
    )
    args = p.parse_args()
    for case in args.only or ["op", "viewer", "st9", "st21"]:
        capture(args.out.resolve() / case, args.joined, case, args.jp)
