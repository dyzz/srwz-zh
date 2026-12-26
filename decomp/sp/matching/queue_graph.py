"""Recover the script queue and both constant arguments at every battle enqueue.

This is a small data-flow analysis for the callers of queue_op, not a general
EE decoder. Locations in the result are instruction addresses, never a guess
at runtime order. A register fact survives a join only if all paths agree.
"""

from collections import deque
from math import isfinite
import re
from struct import unpack_from

from core_graph import BASE, signed, word

QUEUE = 0x2F2280
# Program offsets from Battle, SceneLayer, and Battle + the indexed layer.
SCRIPTS = {224: "world", 24: "scene", 14976 + 24: "scene"}
POSITION_BASE = 0x487AA0


def position_writes(text):
    """Check the two consecutive staging stores and the relay projection."""
    if len(text) < 0x30C400 - BASE:
        raise ValueError("short position code")
    upper, load = word(text, 0x30B66C), word(text, 0x30B698)
    if (
        upper >> 16 != 0x3C01
        or load >> 16 != 0xC426
        or ((upper & 65535) << 16) + signed(load) != POSITION_BASE
        or unpack_from("<4I", text, 0x30B740 - BASE)
        != (0xC4A40510, 0x46032102, 0xE4A403E0, 0xE4A603E0)
        or unpack_from("<4I", text, 0x30C3F0 - BASE)
        != (0xC4C00270, 0x46020001, 0x46010003, 0xE4C002F0)
    ):
        raise ValueError("unexpected actor position writes")


def position_rows(text):
    """Twelve consecutive XYZS records, without inferring an index limit."""
    if len(text) < POSITION_BASE + 12 * 16 - BASE:
        raise ValueError("short position data")
    for index in range(12):
        pc = POSITION_BASE + 16 * index
        fields = unpack_from("<4f", text, pc - BASE)
        if not all(map(isfinite, fields)) or fields[-1] <= 0:
            raise ValueError(f"invalid position row at {pc:#x}")
        yield dict(
            index=index, address=hex(pc), **dict(zip(("x", "y", "z", "scale"), fields))
        )


def transfer(regs, w, pc):
    """Track li, move, and the final addiu displacement producing a pointer."""
    op, rs, rt, rd = w >> 26, w >> 21 & 31, w >> 16 & 31, w >> 11 & 31
    fact = None
    if op == 0 or op == 0x1C:
        if op == 0 and w & 63 in (0x21, 0x2D) and not rt:
            fact = regs[rs] if rs else ("imm", 0, pc)
        elif not (
            (op == 0 and w & 63 in (0, 10, 24, 33, 35, 38, 43, 45, 60, 63))
            or (op == 0x1C and w & 63 == 24)
        ):
            raise ValueError(f"unexpected register operation at {pc:#x}")
    elif op in (9, 10, 11, 12, 13, 14, 15, 25, 30, 32, 33, 35, 36, 37, 55):
        rd = rt
        if op == 9:
            fact = ("offset" if rs else "imm", signed(w), pc)
    elif op in (31, 40, 41, 43, 49, 57, 63) or (op == 17 and rs in (4, 16)):
        return regs  # stores, lwc1, mtc1 and single-precision math
    else:
        raise ValueError(f"unknown instruction at {pc:#x}")
    if rd:
        regs = regs.copy()
        regs[rd] = fact
    return regs


def arguments(text, start, size, sites, *, target=QUEUE):
    """Propagate to a fixed point, including loop backedges and delay slots."""
    if (
        start < BASE
        or size <= 0
        or (start | size) & 3
        or start + size > BASE + len(text)
    ):
        raise ValueError("invalid queue caller extent")
    end = start + size
    pending = deque([start])
    states = {start: [None] * 32}
    results = {}

    def send(pc, regs):
        if pc < start or pc >= end:
            raise ValueError(f"branch outside queue caller {start:#x}")
        if pc in states:
            old = states[pc]
            regs = [a if a == b else None for a, b in zip(old, regs)]
            if regs == old:
                return
        states[pc] = regs
        pending.append(pc)

    while pending:
        pc = pending.popleft()
        regs = states[pc]
        w = word(text, pc)
        op = w >> 26
        jump = w == 0x03E00008
        branch = (
            op in (4, 5, 6) or (op == 1 and w >> 16 & 31 in (0, 1)) or w >> 16 == 0x4500
        )
        if jump or branch or op == 3:
            if pc + 4 >= end:
                raise ValueError("missing delay slot")
            regs = transfer(regs, word(text, pc + 4), pc + 4)
            if jump:
                continue
            if branch:
                send(pc + 4 + 4 * signed(w), regs)
                if w >> 16 == 0x1000:  # b
                    continue
            else:
                if w == (3 << 26) | (target >> 2):
                    results[pc] = regs[4:7]
                # Only s0..s7, gp, sp and fp survive an arbitrary callee.
                regs = [
                    r if 16 <= j <= 23 or 28 <= j <= 30 else None
                    for j, r in enumerate(regs)
                ]
            send(pc + 8, regs)
        else:
            send(pc + 4, transfer(regs, w, pc))
    if set(results) != set(sites):
        raise ValueError(f"queue call graph mismatch at {start:#x}")
    for site, facts in sorted(results.items()):
        if any(f is None for f in facts) or [f[0] for f in facts] != [
            "offset",
            "imm",
            "imm",
        ]:
            raise ValueError(f"ambiguous queue argument at {site:#x}")
        (_, offset, base_pc), (_, code, op_pc), (_, count, size_pc) = facts
        queue = SCRIPTS.get(offset)
        if (
            not queue
            or count not in (0, 8)
            or (queue == "world" and (code == 4 or not 0 <= code <= 50))
            or (queue == "scene" and not 0 <= code < 34)
        ):
            raise ValueError(f"unexpected queue argument at {site:#x}")
        yield dict(
            owner=hex(start),
            site=hex(site),
            queue=queue,
            code=code,
            bytes=count,
            pointer=hex(base_pc),
            displacement=offset,
            code_pc=hex(op_pc),
            size_pc=hex(size_pc),
        )


def enqueues(text, entries, calls, *, target=QUEUE):
    sizes = {int(row["address"], 0): int(row["size"]) for row in entries}
    callers = {}
    for row in calls:
        if int(row["target"], 0) == target:
            if row["op"] != "jal":
                raise ValueError("unexpected queue tail call")
            callers.setdefault(int(row["owner"], 0), []).append(int(row["site"], 0))
    if not callers:
        raise ValueError("empty queue call graph")
    for start, sites in sorted(callers.items()):
        yield from arguments(text, start, sizes[start], sites, target=target)


def source_requests(src, marker, *, mainline=False):
    """Count the literal queue calls in one edition of a shared source body."""
    if src.count(marker) != 1:
        raise ValueError("missing queue source " + marker)
    body = re.split(r"/\* [0-9A-F]{8} \*/", src.split(marker)[1], maxsplit=1)[0]
    body = re.sub(r"/\*.*?\*/|//[^\n]*", "", body, flags=re.S)
    # These bodies only use #ifdef/#ifndef SRWZ_MAINLINE. Fail closed on
    # other conditions rather than counting both sides of a future branch.
    active = [True]
    selected = []
    for line in body.splitlines():
        directive = line.strip()
        if directive in ("#ifdef SRWZ_MAINLINE", "#ifndef SRWZ_MAINLINE"):
            active.append(mainline == directive.startswith("#ifdef"))
        elif directive == "#else" and len(active) > 1:
            active[-1] = not active[-1]
        elif directive == "#endif" and len(active) > 1:
            active.pop()
        elif directive.startswith("#"):
            raise ValueError("unknown queue directive " + directive)
        elif all(active):
            selected.append(line)
    if len(active) != 1:
        raise ValueError("unterminated queue guard")
    body = "\n".join(selected)
    world = set(re.findall(r"(\w+)\s*=\s*&b->script\s*;", body))
    calls = re.findall(r"queue_op\(\s*([^,]+?)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", body)
    if len(calls) != body.count("queue_op("):
        raise ValueError("nonliteral enqueue in " + marker)
    for arg, code, size in calls:
        kind = "world" if arg in world or arg == "&b->script" else "scene"
        yield kind, int(code), int(size)
