"""Trace the independent animation helpers on a Japanese SP boot and battle."""

import argparse
import json
from pathlib import Path

from capture_world import (
    ROOT,
    CARD,
    Armsx2Session,
    capture,
    code_check,
    ensure_viewer,
    eq,
    image,
    joined_ranges,
    read_trace,
    V4_STATES,
)
from capture_menu import JP, word
from animation_build import specs
from record import digest


RENDERER = 0x68B5C0
# (stride, pool header, tag array, payload) relative to the renderer.
POOLS = {
    0x2ED0C8: (64, 0xCF370, 0xC4C90, 0x10C90),
    0x2ED0F8: (512, 0xCF350, 0xC8890, 0x24C90),
    0x2F52F8: (8, 0xCF390, 0xCCD0, 0xA4D0),
}
N = 1280
CHUNK = N * 12 // 4
CACHE = "@61bfc0:2560"
PORT = "@61e450:144"
DECODER = "@4ee8d0:92"
HIT = "@4cafd4:18 @625308:14"
FILES = {
    0x30F180: "a0:48",
    0x30F19C: "sp:80",
    0x30F1A4: "",
    0x30F1B0: "a0:48",
    0x30F1D8: "sp:96",
    0x30F1E0: "",
}
CONTROL = {
    0x4142B0: "a2:1",
    0x4453B0: "s0:6",
    0x448930: "a2:84",
    0x448B10: "t8:32",
    0x2ECED0: "",
    0x300710: "s5:32",
    0x30073C: "@68b5b8:4",
}


def pool_chunks(header, tags):
    yield f"@{RENDERER + header:x}:32"
    for i in range(4):
        yield f"@{RENDERER + tags + CHUNK * i:x}:{CHUNK}"


POINTS = {
    **FILES,
    0x2E89C0: "a0:32",
    **{pc: " ".join(pool_chunks(h, t)) for pc, (_, h, t, _) in POOLS.items()},
    0x307F30: "a0:1028",
    0x307F6C: "v1:196",
    0x307FB4: "s1:1028",
    0x174C10: CACHE,
    0x174C28: "v1:2",
    0x174540: "",
    0x174770: "",
    0x174C80: CACHE,
    0x174320: "a1:24 " + CACHE,
    0x174334: "v0:2",
    0x174374: "v0:2",
    0x1743B0: "v1:1",
    0x174480: "a1:24",
    0x181FD0: "a1:48 a2:48",
    0x181A80: "",
    0x182058: PORT,
    0x182060: f"{PORT} {DECODER}",
    0x1822F8: f"{PORT} {DECODER}",
    0x182098: "",
    0x18218C: "",
    0x1821C4: "a0:8",
    0x182224: "",
    0x18223C: "",
    0x18F930: "",
    0x30075C: HIT,
    0x300784: HIT,
}


def boot(out, joined):
    """Collect only file operations that precede the normal-viewer state."""
    disc = image("jp")
    ranges = joined_ranges(joined.read_bytes(), disc, *specs())
    out.mkdir(parents=True, exist_ok=False)
    with Armsx2Session(JP, CARD, out, renderer="sw", command_timeout=180) as vm:
        for pc, extra in FILES.items():
            vm.cmd(f"trace {pc:x} {extra}".strip())
        vm.run(1800)
        for key, delay in [
            ("start", 150),
            ("right", 55),
            ("down", 55),
            ("circle", 150),
            ("circle", 180),
            ("cross", 55),
            ("circle", 132),
        ]:
            vm.press(key)
            vm.run(delay)
        ensure_viewer(vm)
        eq(
            code_check(vm.read_ram(0x100000, len(disc)), disc, ranges),
            [],
            "boot readback",
        )
        events = read_trace(vm, out / "boot.jsonl")
        stop = vm.frame
    meta = dict(
        case="boot",
        disc="jp",
        start=0,
        returned=stop,
        joined=digest(joined.read_bytes()),
        checked=sum(map(len, ranges.values())),
        differences=[],
    )
    (out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print("boot", len(events), flush=True)


def prepare_wide(out, seed):
    """Cycle units using the normal viewer shortcut, leaving the game intact."""
    out.mkdir(exist_ok=False, parents=True)
    with Armsx2Session(JP, CARD, out, renderer="sw", command_timeout=180) as vm:
        vm.run(180)
        vm.cmd("load " + str(seed.resolve()))
        cfg = ensure_viewer(vm)
        for _ in range(9):
            vm.cmd("hold r1")
            vm.run(13)
            vm.press("circle")
            vm.cmd("release r1")
            vm.run(34)
        eq(word(vm, cfg + 8), 16, "wide unit")
        eq(vm.read_ram(0x7B9B4A + 68 * 16, 1), b"\x01", "wide flag")
        vm.cmd("state " + str(out / "wide.p2s"))
    return out / "wide.p2s"


def prepare_feedback(out, seed):
    """Change only the high bit of the primary order via the action panel."""
    out.mkdir(exist_ok=False, parents=True)
    with Armsx2Session(JP, CARD, out, renderer="sw", command_timeout=180) as vm:
        vm.run(180)
        vm.cmd("load " + str(seed.resolve()))
        cfg = ensure_viewer(vm)
        before = vm.read_ram(cfg, 158)
        for key, wait in [
            ("down", 24),
            ("down", 24),
            ("down", 24),
            ("circle", 104),
            ("square", 28),
            ("circle", 72),
            ("circle", 72),
        ]:
            vm.press(key)
            vm.run(wait)
        eq(ensure_viewer(vm), cfg, "viewer configuration")
        eq(
            vm.read_ram(cfg, 158),
            bytes([before[0] | 128]) + before[1:],
            "order high bit",
        )
        vm.cmd("state " + str(out / "feedback.p2s"))
    return out / "feedback.p2s"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("joined", type=Path)
    p.add_argument(
        "--jp", type=Path, default=ROOT / "work/re1/match/re1b/rt/batch/boot/pre.p2s"
    )
    p.add_argument("--v4", type=Path, default=ROOT / "work/re1")
    p.add_argument(
        "--only",
        nargs="+",
        choices=["boot", "jp", "jp_wide", "jp_feedback", *map(str, V4_STATES)],
        default=["boot", "jp"],
    )
    args = p.parse_args()
    for case in args.only:
        out = args.out.resolve() / case
        if case == "boot":
            boot(out, args.joined)
        else:
            if case == "jp_wide":
                seed = prepare_wide(out.parent / "select-wide", args.jp)
            elif case == "jp_feedback":
                seed = prepare_feedback(out.parent / "select-feedback", args.jp)
            elif case == "jp":
                seed = args.jp
            else:
                seed = args.v4 / V4_STATES[int(case)] / "pre.p2s"
            capture(
                out,
                args.joined,
                case,
                seed,
                world=False,
                extra={**POINTS, **CONTROL} if case == "jp_feedback" else POINTS,
                selection=specs(),
            )
