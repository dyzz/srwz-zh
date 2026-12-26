"""Seed the SP world once, immediately before battle preparation."""

import json
from pathlib import Path

from capture_wide_routes import CARD, DISCS, Armsx2Session, read_trace, seed_path
from check_world import field, mem

from common import R


def capture(vm, n, out):
    vm.cmd("untrace")
    seed = seed_path(n)
    if not seed.is_file():
        seed = R / f"work/re1/run{n}/pre.p2s"
    vm.cmd("load " + str(seed.resolve()))
    for a, h in (
        (0x2E9DF0, "a0:4096"),
        (0x2E9670, "@5a2c30:4096 @5a3c30:200"),
        (0x30E190, "@5a2c30:4096 @5a3c30:200"),
        (0x30E7B0, ""),
        (0x13A1F0, ""),
    ):
        vm.cmd(f"trace {a:x} {h}".strip())
    vm.press("start")
    start = vm.frame
    vm.run(156)
    hits = read_trace(vm, out / "part")
    first = {}
    for h in hits:
        pc = field(h, "pc")
        if pc not in first:
            first[pc] = h
    print(
        n,
        start,
        [
            (hex(pc), h["frame"] - start, hex(field(h, "a0")), hex(field(h, "a1")))
            for pc, h in first.items()
        ],
        flush=True,
    )
    (out / f"{n}.json").write_text(json.dumps(hits))
    for pc in (0x2E9670, 0x30E190):
        if pc in first:
            (out / f"{n}_{pc:x}.ctx").write_bytes(
                mem(first[pc], "@5a2c30:4096") + mem(first[pc], "@5a3c30:200")
            )
    if n == 245:
        vm.cmd("untrace")
        vm.cmd("load " + str(seed.resolve()))
        vm.press("start")
        vm.run(int(first[0x2E9DF0]["frame"]) - start + 1)
        (out / "init.mem").write_bytes(vm.read_ram(0, 0x2000000))
        print("base", vm.frame, flush=True)


if __name__ == "__main__":
    out = Path("start2").resolve()
    out.mkdir(exist_ok=False)
    with Armsx2Session(
        DISCS["v4"][0], CARD, out, renderer="sw", command_timeout=180
    ) as vm:
        vm.run(170)
        capture(vm, 245, out)
