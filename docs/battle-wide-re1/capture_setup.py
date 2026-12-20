"""Read-only ARMSX2 probes for the ordinary map-to-animation handoff."""

import argparse
import gzip
import json
from pathlib import Path
import struct

from capture_mainline import (
    ISO,
    CARD,
    Armsx2Session,
    ROOT,
    code_check,
    eq,
    field,
    memory,
    read_trace,
    digest,
)
from capture_menu import JP
import setup_build as sb
import setup_record
import choice_build
import choice_record
import match

SP_CARD = ROOT.parent / "work/wide-fix-20261125/qa2-sp/game/save/Mcd001.ps2"
CASES = {
    "original": ["counter"],
    "best": ["counter"],
    "sp": [
        "counter",
        "split",
        "evasion",
        "defend",
        "evade",
        "glomar",
        "baldios",
        "rocket",
        "cover",
        "guard",
    ],
}
CTX_SIZE = dict(original=4256, best=4256, sp=4296)
SETUP = [r["symbol"] for r in match.rows(sb.V / "layout.tsv")]
PLAYER = ("tri", "center", "wide", "triple")
RAM = 0x2000000


def addresses(key, choices=False):
    layout, tables = (choice_build if choices else sb).settings(key)
    pc = {r["symbol"]: int(r["address"], 0) for r in layout + tables}
    pc.update({r["symbol"]: int(r[key], 0) for r in match.rows(sb.V / "imports.tsv")})
    if choices:
        pc.update(
            {
                r["symbol"]: int(r[key], 0)
                for r in match.rows(choice_build.W / "imports.tsv")
            }
        )
    pc["setup_return"] = sb.CALLERS[key] + 16
    return pc


def stage_id(key):
    return 18 if key == "sp" else 15


def require_stage(vm, key, pc):
    ident = stage_id(key)
    eq(vm.read_ram(pc["stage_id"], 4), struct.pack("<HH", ident, ident), "loaded stage")
    if key == "sp":
        eq(vm.read_ram(0x8045F0 + 48, 12), b"stg_013.bin\0", "SP resource")
    else:
        base = 0x7566F0 + (0x800 if key == "best" else 0)
        eq(vm.read_ram(base + 48, 12), b"stg_012.bin\0", "Z resource")


def ctx_ranges(key, pc):
    ctx = pc["map_animation"]
    return [(ctx, 4096), (ctx + 4096, CTX_SIZE[key] - 4096)]


def probes(key, pc, blocks):
    """Entry/return pairs keep the external argument registers and results."""
    points = {}

    def add(name, addr, mem=()):
        if addr in points and points[addr] != (name, mem):
            raise ValueError(f"address collision at {addr:#x}")
        points[addr] = name, mem

    def capture(name, mem=()):
        add(name, pc[name], mem)

    ctx = ctx_ranges(key, pc)
    for name in SETUP:
        if name == "begin_battle_setup":
            capture(name, blocks)
        elif name == "prepare_animation":
            capture(name, ctx)
        elif name == "configure_playback":
            capture(name, [(pc["action_work"], 204)])
        else:
            capture(name)
    capture("setup_return", ctx + [(pc["setup_output"], 308)])
    capture("open_animation", ctx)
    capture("select_animation_mode")
    capture("init_battle_info")
    capture("start_battle")
    capture("battle_tick")
    for r in match.rows(sb.V / "calls.tsv"):
        if r["scope"] == "external":
            n = r["symbol"]
            capture(n)
            extra = []
            if n == "choose_form":
                extra = ["sp:240"]
            if n == "list_variants":
                extra = ["sp:144"]
            if n == "get_effect":
                extra = ["v0:10"]
            add("after_" + n, int(r[key], 0) + 8, extra)
    if "weapon_available" in pc:
        # The shared TRI selector calls the same predicate in its own loop.
        add("after_weapon_available", pc["secondary_form"] + 0x2C)
        # list_variants ends in J, so member_variants returns at the
        # existing after_list_variants probe. Only JAL needs a new return.
        for edge in match.rows(choice_build.W / "calls.tsv"):
            if edge["scope"] == "external":
                capture(edge["symbol"])
                if edge["op"] == "jal":
                    add("after_" + edge["symbol"], int(edge[key], 0) + 8)
    return points


def install(vm, points):
    vm.cmd("untrace")
    for addr, (name, blocks) in points.items():
        params = " ".join(memory(*m) if isinstance(m, tuple) else m for m in blocks)
        vm.cmd(f"trace {addr:x} name={name} {params}".strip())


def once(rows, name):
    (event,) = [r for r in rows if r["name"] == name]
    return event


def discover(ram, rows, key, pc):
    """Build a small address list on the first pass. Only fresh trace bytes
    taken at the entry on a second pass will be used for the replay."""
    areas = []

    def span(a, n):
        if a < 0x100000 or n <= 0 or a + n > RAM:
            raise ValueError(f"unexpected EE address {a:#x} + {n}")
        areas.append((a, a + n))
        return a

    def get(a, fmt="I"):
        return struct.unpack_from("<" + fmt, ram, a)[0]

    e = once(rows, "begin_battle_setup")
    encounter = span(field(e, "a0"), 4372)
    result = span(field(e, "a1"), 10092)
    span(pc["map_animation"], CTX_SIZE[key])
    span(pc["setup_output"], 308)
    span(pc["stage_id"], 12)
    span(pc["stage_bits"], 1)
    span(pc["stage_info"] + 48 * stage_id(key), 1)
    span(pc["map_grid"], 12)

    def squad(a):
        span(a, 118)
        x, y = ram[a + 108 : a + 110]
        cell = span(get(pc["map_grid"]) + (y * 44 + x) * 8, 8)
        span(get(pc["terrain"]) + 28 * ram[cell + 1], 28)

    for offset in (8, 1244):
        squad(get(encounter + offset))
    for r in rows:
        if r["name"] == "weapon_available":
            slot = span(field(r, "a0"), 8)
            span(get(slot), 28)
        if r["name"] == "after_resolve_squad":
            squad(field(r, "v0"))
        if r["name"] != "add_member":
            continue
        a = field(r, "a1")
        if not a:
            continue
        span(a, 244)
        if not get(a + 216):
            continue
        span(get(a + 168), 2)
        for j in range(6):
            pilot = get(a + 176 + 4 * j)
            if pilot:
                span(pilot, 4)
                span(get(pilot), 87)
    n = get(result + 10084)
    if not 1 <= n <= 3:
        raise ValueError("unexpected action count")
    for i in range(n):
        num = max(get(result + 2 * i, "h"), get(result + 6960 + 2 * i, "h"))
        if not 1 <= num <= 3:
            raise ValueError("unexpected result count")
        for j in range(num):
            ptr = span(get(result + 240 + 12 * i + 4 * j), 12)
            src = span(get(ptr + 4), 40)
            span(get(ptr + 8), 40)
            item = get(src + 20)
            if item:
                span(item, 4)
                span(get(item), 27)
            for off, size in [(24, 32), (28, 20), (36, 84)]:
                extra = get(src + off)
                if extra:
                    span(extra, size)
    merged = []
    for a, b in sorted(areas):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [(p, min(4096, b - p)) for a, b in merged for p in range(a, b, 4096)]


def capture(
    vm, key, case, seed, directory, build, reference, summary, *, choices=False
):
    folder = directory / case
    folder.mkdir()
    pc = addresses(key, choices)
    original, text = reference
    image = (build / key / "joined.elf").read_bytes()
    ranges = match.joined_ranges(
        image, text, *(choice_build if choices else sb).settings(key)
    )
    eq(digest(image), summary["gnu"], "b50 image")
    eq(sum(map(len, ranges.values())), summary["mw"]["checked_bytes"], "rebuild size")

    def reset():
        vm.cmd("untrace")
        vm.cmd("load " + str(seed.resolve()))
        require_stage(vm, key, pc)
        eq(
            code_check(vm.read_ram(0x100000, len(text)), text, ranges),
            [],
            "loaded code and tables",
        )

    reset()
    install(vm, probes(key, pc, []))
    first = vm.frame
    vm.press("circle")
    vm.run(12)
    discovery = read_trace(vm, folder / "first")
    begin = once(discovery, "begin_battle_setup")
    finish = once(discovery, "setup_return")
    ram = vm.read_ram(0, RAM)
    blocks = discover(
        ram, discovery[discovery.index(begin) : discovery.index(finish)], key, pc
    )
    del ram
    reset()
    install(vm, probes(key, pc, blocks))
    start = vm.frame
    vm.press("circle")
    vm.run(97)
    trace = read_trace(vm, folder / "live")
    vm.cmd("untrace")
    eq(
        code_check(vm.read_ram(0x100000, len(text)), text, ranges),
        [],
        "post-start code and tables",
    )
    enter = once(trace, "begin_battle_setup")
    eq(enter["frame"] - start, begin["frame"] - first, "entry time")
    eq(
        [field(enter, t) for t in ("a0", "a1")],
        [field(begin, t) for t in ("a0", "a1")],
        "input pointers",
    )
    start_world = once(trace, "start_battle")
    first_tick = next(r for r in trace if r["name"] == "battle_tick")
    events = trace[trace.index(enter) : trace.index(first_tick) + 1]
    opened = once(events, "open_animation")
    done = once(events, "setup_return")
    with gzip.open(folder / "trace.jsonl.gz", "wt") as f:
        for row in events:
            f.write(json.dumps(row, separators=(",", ":")) + "\n")
    meta = dict(
        edition=key,
        case=case,
        start=start,
        stage=stage_id(key),
        seed=digest(seed.read_bytes()),
        blocks=blocks,
        reference=digest(original),
        joined=digest(image),
        checked=sum(map(len, ranges.values())),
        trace=digest((folder / "trace.jsonl.gz").read_bytes()),
    )
    (folder / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(
        key,
        case,
        len(events),
        sum(n for a, n in blocks),
        [e["frame"] - start for e in (enter, done, opened, start_world, first_tick)],
        flush=True,
    )


def run(args):
    builds = (choice_record if args.choices else setup_record).report()["versions"]
    for key in args.edition or sb.ED:
        path = JP if key == "sp" else ISO / (key + ".iso")
        card = SP_CARD if key == "sp" else CARD
        seed = args.sp if key == "sp" else args.mainline / key
        directory = args.out.resolve() / key
        directory.mkdir(parents=True, exist_ok=False)
        ref = sb.reference(args.elf_dir, key)
        with Armsx2Session(
            path, card, directory, renderer="sw", command_timeout=180
        ) as vm:
            vm.run(180)
            player = PLAYER if args.choices and key == "sp" else ()
            for case in args.only or [*CASES[key], *player]:
                folder = args.player if case in player else seed
                state = folder / ((case if key == "sp" else "ready") + ".p2s")
                capture(
                    vm,
                    key,
                    case,
                    state,
                    directory,
                    args.build,
                    ref,
                    builds[key],
                    choices=args.choices,
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("build", type=Path)
    p.add_argument("--elf-dir", type=Path, default=ROOT / "work/re1")
    p.add_argument("--mainline", type=Path, default=ROOT / "work/re1/re1u-cold")
    p.add_argument("--sp", type=Path, default=ROOT / "work/re1/re1v-pad")
    p.add_argument(
        "--choices",
        action="store_true",
        help="use the extended RE1-W build and observe weapon calls",
    )
    p.add_argument("--player", type=Path, default=ROOT / "work/re1/re1w-seeds")
    p.add_argument("--edition", nargs="+", choices=sb.ED)
    p.add_argument("--only", nargs="+")
    run(p.parse_args())
