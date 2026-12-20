"""Capture the two unmodified Z discs from a map quicksave using pad inputs only."""

import argparse
import gzip
import json
from pathlib import Path
import struct
from types import SimpleNamespace

from capture_world import Armsx2Session, ROOT, code_check, eq, field, read_trace
from record import digest
import core_graph as cg
import mainline_build as z
import mainline_record
import match
from world_graph import stages

DATA = ROOT.parent / "srwz-zh"
ISO = DATA / "build/iso/sources"
CARD = DATA / "work/cheat-transfer-20261201/rtb/save/Mcd001.ps2"
# Relative to confirming the attack. Let each route reach map state 8 again.
ROUTES = {
    "normal": None,
    "circle": (605, "circle", 240),
    "early": (90, "cross", 3),
    "opening": (137, "cross", 3),
    "waiting": (558, "cross", 3),
    "adjacent": (604, "cross", 3),
    "cross": (605, "cross", 3),
    "closing": (1759, "cross", 3),
}
# Memory card CONTINUE. End two player phases, then switch demo to ON.
PAD = (
    "start",
    100,
    "down",
    16,
    "down",
    16,
    "circle",
    800,
    "circle",
    30,
    "circle",
    24,
    "circle",
    1950,
    "right",
    16,
    "circle",
    30,
    "circle",
    24,
    "circle",
    1100,
    "left",
    16,
    "circle",
    26,
    "right",
    16,
)
STATE = 0x141498
MAP = 0x141B00
RETURN = 0x142BF0
RESTORE = 0x142DB8


def addresses(key):
    return {
        r["symbol"]: int(r[key], 0)
        for f in ("layout", "tables", "imports")
        for r in match.rows(z.Z / (f + ".tsv"))
    }


def memory(addr, n):
    return f"@{addr:x}:{n}"


def dispatch(key, text):
    """Check the application transition addresses independently of either build."""
    offset = 0 if key == "original" else 0x800
    if len(text) < 0x334940 + 84 * 4:
        raise ValueError("truncated application switch")
    table = struct.unpack_from("<84I", text, 0x434140 + offset - cg.BASE)
    for i, t in (
        (8, MAP),
        (53, 0x142B18),
        (54, 0x142BC0),
        (56, 0x142B18),
        (57, 0x142BC0),
        (67, 0x142C40),
    ):
        eq(table[i], t, "application case")
    eq(cg.word(text, STATE), 0x00400008, "application JR v0")
    return table


def points(key, text):
    pc = addresses(key)
    off = 0x800 if key == "best" else 0
    app = 0x523930 + off
    ctx = 0x5239B0 + off
    world = pc["active_battle"]
    phase = memory(pc["playback_phase"], 4)
    control = memory(pc["playback"], 8)
    clock = memory(world + 14656 + 288, 24)
    fade = memory(world + 14656 + 16, 1) + " " + clock
    keys = memory(pc["battle_keys"], 4)
    cur = memory(world + 1026, 1)
    mode = memory(app, 20)
    ending = memory(pc["force_end"], 4)
    probes = {
        STATE: mode,
        MAP: mode,
        RETURN: mode,
        RESTORE: mode,
        pc["select_animation_mode"]: "",
        pc["open_animation"]: memory(ctx + 4240, 14),
        pc["battle_drive"]: phase,
        pc["start_battle"]: control,
        pc["read_playback"]: control + " " + keys,
        pc["battle_tick"]: control,
        pc["battle_tick"] + 0xDC: cur,
        pc["battle_tick"] + 0xF8: "",
        pc["battle_tick"] + 0x438: cur,
        pc["battle_tick"] + 0x770: control + " " + fade + " " + ending,
        pc["battle_tick"] + 0x808: control + " " + fade,
        pc["tick_fade"]: control + " " + fade,
        pc["tick_fade"] + 0x80: memory(world + 14656 + 247, 1),
        pc["tick_fade"] + 0xE0: fade,
        pc["step_fade"]: control + " " + fade,
        pc["step_fade"] + 0x38: fade,
        pc["tween_opacity"]: fade,
        pc["tick_scene"] + 0x34: "",
        pc["tick_scene"] + 0x54: "",
        pc["finish"]: "fp:4 " + phase,
        pc["destroy_world"]: control,
        pc["close_animation"]: "",
        pc["begin_portraits"]: "",
        pc["portrait_status"] + 0x38: "",
        pc["portrait_status"] + 0x290: "",
    }
    for _, addr in stages(text, pc).values():
        probes[addr] = ""
    return probes


def confirm_stage(vm, key):
    delta = 0x800 if key == "best" else 0
    eq(vm.read_ram(0x558564 + delta, 4), struct.pack("<HH", 15, 15), "STAGE pair")
    eq(vm.read_ram(0x7566F0 + delta + 48, 12), b"stg_012.bin\0", "stage resource")
    eq(vm.read_ram(0x523930 + delta, 4), struct.pack("<I", 8), "map state")


def ready(vm, out, key):
    vm.run(1500)
    for action in PAD:
        if isinstance(action, int):
            vm.run(action)
        else:
            vm.press(action)
    confirm_stage(vm, key)
    vm.cmd("state ready")
    return out / "ready.p2s"


def capture(vm, root, case, key, joined, seed, text, ranges, live):
    path = root / case
    path.mkdir()
    vm.cmd("untrace")
    vm.cmd("load " + str(seed.resolve()))
    confirm_stage(vm, key)
    eq(live(), [], "pre-battle code and tables")
    for addr, extra in points(key, text).items():
        vm.cmd(f"trace {addr:x} {extra}".rstrip())
    start = vm.frame
    vm.press("circle")
    command = ROUTES[case]
    restored = False
    with gzip.open(path / "trace.jsonl.gz", "wt", compresslevel=2) as trace:
        for end in range(120, 12001, 120):
            if command and vm.frame - start <= command[0] < end:
                vm.run(start + command[0] - vm.frame)
                vm.press(command[1], command[2])
            if vm.frame < start + end:
                vm.run(start + end - vm.frame)
            for row in read_trace(vm, path / "part"):
                addr = field(row, "pc")
                trace.write(json.dumps(row, separators=(",", ":")) + "\n")
                if addr == RESTORE:
                    restored = True
                if restored and addr == MAP:
                    break
            else:
                continue
            break
        else:
            raise TimeoutError(f"{key} {case} did not return to the map")
    vm.cmd("untrace")
    confirm_stage(vm, key)
    eq(live(), [], "post-battle code and tables")
    meta = dict(
        edition=key,
        case=case,
        start=start,
        returned=row["frame"] - start,
        seed=digest(seed.read_bytes()),
        joined=digest(joined.read_bytes()),
        reference=z.EDITIONS[key].sha256,
        checked=sum(map(len, ranges.values())),
        trace=digest((path / "trace.jsonl.gz").read_bytes()),
    )
    (path / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(key, case, meta["returned"], flush=True)


def run(args, key):
    ref = SimpleNamespace(iso_dir=args.iso_dir, elf_dir=None)
    _, text = z.reference(ref, key)
    dispatch(key, text)
    joined = args.build / key / "joined.elf"
    official = mainline_record.report()["versions"][key]
    ranges = match.joined_ranges(joined.read_bytes(), text, *z.specs(key))
    eq(sum(map(len, ranges.values())), official["mw"]["checked_bytes"], "load size")
    out = args.out.resolve() / key
    out.mkdir(exist_ok=False, parents=True)
    with Armsx2Session(
        args.iso_dir / (key + ".iso"),
        args.card,
        out,
        renderer="sw",
        command_timeout=180,
    ) as vm:

        def live():
            ee = vm.read_ram(cg.BASE, len(text))
            eq(dispatch(key, ee), dispatch(key, text), "live application switch")
            return code_check(ee, text, ranges)

        if args.seed:
            vm.run(180)
            seed = args.seed / key / "ready.p2s"
        else:
            seed = ready(vm, out, key)
        print(key, "ready", vm.frame, flush=True)
        for case in args.only or ROUTES:
            capture(vm, out, case, key, joined, seed, text, ranges, live)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("build", type=Path)
    parser.add_argument("--iso-dir", type=Path, default=ISO)
    parser.add_argument("--card", type=Path, default=CARD)
    parser.add_argument("--seed", type=Path)
    parser.add_argument("--edition", choices=z.EDITIONS)
    parser.add_argument("--only", nargs="+", choices=ROUTES)
    args = parser.parse_args()
    for edition in [args.edition] if args.edition else z.EDITIONS:
        run(args, edition)
