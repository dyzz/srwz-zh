"""Replay checked JP/v4 EE traces against the world switch and observed state changes."""

import argparse
import gzip
import hashlib
import json
import struct
from collections import Counter
from pathlib import Path

from capture_world import (
    CURSOR,
    FADE,
    LAYER,
    MASK,
    MIST,
    NEXT,
    PLAY,
    STATE,
    WORLD,
    V4_STATES,
    code_check,
    eq,
    field,
    image,
    joined_ranges,
    specs,
    stages,
)
from check_setup import mem
from entry_control import write
from match import BATTLE, rows as ledger

MIST_CLOCK = f"@{MIST + 360:x}:6"
MIST_STATE = f"@{MIST + 16:x}:1"


def byte(row, name):
    (value,) = mem(row, name)
    return value


def verify_actor(before, after, restore, info, scale, height):
    """t7 points 48 bytes before the actor. The first pose is already copied."""
    base = field(before, "t7")
    eq(field(after, "t7"), base, "actor pointer")
    attack = mem(before, "s0:8")
    side = int.from_bytes(attack[4:8], "little")
    hit = mem(before, "a1:32")
    slot = int.from_bytes(hit[:4], "little", signed=True)
    if not 0 <= slot < 4 or side not in (0, 1):
        raise ValueError("unexpected target")
    eq(base, WORLD + 1040 + (side ^ 1) * 5312 + slot * 1296, "opposing actor")
    eq(restore, int(not hit[28] and info == 0), "target flags")
    if not hit[28] and info is None:
        raise ValueError("missing target flag read")
    buf = bytearray(mem(before, "t7:1344"))
    eq(buf[64], 7, "actor state")
    eq(buf[720:912], buf[1104:1296], "192-byte pose reset")

    def f(i):
        return struct.unpack_from("<f", buf, i)[0]

    if restore:
        sign = 1 if side else -1
        sx, x, y = scale * sign, f(1296) * sign, height
    else:
        sx = -1 if f(592) < 0 else 1
        x, y = (f(672) - 2048) / 2, f(676) - 2048
    struct.pack_into("<ff", buf, 784, sx, 1)
    struct.pack_into("<ff", buf, 800, x, y)
    eq(mem(after, "t7:1344"), bytes(buf), "actor restore")


def check_rows(rows, meta, table, scale, height):
    counts, hits = Counter(), Counter()
    by_pc = {pc: op for op, (_, pc) in table.items()}
    case = meta["case"]
    start = meta["start"]
    op = expected = timer = mist = tween = actor = handoff = pad = None
    entered = advance = done = launched = returned = False
    index = final = forced = restore = info = None
    result = None
    key_frame = first_exit = end = -1
    for r in rows:
        pc = field(r, "pc")
        frame = r["frame"] - start
        val = field(r, "v0")
        if returned:
            raise ValueError("trailing entries")
        if pc == 0x440720:
            eq(launched, False, "duplicate launch")
            launched = True
        elif pc == 0x30E88C:
            eq((launched, done, op), (True, False, None), "tick start")
            op = val
            if op not in table:
                raise ValueError(f"unknown stage {op}")
            index = byte(r, CURSOR)
            entered = advance = False
            expected = "label"
        elif pc == 0x30E8A8:
            eq(expected, "label", "jump order")
            eq(val, table[op][0], "jump label")
            expected = "entry"
        elif pc in by_pc:
            eq(expected, "entry", "stage order")
            eq(pc, table[op][1], "stage entry")
            eq(field(r, "a0"), WORLD, "world pointer")
            eq(field(r, "ra"), table[op][0] + 8, "handler return address")
            entered = True
            expected = "commit"
            hits[op] += 1
        elif pc == 0x30EBE8:
            eq(expected, "commit", "commit order")
            eq(field(r, "ra"), table[op][0] + 8, "stage came back")
            if op in (17, 46):
                eq(byte(r, CURSOR), (index + int(advance)) & 255, "stage cursor")
                counts[f"advance{op}"] += int(advance)
            expected = "exit"
        elif pc in (0x30B978, 0x30C428):
            eq(
                (op, entered, advance),
                (17 if pc == 0x30B978 else 46, True, False),
                "advance path",
            )
            advance = True
            if handoff is not None:
                eq(byte(r, NEXT), (handoff + 1) & 255, "second layer cursor")
                eq(byte(r, LAYER), 0, "reset first layer")
                counts["handoffs"] += 1
                handoff = None
        elif pc == 0x30C1C4:
            eq(op, 46, "relay stage")
            eq(handoff, None, "pending relay")
            handoff = byte(r, NEXT)
        elif pc in (0x30C190, 0x30B91C):
            eq(op, 46 if pc == 0x30C190 else 17, "layer gate")
            if field(r, "a1") != 31:
                counts["blocked"] += 1
        elif pc == 0x30C35C:
            eq((op, actor), (46, None), "pose entry")
            actor = r
            info = restore = None
        elif pc == 0x30C378:
            info = field(r, "t3")
        elif pc == 0x30C380:
            restore = field(r, "t3")
        elif pc == 0x30C410 and actor is not None:
            verify_actor(actor, r, restore, info, scale, height)
            counts["offscreen" if restore else "currentPose"] += 1
            actor = None
        elif pc == 0x301760:
            eq(tween, None, "nested tween")
            eq(field(r, "a0"), MASK, "mask address")
            tween = field(r, "ra"), field(r, "a1")
        elif pc in (0x308644, 0x30EFB0):
            if pc == 0x308644:
                a, b, length, _ = mem(r, "s0:4")
                lo, hi = a / 128, b / 128
            elif tween is not None:
                lo, hi, length = 0.0, 1.0, 15
                counts["exitFades"] += 1
            else:
                continue
            eq(tween, (pc, length), "tween caller and duration")
            eq(byte(r, STATE), 1, "fade active")
            eq(
                mem(r, FADE),
                struct.pack("<5fHH", 0, 0, 0, lo, hi, length, 0),
                "fade endpoints",
            )
            tween = None
            counts["tweens"] += 1
        elif pc == 0x301890:
            eq(timer, None, "nested fade")
            eq(byte(r, STATE), 1, "fade state")
            timer = r
        elif pc == 0x3018C8:
            prev = bytearray(mem(timer, FADE))
            duration, time = struct.unpack_from("<HH", prev, 20)
            hold = bool(mem(timer, PLAY)[7])
            time = (time + int(not hold)) & 65535
            struct.pack_into("<H", prev, 22, time)
            eq(mem(r, FADE), bytes(prev), "mask elapsed")
            eq(byte(r, STATE), int(time != duration), "fade stop")
            counts["heldMask" if hold else "steppedMask"] += 1
            timer = None
        elif pc == 0x301C40:
            eq(mist, None, "nested mist")
            mist = r
        elif pc == 0x301CC8:
            duration, time, direction, sign = struct.unpack(
                "<HHbb", mem(mist, MIST_CLOCK)
            )
            hold = bool(mem(mist, PLAY)[7])
            if not hold:
                time = (time + (1 if direction == 1 else -1)) & 65535
            eq(
                mem(r, MIST_CLOCK),
                struct.pack("<HHbb", duration, time, direction, sign),
                "mist elapsed",
            )
            eq(
                byte(r, MIST_STATE),
                int(time != (duration if direction == 1 else 0)),
                "mist stop",
            )
            counts["heldMist" if hold else "steppedMist"] += 1
            mist = None
        elif pc == 0x2FD840:
            eq(pad, None, "nested input")
            pad = r
        elif pc == 0x2FD878:
            p = bytearray(mem(pad, "@75a900:10"))
            held, down = struct.unpack("<HH", mem(pad, "@62514c:4"))
            if down:
                buttons = {"jp-cross": 0x40, "jp-circle": 0x20, "jp-start": 0x800}
                eq(down, buttons.get(case, 0), "requested button")
                eq(key_frame, -1, "single pressed edge")
                key_frame = frame
            if case == "jp-circle":
                eq(held, 0x20 if 1681 <= frame <= 1860 else 0, "circle interval")
                counts["heldCircle"] += bool(held)
            p[6] = (p[6] + 1) & 255
            p[7] = p[6] & 1
            p[3] = 0
            if p[8]:
                if down & (0x800 if p[9] else 0x40):
                    p[4] = 2
            else:
                if down & 0x40 and not p[1]:
                    p[4] = 1
                if held & 0x20:
                    p[3], p[7] = 1, 0
            eq(mem(r, "@75a900:10"), bytes(p), "playback input")
            counts["input"] += 1
            pad = None
        elif pc == 0x30EF20:
            eq(expected, "exit", "exit order")
            status = bytearray(mem(r, PLAY))
            forced = int.from_bytes(mem(r, "@75e740:4"), "little")
            result = 0
            if forced:
                result = 1
            elif status[4]:
                if not status[5]:
                    first_exit = frame
                    status[5] = 1
                elif not status[2]:
                    result = status[4]
            final = bytes(status)
            expected = "return"
        elif pc == 0x30EFC8:
            eq(expected, "return", "result order")
            eq(mem(r, PLAY), final, "exit flags")
            eq(val, result, "battle_tick result")
            if result:
                counts["terminal"] += 1
            op = expected = None
        elif pc == 0x143BA8:
            eq((done, counts["terminal"], result), (False, 1, 1), "battle completion")
            done = True
            end = frame
        elif pc == 0x432048 and done:
            eq(
                (field(r, "s0"), val, frame),
                (0, 0x42EB20, meta["returned"]),
                "returned to settings",
            )
            returned = True
    eq((launched, done, returned), (True, True, True), "round trip")
    eq(
        (expected, timer, mist, tween, actor, handoff, pad),
        (None,) * 7,
        "pending trace operations",
    )
    if case.startswith("jp-"):
        eq(key_frame, 1681, "key timing")
    if case == "jp-circle":
        eq(counts["heldCircle"], 180, "circle held")
    if case == "jp-cross":
        eq((first_exit, counts["exitFades"]), (key_frame, 1), "requested fade")
    else:
        eq((first_exit, counts["exitFades"]), (-1, 0), "unrequested fade")
    fields = "input advance17 advance46 blocked handoffs currentPose offscreen tweens exitFades steppedMask heldMask steppedMist heldMist".split()
    return dict(
        case=case,
        disc=meta["disc"],
        ticks=sum(hits.values()),
        stages=len(hits),
        **{k: counts[k] for k in fields},
        key=key_frame,
        exit=first_exit,
        end=end,
        returned=meta["returned"],
        seed=meta["seed"],
    ), hits


def records(path):
    with gzip.open(path / "trace.jsonl.gz", "rb") as f:
        yield from map(json.loads, f)


def specs_at(step=None):
    """An older trace binds exactly the ranges of its original joint link."""
    groups = specs(True)
    if not step:
        return groups
    history = [
        {r["symbol"]: r["first"] for r in ledger(BATTLE / name)}
        for name in ("milestones.tsv", "table-history.tsv")
    ]
    if step not in history[0].values():
        raise ValueError("unknown battle milestone: " + step)
    # A newly added layout row may still be waiting for its first joint build.
    # Only unlisted symbols from the frozen menu baseline predate RE1-C.
    result = []
    for group, dates, path in zip(groups, history, ("layout.tsv", "tables.tsv")):
        base = {r["symbol"] for r in ledger(BATTLE.parent / path)}
        result.append(
            [
                r
                for r in group
                if r["symbol"] in base
                or (r["symbol"] in dates and dates[r["symbol"]] <= step)
            ]
        )
    return tuple(result)


def check(root, joined, out, cases, through=None):
    disc = {d: image(d) for d in ("jp", "v4")}
    table = stages(disc["jp"])
    blob = joined.read_bytes()
    ranges = joined_ranges(blob, disc["jp"], *specs_at(through))
    metric = []
    totals = {}
    for case in cases:
        folder = root / case
        meta = json.loads((folder / "meta.json").read_text())
        kind = "jp" if case.startswith("jp") else "v4"
        eq((meta["disc"], meta["case"]), (kind, case), "capture id")
        eq(meta["checked"], sum(map(len, ranges.values())), "checked byte count")
        eq(meta["joined"], hashlib.sha256(blob).hexdigest(), "capture joint build")
        ref = disc[kind]
        eq(
            meta["differences"],
            [list(x) for x in code_check(ref, ref, ranges)],
            "disc differences",
        )
        scale, height = (
            struct.unpack_from("<f", ref, x - 0x100000)[0] for x in (0x487AAC, 0x487AA4)
        )
        data, counts = check_rows(records(folder), meta, table, scale, height)
        metric.append(data)
        totals[case] = counts
        print(
            case,
            data["ticks"],
            data["stages"],
            data["end"],
            data["returned"],
            flush=True,
        )
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        write(out / "world-routes.csv", metric)
        write(
            out / "world-stages.csv",
            [
                dict(
                    op=op,
                    label=hex(label),
                    entry=hex(entry),
                    **{k: v[op] for k, v in totals.items()},
                )
                for op, (label, entry) in table.items()
            ],
        )
        write(
            out / "world-variant.csv",
            [
                dict(address=a, jp=jp, v4=v4)
                for a, jp, v4 in code_check(disc["v4"], disc["v4"], ranges)
            ],
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("joined", type=Path)
    p.add_argument("--only", nargs="+")
    p.add_argument("--through", help="check an older joint ELF, e.g. RE1-C")
    args = p.parse_args()
    check(
        args.root,
        args.joined,
        None if args.only else args.root,
        args.only or ["jp", "jp-cross", "jp-start", *map(str, V4_STATES)],
        args.through,
    )
