"""Trace the SP entry path, mode-dependent hints and a JP normal battle."""

import argparse
import csv
import json
from pathlib import Path

from capture_menu import (
    Armsx2Session,
    CARD,
    JP,
    MATCHING,
    image,
    ensure_viewer,
    FLAGS,
    menu_symbols,
)
from check_menu import code_check, eq, field, joined_ranges, mem, rows

ENTER, INIT, READY = 0x431BC0, 0x414D30, 0x431C78
START, END, DISPATCH = 0x440720, 0x143BA8, 0x432048
MODE, HINT = 0x430740, 0x371840
SCENE, STACK, HINTS = "@5a2bb8:4", "@763710:10", "@761e48:9"


def write(path, data):
    with path.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=list(data[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)


def read_trace(vm, path):
    reply = vm.cmd("tracedump " + str(path)).lines[-1]
    if not reply.endswith("(0 dropped)"):
        raise ValueError(reply)
    with path.open() as f:
        return [json.loads(line) for line in f]


def mode_control(vm, out, normal, readback):
    label = "normal" if normal else "simple"
    vm.cmd("untrace")
    vm.cmd("load " + str(out / "mode.p2s"))
    for pc in [ENTER, INIT, READY, DISPATCH, MODE, HINT, 0x4322F0, 0x430CE0]:
        vm.cmd(f"trace {pc:x} {FLAGS} {STACK} {HINTS} {SCENE}")
    readback()
    if not normal:
        vm.press("down")
        vm.run(55)
    for key, wait in [("circle", 180), ("cross", 55), ("circle", 132)]:
        vm.press(key)
        vm.run(wait)
    if normal:
        ensure_viewer(vm)
        vm.cmd("state " + str(out / "pre.p2s"))
    for key in ("down", "down", "down", "circle"):
        vm.press(key)
        vm.run(64 if key == "circle" else 24)
    vm.shot(label)
    trace = read_trace(vm, out / (label + ".jsonl"))
    hits = [row for row in trace if field(row, "pc") in (ENTER, INIT, READY)]
    eq([field(r, "pc") for r in hits], [ENTER, INIT, READY], "entry order")
    enter, init, ready = hits
    eq([field(r, "ra") for r in hits], [0x447CDC, 0x431C3C, 0x447CDC], "caller")
    eq(field(enter, "a0"), int(normal), "mode argument")
    flags, stack = mem(ready, FLAGS), mem(ready, STACK)
    eq(
        (flags[0], flags[12], flags[16]),
        (int(normal), 65 - int(normal), 1),
        "mode, hint, fade",
    )
    eq((stack[1:3], stack[9]), (b"\x00\x02", 1), "initial stack")
    dispatch = [r for r in trace if field(r, "pc") == DISPATCH]
    eq({field(r, "s0") for r in dispatch}, {0, 2, 11}, "panel selection")
    frames = [r for r in trace if field(r, "pc") == MODE]
    eq(len(frames), 68, "action mode ticks")
    eq(
        [r["frame"] for r in frames],
        [r["frame"] for r in dispatch if field(r, "v0") == MODE],
        "indirect dispatch",
    )
    observed = [
        (r["frame"], field(r, "a0"), field(r, "ra"))
        for r in trace
        if field(r, "pc") == HINT
    ]
    expected = (
        []
        if normal
        else [
            (r["frame"], n, ra)
            for r in frames[1:]
            for n, ra in ((4, 0x4315A0), (7, 0x4315A8))
        ]
    )
    eq(observed, expected, "mode-only hint calls")
    for i, row in enumerate(frames):
        visibility = mem(row, HINTS)
        eq(
            (visibility[4], visibility[7]),
            (1, 1) if normal or i == 0 else (0, 0),
            "hint visibility at dispatch",
        )
    return dict(
        mode=label,
        argument=field(enter, "a0"),
        inputInit=init["frame"] - enter["frame"],
        ready=ready["frame"] - enter["frame"],
        scene=int.from_bytes(mem(ready, SCENE), "little"),
        flag=flags[0],
        hint=flags[12],
        phase=flags[16],
        stack="0 2",
        ticks=len(frames),
        hint4=len(observed) // 2,
        hint7=len(observed) // 2,
    )


def playback(vm, out, layout, readback):
    vm.cmd("untrace")
    vm.cmd("load " + str(out / "pre.p2s"))
    ensure_viewer(vm)
    readback()
    # Observe the RE1-A routines excluded from the large per-menu-frame traces.
    menu = menu_symbols()
    battle = {
        int(r["address"], 0): r["symbol"]
        for r in layout
        if int(r["address"], 0) not in menu
    }
    marks = {
        START: "launch_viewer_battle",
        END: "battle_end",
        DISPATCH: "dispatch_after_return",
    }
    for pc in (*battle, *marks):
        vm.cmd(f"trace {pc:x} {SCENE}")
    first = {}
    t0 = vm.frame
    vm.press("start")
    for _ in range(300):
        vm.run(60)
        for row in read_trace(vm, out / "part"):
            pc = field(row, "pc")
            if pc in first:
                continue
            if pc == DISPATCH and (END not in first or field(row, "s0") != 0):
                continue
            first[pc] = row
            vm.cmd(f"untrace {pc:x}")
        if DISPATCH in first and vm.read_ram(0x4CB4A4, 1) == b"\x00":
            break
    ensure_viewer(vm)
    vm.shot("return")
    eq([pc for pc in first if pc in marks], list(marks), "round trip")
    eq(field(first[DISPATCH], "v0"), 0x42EB20, "dispatch to settings")
    eq(len(battle), 17, "RE1-A subset")
    eq(set(battle) - set(first), set(), "unseen battle entries")
    (out / "first.json").write_text(json.dumps(first, indent=2) + "\n")
    data = []
    for pc, r in first.items():
        scene = int.from_bytes(mem(r, SCENE), "little")
        if pc in battle and scene not in (57, 58):
            raise ValueError(f"battle entry in scene {scene}")
        data.append(
            dict(
                address=hex(pc),
                symbol=(battle | marks)[pc],
                frame=r["frame"] - t0,
                scene=scene,
                ra=hex(field(r, "ra")),
            )
        )
    return data


def run(out, joined):
    disc = image("jp")
    layout = rows(MATCHING / "layout.tsv")
    ranges = joined_ranges(
        joined.read_bytes(), disc, layout, rows(MATCHING / "tables.tsv")
    )
    out.mkdir(parents=True, exist_ok=False)
    with Armsx2Session(JP, CARD, out, renderer="sw", command_timeout=180) as vm:

        def check():
            eq(
                code_check(vm.read_ram(0x100000, len(disc)), disc, ranges),
                [],
                "JP readback",
            )

        vm.run(1800)
        for key, delay in [
            ("start", 150),
            ("right", 55),
            ("down", 55),
            ("circle", 150),
        ]:
            vm.press(key)
            vm.run(delay)
        vm.cmd("state " + str(out / "mode.p2s"))
        results = [mode_control(vm, out, normal, check) for normal in (True, False)]
        write(out / "modes.csv", results)
        print(results, flush=True)
        battle = playback(vm, out, layout, check)
        write(out / "entries.csv", battle)
        print("17/17 battle entries", battle[-1])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("joined", type=Path)
    args = p.parse_args()
    run(args.out.resolve(), args.joined)
