"""Replay mainline ARMSX2 battle controls and mask submissions with the matched C."""

import argparse
from collections import Counter, defaultdict
import ctypes as ct
import gzip
import json
from itertools import groupby
from pathlib import Path
import struct
import subprocess
import tempfile
from types import SimpleNamespace

from capture_mainline import (
    ISO,
    MAP,
    RESTORE,
    RETURN,
    ROUTES,
    STATE,
    addresses,
    dispatch,
    memory,
    cg,
    digest,
    eq,
    field,
    match,
    points,
    stages,
    z,
)
from check_setup import mem, part
from entry_control import write


def adapter(folder, level):
    path = Path(folder) / ("mainline" + level + ".dylib")
    subprocess.run(
        [
            "clang",
            "-DSRWZ_MAINLINE=1",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-Wno-unused-parameter",
            "-Wno-sign-compare",
            "-Wno-pointer-to-int-cast",
            "-Wno-int-to-pointer-cast",
            "-fno-strict-aliasing",
            "-ffp-contract=off",
            "-I.",
            "-Ibattle",
            "-I../../z/matching",
            "-shared",
            "-fPIC",
            level,
            "tests/mainline_replay.c",
            "-o",
            str(path),
        ],
        cwd=match.HERE,
        check=True,
    )
    library = ct.CDLL(str(path))
    p = ct.c_void_p
    for name, args in (
        ("replay_reset", [p, ct.c_ubyte]),
        ("replay_input", [p, p, p]),
        ("replay_mode", [p, *([ct.c_ubyte] * 4)]),
        ("replay_tween", [p, ct.c_float, ct.c_float, ct.c_ushort]),
        ("replay_fade", [p, p, p]),
    ):
        fn = getattr(library, name)
        fn.argtypes = args
        fn.restype = ct.c_int if name == "replay_fade" else None
    return library


def load(root, key, case):
    d = root / key / case
    meta = json.loads((d / "meta.json").read_text())
    trace = d / "trace.jsonl.gz"
    eq(digest(trace.read_bytes()), meta["trace"], "trace digest")
    with gzip.open(trace, "rt") as f:
        rows = list(map(json.loads, f))
    return meta, rows


def scalar(r, key):
    return int.from_bytes(mem(r, key), "little")


def verify_handlers(pc, graph, scene):
    """Use SP's command names on the page only after checking both tables."""
    sp = {r["address"]: r["symbol"] for r in z.ab.specs()[0]}
    for k, table in [("world", graph), ("scene", scene)]:
        entries = {
            int(op): pc[sp[r["address"]]]
            for r in match.rows(match.BATTLE / "core.tsv")
            for op in r[k].split(",")
            if op
        }
        eq({op: pair[1] for op, pair in table.items()}, entries, k + " handlers")


def check_rows(key, case, rows, meta, text, lib):
    """Inspect complete driver calls, including status across internal waits."""
    pc = addresses(key)
    app = 0x523930 + (0x800 if key == "best" else 0)
    world = pc["active_battle"]
    fade = world + 14656
    ctrl = memory(pc["playback"], 8)
    phase = memory(pc["playback_phase"], 4)
    pad = memory(pc["battle_keys"], 4)

    def clock(r):
        return mem(r, memory(fade + 16, 1)) + mem(r, memory(fade + 288, 24))

    def frame(r):
        return r["frame"] - meta["start"]

    def at(r):
        return field(r, "pc")

    def val(r):
        return field(r, "v0")

    def arg(r):
        return field(r, "a0")

    def state(r):
        return struct.unpack("<5I", mem(r, memory(app, 20)))[0]

    def only(group, name, offset=0):
        return part(group, pc[name] + offset)

    table = dispatch(key, text)
    graph = stages(text, pc)
    scene = cg.scenes(text, pc)
    verify_handlers(pc, graph, scene)
    decision = pc["battle_tick"] + 0x770
    command = ROUTES[case]
    counts = Counter()
    observed = defaultdict(list)
    names = points(key, text)
    for i, r in enumerate(rows):
        if at(r) not in names or (i and rows[i - 1]["cycle"] > r["cycle"]):
            raise ValueError("unexpected trace PC or event order")
        observed[at(r)].append(r)
    states = observed[STATE]
    for r in states:
        eq(field(r, "s2"), state(r), "application state")
        eq(val(r), table[state(r)], "application dispatch")
    eq(
        [s for s, _ in groupby(map(state, states))],
        [8, 52, 53, 54, 67, 8],
        "map transition",
    )
    restore = part(rows, RESTORE)
    eq((state(restore), val(restore)), (67, 8), "restore saved map state")
    eq(
        (at(rows[-1]), state(rows[-1]), frame(rows[-1])),
        (MAP, 8, meta["returned"]),
        "returned to map",
    )
    if not restore["cycle"] < states[-1]["cycle"] < rows[-1]["cycle"]:
        raise ValueError("invalid map return order")
    mode = only(rows, "select_animation_mode")
    opened = only(rows, "open_animation")
    ctx = app + 128
    eq(
        (arg(mode), field(mode, "a1"), arg(opened)),
        (ctx, 0, ctx),
        "normal animation mode",
    )
    args = [field(mode, k) & 255 for k in ("a1", "a2", "a3", "t0")]
    out = ct.create_string_buffer(25)
    lib.replay_mode(out, *args)
    data = mem(opened, memory(ctx + 4240, 14))
    eq(data[5:], out.raw[:9], "animation mode C replay")
    eq(struct.unpack_from("<I", data)[0], 2, "attack and counterattack")
    lib.replay_reset(out, 0)
    playback = out.raw[:8]
    ready = only(rows, "start_battle")
    eq((arg(ready), mem(ready, ctrl)), (world, playback), "reset playback")
    drives = observed[pc["battle_drive"]]
    primary = [r for r in states if state(r) == 54]
    for keypc in (pc["finish"], RETURN):
        eq(len(observed[keypc]), len(drives), "driver status count")
    eq(len(primary), len(drives), "state 54 count")
    eq(len(observed[pc["battle_tick"]]), len(drives) - 1, "world count")
    eq(len(observed[pc["read_playback"]]), len(drives) - 1, "pad count")
    entry = drives[0]
    if (
        not mode["cycle"]
        < opened["cycle"]
        < entry["cycle"]
        < ready["cycle"]
        < drives[1]["cycle"]
    ):
        raise ValueError("invalid setup order")
    world_ops = Counter()
    scene_ops = Counter()
    masks = []
    skip = -1
    first_key = -1
    busy = 0
    submitted = 0
    last_draw = -1
    cursor = 0
    cursor_key = memory(world + 1026, 1)
    timeline = []
    locks = []
    fade_clock = b"\0" + struct.pack("<5fHH", 0, 0, 0, 1, 1, 1, 0)
    trace_groups = iter(rows)

    def next_drive():
        group = []
        for item in trace_groups:
            group.append(item)
            if at(item) == RETURN:
                return group
        raise ValueError("missing driver return")

    for i, start in enumerate(drives):
        group = next_drive()
        end = group[-1]
        done = only(group, "finish")
        final = i == len(drives) - 1
        eq(
            (field(start, "ra"), scalar(start, phase)),
            (0x142BE0, int(i != 0)),
            "driver entry",
        )
        eq(
            (field(done, "fp"), scalar(done, "fp:4"), scalar(done, phase)),
            (field(start, "a1"), int(final), 1),
            "driver status slot",
        )
        eq((arg(end), state(end)), (int(final), 54), "caller result")
        if not primary[i]["cycle"] < start["cycle"] < done["cycle"] < end["cycle"]:
            raise ValueError("driver call order")
        if not i:
            continue
        t = frame(start)
        eq(t, frame(drives[1]) + i - 1, "frame continuity")
        inp = only(group, "read_playback")
        tick = only(group, "battle_tick")
        before = part(group, decision)
        post = only(group, "battle_tick", 0x808)
        eq(
            (arg(inp), arg(tick)),
            (pc["playback"], world),
            "controller and world pointers",
        )
        eq(mem(inp, ctrl), playback, "playback continuity")
        held = pressed = 0
        if command and command[0] < t <= command[0] + command[2]:
            held = 0x40 if command[1] == "cross" else 0x20
            if t == command[0] + 1:
                pressed = held
                first_key = t
        eq(mem(inp, pad), struct.pack("<HH", held, pressed), "requested pad input")
        lib.replay_input(out, playback, mem(inp, pad))
        current = out.raw[:8]
        eq(mem(tick, ctrl), current, "read_playback C replay")
        counts["accelerated"] += int(current[2] != 0)
        if current[3] and skip < 0:
            skip = t
        select = only(group, "battle_tick", 0xDC)
        jump = only(group, "battle_tick", 0xF8)
        commit = only(group, "battle_tick", 0x438)
        op = val(select)
        eq(scalar(select, cursor_key), cursor, "world cursor")
        next_cursor = scalar(commit, cursor_key)
        if next_cursor >= 60 or (
            next_cursor not in (cursor, cursor + 1)
            and not (next_cursor == 0 and op in (10, 41))
        ):
            raise ValueError("unexpected world cursor update")
        label, destination = graph[op]
        handler = part(group, destination)
        eq(
            (val(jump), arg(handler), field(handler, "ra")),
            (label, world, label + 8),
            "world command",
        )
        world_ops[op] += 1
        pair = [
            e
            for e in group
            if at(e) in (pc["tick_scene"] + 0x34, pc["tick_scene"] + 0x54)
        ]
        eq(len(pair), 4, "two layers")
        for layer in range(2):
            command_row, branch = pair[2 * layer : 2 * layer + 2]
            index = val(command_row)
            scene_ops[index] += 1
            eq(
                (arg(command_row), val(branch)),
                (world + 14976 + 4448 * layer, scene[index][0]),
                "scene command",
            )
        draw = only(group, "tick_fade")
        drawn = only(group, "tick_fade", 0xE0)
        ordered = [
            start,
            inp,
            tick,
            select,
            jump,
            handler,
            commit,
            *pair,
            draw,
            drawn,
            before,
            post,
            done,
            end,
        ]
        if any(a["cycle"] >= b["cycle"] for a, b in zip(ordered, ordered[1:])):
            raise ValueError("world event order")
        eq(arg(draw), fade, "world mask")
        eq(mem(draw, ctrl)[2:], current[2:], "playback controls through mask draw")
        fades = [e for e in group if at(e) == pc["tween_opacity"]]
        for e in fades:
            eq(arg(e), fade, "transition target")
            if field(e, "ra") == pc["fade_command"] + 0xC4:
                eq(
                    (destination, field(e, "a1")),
                    (pc["fade_command"], 15),
                    "script mask",
                )
                eq(clock(e), fade_clock, "prior script mask")
                if not handler["cycle"] < e["cycle"] < commit["cycle"]:
                    raise ValueError("mask order")
                lib.replay_tween(out, int(not masks), int(bool(masks)), 15)
                fade_clock = out.raw
                masks.append(t)
        eq(clock(draw), fade_clock, "mask continuity")
        alpha = lib.replay_fade(out, fade_clock, mem(draw, ctrl))
        queued = [e for e in group if at(e) == pc["tick_fade"] + 0x80]
        eq(len(queued), int(alpha >= 0), "mask submission count")
        if queued:
            e = queued[0]
            if not draw["cycle"] < e["cycle"] < drawn["cycle"]:
                raise ValueError("draw order")
            eq(
                (arg(e), field(e, "a1"), scalar(e, memory(fade + 247, 1))),
                (pc["renderer"], fade + 32, alpha),
                "queued mask alpha",
            )
            last_draw = t
            submitted += 1
        if fade_clock[0]:
            step = only(group, "step_fade")
            stepped = only(group, "step_fade", 0x38)
            eq(
                (arg(step), clock(step), mem(step, ctrl)),
                (fade, fade_clock, mem(draw, ctrl)),
                "step_fade input",
            )
            eq(clock(stepped), out.raw, "step_fade result")
            counts["steps"] += 1
        fade_clock = out.raw
        eq(clock(drawn), fade_clock, "tick_fade result")
        eq(clock(before), fade_clock, "decision clock")
        control = bytearray(mem(before, ctrl))
        eq(bytes(control), mem(draw, ctrl), "decision flags")
        forced = scalar(before, memory(pc["force_end"], 4))
        result = 0
        requested = False
        if forced:
            result = 1
        elif control[3]:
            if control[4]:
                if control[1]:
                    busy += 1
                else:
                    result = control[3]
            else:
                control[4] = 1
                source, target, duration, elapsed = struct.unpack_from(
                    "<ffHH", fade_clock, 13
                )
                if source + (target - source) * elapsed / duration < 1:
                    requested = True
                    lib.replay_tween(out, 0, 1, 1)
                    fade_clock = out.raw
                    counts["exit_fades"] += 1
        new = [e for e in fades if field(e, "ra") != pc["fade_command"] + 0xC4]
        eq(len(new), int(requested), "exit tween count")
        if new:
            e = new[0]
            eq(
                (field(e, "ra"), field(e, "a1"), clock(e)),
                (pc["battle_tick"] + 0x800, 1, clock(before)),
                "exit tween",
            )
            if not before["cycle"] < e["cycle"] < post["cycle"]:
                raise ValueError("exit tween order")
        playback = bytes(control)
        eq((mem(post, ctrl), clock(post)), (playback, fade_clock), "world exit state")
        eq((field(post, "s2"), result), (int(final), int(final)), "world exit status")
        # The clock is sampled after the decision. Alpha is the submission
        # earlier in this same update. Keep both even if no mask was queued.
        duration, elapsed = struct.unpack_from("<HH", fade_clock, 21)
        point = [
            op,
            cursor,
            val(pair[0]),
            val(pair[2]),
            playback[1],
            playback[3],
            elapsed,
            duration,
            alpha,
        ]
        if timeline and point == timeline[-1][1:]:
            timeline[-1][0] += 1
        else:
            timeline.append([1, *point])
        locks.append(str(playback[6]))
        cursor = next_cursor

    tear = only(rows, "destroy_world")
    closed = only(rows, "close_animation")
    eq(
        (arg(tear), arg(closed), mem(tear, ctrl)),
        (world, pc["renderer"], playback),
        "cleanup objects",
    )
    if (
        not post["cycle"]
        < tear["cycle"]
        < closed["cycle"]
        < done["cycle"]
        < restore["cycle"]
    ):
        raise ValueError("cleanup order")
    eq(len(observed[pc["step_fade"]]), counts["steps"], "step count")
    eq(len(observed[pc["step_fade"] + 0x38]), counts["steps"], "step return count")
    eq(len(observed[pc["tick_fade"] + 0x80]), submitted, "total mask submissions")
    # In phase zero the nonzero load status passes through unmodified.
    relayed = 0
    pending = None
    polls = 0
    for e in rows:
        if at(e) == pc["portrait_status"] + 0x38:
            eq(pending, None, "unconsumed load status")
            pending = val(e)
        elif at(e) == pc["portrait_status"] + 0x290:
            if pending:
                eq(val(e), pending, "portrait load status")
                relayed += 1
            elif val(e) not in (0, 1):
                raise ValueError("portrait state")
            polls += 1
            pending = None
    eq(pending, None, "trailing load status")
    if command:
        eq(first_key, command[0] + 1, "pad event")
    eq(
        skip,
        first_key
        if case in ("early", "opening", "waiting", "adjacent", "cross")
        else -1,
        "accepted skip",
    )
    eq(counts["accelerated"], 240 if case == "circle" else 0, "speed interval")
    if case == "waiting" and not busy:
        raise ValueError("waiting window missed")
    eq(
        len(masks),
        2 if case in ("normal", "circle", "closing") else int(case != "early"),
        "script tween count",
    )
    eq(
        counts["exit_fades"],
        int(case in ("opening", "waiting", "adjacent", "cross")),
        "exit ramp",
    )
    return dict(
        edition=key,
        case=case,
        stage="stg_012.bin",
        opened=frame(opened),
        prepare=frame(entry),
        first=frame(drives[1]),
        key=first_key,
        accepted=skip,
        closed=frame(end),
        map=frame(rows[-1]),
        ticks=len(drives) - 1,
        commands=len(world_ops),
        scenes=sum(scene_ops.values()),
        scene_ops=len(scene_ops),
        steps=counts["steps"],
        speed=counts["accelerated"],
        busy=busy,
        exit_fade=counts["exit_fades"],
        lock=playback[6],
        elapsed=int.from_bytes(fade_clock[-2:], "little"),
        duration=int.from_bytes(fade_clock[-4:-2], "little"),
        draws=submitted,
        last_draw=last_draw,
        alpha=alpha,
        timeline=json.dumps(timeline, separators=(",", ":")),
        locks="".join(locks),
        portraits=len(observed[pc["begin_portraits"]]),
        polls=polls,
        relayed=relayed,
        checked=meta["checked"],
        joined=meta["joined"],
        seed=meta["seed"],
        trace=meta["trace"],
    )


def replay(root, seed_root, args):
    results = []
    with tempfile.TemporaryDirectory() as temp:
        oracles = [adapter(temp, level) for level in ("-O0", "-O2")]
        for key in z.EDITIONS:
            _, text = z.reference(
                SimpleNamespace(iso_dir=args.iso_dir, elf_dir=None), key
            )
            image = (args.build / key / "joined.elf").read_bytes()
            ranges = match.joined_ranges(image, text, *z.specs(key))
            seed = seed_root / key / "ready.p2s"
            seed_sha = digest(seed.read_bytes())
            for case in ROUTES:
                meta, rows = load(root, key, case)
                eq((meta["edition"], meta["case"]), (key, case), "record ID")
                eq(meta["reference"], z.EDITIONS[key].sha256, "disc")
                eq(meta["joined"], digest(image), "joint build")
                eq(meta["seed"], seed_sha, "original seed")
                eq(meta["checked"], sum(map(len, ranges.values())), "code check")
                a, b = [check_rows(key, case, rows, meta, text, lib) for lib in oracles]
                eq(a, b, "host optimization")
                results.append(a)
                print(
                    key, case, a["ticks"], a["closed"], a["map"], a["alpha"], flush=True
                )
    return results


def check(args):
    results = replay(args.root, args.seed or args.root, args)
    if args.repeat:
        repeated = replay(args.repeat, args.repeat, args)
        eq(len(repeated), len(results), "number of independent replays")
        for r, other in zip(results, repeated):
            for k in ("seed", "trace"):
                r["repeat_" + k] = other.pop(k)
            if any(r[k] != v for k, v in other.items()):
                raise ValueError(f"different replay for {r['edition']} {r['case']}")
    write(args.out, results)
    print("battle calls", sum(r["ticks"] for r in results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("build", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--seed", type=Path)
    parser.add_argument(
        "--repeat", type=Path, help="Independent cold capture with its own seeds"
    )
    parser.add_argument("--iso-dir", type=Path, default=ISO)
    check(parser.parse_args())
