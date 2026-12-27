"""Follow the two matrix inputs of the actor and shadow paths on SP v4 and v21."""

import argparse
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path

from capture_world import (
    Armsx2Session,
    CARD,
    DISCS,
    ROOT,
    image,
    code_check,
    eq,
    joined_ranges,
    read_trace,
)
from replay import F, BASE
from script_assets import Archive
import choice_build

MOTION = F / "p0/motion"
LIMITS = {157: 1950, 227: 1500, 245: 2450, 249: 2250}
IDS = tuple(LIMITS)
POINTS = (0x300B80, 0x300B98, 0x300BA0, 0x30129C, 0x3012B8, 0x3012C0)
SPEC = importlib.util.spec_from_file_location(
    "wide21", ROOT / "decomp/battle/offline/inputs/v21/replay.py"
)
wide = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(wide)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def seed_path(twp):
    return MOTION / ("cover/audit" if twp == 157 else "") / str(twp) / "pre.p2s"


def checkpoints(twp):
    return [300, *range(450, LIMITS[twp], 150), LIMITS[twp]]


def run(out, joined, ids, modes):
    jp, v4 = image("jp"), image("v4")
    elf = joined.read_bytes()
    ranges = joined_ranges(elf, jp, *choice_build.settings("sp"))
    frozen, extra = wide.base.build(), wide.build()
    archive = Archive("TWP")
    out.mkdir(exist_ok=False, parents=True)
    with Armsx2Session(
        DISCS["v4"][0], CARD, out, renderer="sw", command_timeout=180
    ) as vm:
        vm.run(170)
        for twp in ids:
            seed = seed_path(twp)
            data = archive.read(twp)
            for mode in modes:
                folder = out / (str(twp) + "-" + mode)
                folder.mkdir()
                vm.cmd("untrace")
                vm.cmd("load " + str(seed.resolve()))
                diffs = code_check(vm.read_ram(0x100000, len(v4)), v4, ranges)
                eq(vm.read_ram(0x81DA50, 4), b"\1\0\0\0", "wide flag")
                verify = wide.install(vm, frozen, extra) if mode == "v21" else None
                for pc in POINTS:
                    vm.cmd(f"trace {pc:x} s2:512")
                if verify:
                    vm.cmd(f"trace {frozen[1]['project15'] + 16:x} s2:512")
                for pc in (0x30E88C, 0x143BA8, 0x2E9C88, 0x440720):
                    vm.cmd(f"trace {pc:x}")
                start = vm.frame
                vm.press("start")
                offset = vm.frame
                print(twp, mode, start, "ready", len(diffs), flush=True)
                resident = []
                with gzip.open(folder / "trace.jsonl.gz", "wt", compresslevel=2) as log:
                    for t in checkpoints(twp):
                        vm.run(offset + t - vm.frame)
                        eq(
                            sha(vm.read_ram(BASE, len(data))),
                            sha(data),
                            "resident TWP at " + str(t),
                        )
                        resident.append(t)
                        for e in read_trace(vm, out / "part"):
                            log.write(json.dumps(e, separators=(",", ":")) + "\n")
                if verify:
                    verify()
                meta = dict(
                    twp=twp,
                    mode=mode,
                    start=start,
                    offset=offset,
                    checked=sum(map(len, ranges.values())),
                    differences=diffs,
                    ended=vm.frame - offset,
                    resident=resident,
                    project=frozen[1]["project15"] + 16,
                    seed=sha(seed.read_bytes()),
                    joined=sha(elf),
                    script=sha(data),
                    trace=sha((folder / "trace.jsonl.gz").read_bytes()),
                )
                (folder / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
                print(twp, mode, meta["ended"], offset, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("joined", type=Path)
    p.add_argument("--only", type=int, nargs="+", choices=IDS)
    p.add_argument("--modes", nargs="+", choices=["v4", "v21"])
    args = p.parse_args()
    run(args.out.resolve(), args.joined, args.only or IDS, args.modes or ["v4", "v21"])
