"""Infer SP battle function extents and independently check their entry points."""

from collections import Counter
from hashlib import sha256
from math import isfinite
from struct import iter_unpack, unpack_from

from world_graph import BASE, stages

CORE = (0x2E8CF0, 0x30F180)
# SHA-256 of the entire interval, including the zeroes after the last delay slot.
CORE_SHA256 = "a0490c743fc7608b4cb7931430faf0ebf1cd2c14822ee3a650947f6f1387b145"
MAIN_END = 0x44FD30
SCENE_TABLE = 0x4B4260
ACTOR_TABLE = 0x4B4150
CHILD = 0x300800
CHILD_END = 0x30175C
VIEW_ROWS = 0x487830
VIEW_CORNERS = 0x4878D0
PHASE = 0x685840


def local_switch(text, addr, length, body, size):
    """Check a table of word-sized destinations inside one EE function."""
    if (
        length <= 0
        or addr & 3
        or length & 3
        or addr < BASE
        or addr + length > BASE + len(text)
    ):
        raise ValueError(f"switch extent at {addr:#x}")
    labels = unpack_from(f"<{length // 4}I", text, addr - BASE)
    for i, label in enumerate(labels):
        if label & 3 or not body <= label < body + size:
            raise ValueError(f"switch label {i} outside {body:#x}")
    return labels


def word(text, pc):
    return unpack_from("<I", text, pc - BASE)[0]


def child_routes(text, *, start=CHILD, end=CHILD_END, matrix=0x2F4C20):
    """Decode the sparse key-header type switch and the two matrix inputs.

    The fall-through path executes each branch delay slot. Several slots
    prepare the next comparison. The body length differs between Z and SP.
    """
    if not BASE <= start < end <= BASE + len(text):
        raise ValueError("short child dispatch")
    if (word(text, start + 40), word(text, start + 44)) != (0x8C8301E0, 0x90630001):
        raise ValueError("child type is not header[1]")
    targets = {}
    active = None
    for pc in (start + 4, *range(start + 48, start + 120, 4)):
        ins = word(text, pc)
        if ins >> 16 == 0x2402:  # li v0, type
            active = ins & 65535
        elif ins >> 16 in (0x1062, 0x1000):  # beq v1,v0 or unconditional b
            kind = active if ins >> 16 == 0x1062 else "default"
            target = pc + 4 + 4 * signed(ins)
            if (
                kind is None
                or kind in targets
                or target & 7
                or not start + 128 <= target < end
            ):
                raise ValueError(f"child type branch at {pc:#x}")
            targets[kind] = target
            active = None
        elif ins not in (0, 0x00A0882D):  # nop or move s1,a1
            raise ValueError(f"unexpected child dispatch at {pc:#x}")
    if (
        set(targets) != {128, 129, 1, 133, 130, 131, 132, "default"}
        or targets[128] != targets[129]
        or targets[130] != targets[131]
        or len(set(targets.values())) != 6
    ):
        raise ValueError("child aliases")
    # In each spatial path, byte +430 (= output +30) is shifted left
    # by 57 and right by 63 to test bit 6. The delay slot passes a1.
    combine = (3 << 26) | (matrix >> 2)
    labels = sorted(set(targets.values()))
    for label, stop in zip(labels, [*labels[1:], end]):
        hits = [pc for pc in range(label, stop, 4) if word(text, pc) == combine]
        if len(hits) != (0 if label == targets[133] else 2):
            raise ValueError(f"child matrix call count at {label:#x}")
        if hits:
            scene, parent = hits
            branch = word(text, scene - 16)
            if (
                unpack_from("<3I", text, scene - 28 - BASE)
                != (0x924201AE, 0x0002167C, 0x000217FE)
                or branch >> 16 != 0x1040
                or scene - 12 + 4 * signed(branch) != parent - 8
                or word(text, scene - 12)
                or word(text, scene - 8) != 0x8E220004
                or word(text, parent - 8) != 0x8E420004
                or any(word(text, pc - 4) != 0x26440020 for pc in hits)
                or word(text, scene + 4) != 0x24450420
                or word(text, parent + 4) != 0x24450020
            ):
                raise ValueError(f"child matrix selection at {scene:#x}")
        yield dict(
            types=",".join(sorted(str(k) for k, v in targets.items() if v == label)),
            scene=hex(hits[0]) if hits else "",
            parent=hex(hits[1]) if hits else "",
            entry=hex(label),
        )


def vector_counts(text, entries):
    """Count COP2, LQC2 and SQC2 words per function, including delay slots."""
    counts = {}
    for entry in entries:
        pc = int(entry["address"], 0)
        n = sum(
            word(text, addr) >> 26 in (0x12, 0x36, 0x3E)
            for addr in range(pc, pc + int(entry["size"]), 4)
        )
        if n:
            counts[hex(pc)] = n
    return counts


SPRITE = 0x2F5810
SPRITE_RETURN = 0x2FB980


def sprite_writers(text):
    """Recover six half/strip switches and actual vertex order on the EE.

    Each switch uses descending BEQs on the selector, with an unconditional
    default. The six mode names come from the C reconstruction. Recover
    branch labels, corner loads and VFTOI4 counts independently from text.
    """
    if len(text) < SPRITE_RETURN - BASE:
        raise ValueError("truncated sprite renderer")
    cases = []
    for pc in range(SPRITE, SPRITE_RETURN, 4):
        op = word(text, pc)
        if op >> 16 in (0x10A4, 0x1085):  # beq a1,a0 or beq a0,a1
            cases.append(pc)

    def target(pc, head):
        value = word(text, pc)
        if value >> 16 != head or word(text, pc + 4):
            raise ValueError(f"sprite switch / delay at {pc:#x}")
        addr = pc + 4 + signed(value) * 4
        if not pc < addr < SPRITE_RETURN:
            raise ValueError(f"sprite writer outside draw at {pc:#x}")
        return addr

    if len(cases) != 13:
        raise ValueError("sprite selector branch count")
    for group, axis in enumerate(("x", "y", "-", "x", "y", "-")):
        size = 3 if group == 5 else 2
        first = cases[2 * group]
        labels = {}
        for i in range(size):
            pc = first + 12 * i
            prefix = 0x24050000 if size == 3 else 0x24040000
            at = pc - (12 if i == 0 and size == 2 else 4)
            if word(text, at) != prefix + size - i:
                raise ValueError(f"sprite selector literal at {at:#x}")
            labels[size - i] = target(pc, 0x1085 if size == 3 else 0x10A4)
        labels[0] = target(first + size * 12 - 4, 0x1000)
        if sorted(labels, key=labels.get) != list(range(1, size + 1)) + [0]:
            raise ValueError("sprite selector order")
        for kind, start in sorted(labels.items(), key=lambda p: p[1]):
            corners, vu = [], []
            for pc in range(start, SPRITE_RETURN, 4):
                w = word(text, pc)
                # LWC1 X or LQ of a full vector. The four transformed
                # vertices start at sp+384, with a 16-byte stride.
                if w >> 26 in (0x31, 0x1E) and (w >> 21) & 31 == 29:
                    offset = (w & 65535) - 384
                    if 0 <= offset < 64 and not offset % 16:
                        corners.append(offset // 16)
                if w >> 26 in (0x12, 0x36, 0x3E):
                    vu.append(w)
                if w >> 16 == 0x1000 and pc + 4 + signed(w) * 4 == SPRITE_RETURN:
                    break
            else:
                if group != 5 or kind != 0:
                    raise ValueError("missing sprite return")
            order = [0, 2, 1, 3] if axis == "x" else [0, 1, 2, 3]
            expected = [order, order[:3], order[1:], [0, 3]][kind]
            if corners != expected:
                raise ValueError(f"sprite corner order at {start:#x}")
            conversions = (
                len(corners)
                if (group == 0 and kind == 0) or (group == 5 and kind in (0, 3))
                else 0
            )
            if [x & 0xFC1FFFFF if x >> 26 != 0x12 else x for x in vu] != [
                0xD8040000,
                0x4BE5217D,
                0xF8050000,
            ] * conversions:
                raise ValueError(f"sprite VU kernel at {start:#x}")
            yield dict(
                pc=hex(start),
                texture=int(group >= 3),
                axis=axis,
                kind=kind,
                order="".join(map(str, corners)),
                vu=len(vu),
            )


def view_layouts(text):
    """Read the layout parameters and the pre-transform corner sets separately.

    measure_view selects the first two sets explicitly, then a common default.
    The extra static row does not imply a fifth path in configure_scenes.
    """
    if len(text) < VIEW_CORNERS + 3 * 64 - BASE:
        raise ValueError("short view table")
    for index in range(5):
        row = VIEW_ROWS + index * 32
        shift, scale, left, right, top, bottom, anchor, depth = unpack_from(
            "<ff4iH2xf", text, row - BASE
        )
        if not (
            0 <= left <= right < 2048
            and 0 <= top <= bottom < 2048
            and all(map(isfinite, (shift, scale, depth)))
            and scale > 0
        ):
            raise ValueError(f"invalid scene window {index}")
        addr = VIEW_CORNERS + min(index, 2) * 64
        points = [unpack_from("<4f", text, addr - BASE + i * 16) for i in range(4)]
        x0, y0 = points[0][:2]
        x1, y1 = points[3][:2]
        if not (
            x0 < x1 and y0 < y1 and all(map(isfinite, (x0, y0, x1, y1)))
        ) or points != [(x, y, 0, 1) for y in (y0, y1) for x in (x0, x1)]:
            raise ValueError(f"invalid view corners {index}")
        yield dict(
            index=index,
            row=hex(row),
            left=left,
            right=right,
            top=top,
            bottom=bottom,
            shift=shift,
            scale=scale,
            anchor=anchor,
            depth=depth,
            corners=hex(addr),
            x0=x0,
            x1=x1,
            y0=y0,
            y1=y1,
        )


def signed(w):
    return ((w & 0xFFFF) ^ 0x8000) - 0x8000


def direct_target(w):
    return (w & 0x3FFFFFF) << 2


def window_proof(text, entries, layout, ranges, *, bounds=CORE):
    """Require one continuous allocated section and a real symbol for each body."""
    lo, hi = bounds
    block = ranges.get(lo, b"")
    if len(block) != hi - lo or block != text[lo - BASE : hi - BASE]:
        raise ValueError("incomplete or different battle window")
    functions = [
        (int(r["address"], 0), int(r["size"]))
        for r in layout
        if lo <= int(r["address"], 0) < hi
    ]
    if functions != [(int(r["address"], 0), int(r["size"])) for r in entries]:
        raise ValueError("incomplete battle symbol coverage")
    cursor = lo
    gaps = body = 0
    for start, n in functions:
        if start != cursor or n < 8 or n & 3:
            raise ValueError(f"hole or overlap at {cursor:#x}")
        end = start + n
        cursor = (end + 15) & ~15
        if any(block[end - lo : cursor - lo]):
            raise ValueError(f"nonzero padding at {end:#x}")
        gaps += end < cursor
        body += n
    if cursor != hi:
        raise ValueError("battle window end")
    return dict(
        start=hex(lo),
        end=hex(hi),
        size=len(block),
        functions=len(entries),
        body=body,
        padding=len(block) - body,
        gaps=gaps,
        sha256=sha256(block).hexdigest(),
    )


def boundary_calls(text, entries, symbols):
    """Crossings of the contiguous core only. Do not infer external function extents."""
    lo, hi = CORE
    if len(text) < MAIN_END - BASE:
        raise ValueError("truncated main program")
    owners = {
        pc: start
        for r in entries
        for start in [int(r["address"], 0)]
        for pc in range(start, start + int(r["size"]), 4)
    }
    entries_at = set(owners.values())
    indirect = []
    for i, (w,) in enumerate(iter_unpack("<I", memoryview(text)[: MAIN_END - BASE])):
        pc = BASE + i * 4
        inside = lo <= pc < hi
        if inside and (w & 0xFC00003F) == 9:  # JALR
            indirect.append(pc)
        if w >> 26 not in (2, 3):
            continue
        target = direct_target(w)
        if inside == (lo <= target < hi):
            continue
        if inside:
            if pc not in owners or target not in symbols:
                raise ValueError(f"unresolved outbound call at {pc:#x}")
            entry = owners[pc]
            name = symbols[target]
        else:
            if target not in entries_at:
                raise ValueError(f"non-entry inbound call at {pc:#x}")
            entry, name = target, "-"
        yield dict(
            direction="out" if inside else "in",
            entry=hex(entry),
            site=hex(pc),
            op="jal" if w >> 26 == 3 else "j",
            target=hex(target),
            symbol=name,
        )
    if indirect != [0x2E9EFC]:
        raise ValueError("unexpected indirect calls")
    phase_targets(text)


def extents(text, bounds=CORE):
    """Only valid for this contiguous code window. Fail on a broken assumption."""
    start, end = bounds
    if start & 15 or end & 15 or not BASE <= start < end <= BASE + len(text):
        raise ValueError("invalid core bounds")
    while start < end:
        branches = []
        for pc in range(start, end, 4):
            w = word(text, pc)
            op = w >> 26
            if w == 0x03E00008 or op == 2:  # jr ra, or a direct tail call
                break
            if (
                op in (4, 5, 6, 7, 20, 21, 22, 23)
                or (op == 1 and (w >> 16) & 31 < 4)
                or (op in (17, 18) and (w >> 21) & 31 == 8)
            ):
                branches.append(pc + 4 + 4 * signed(w))
        else:
            raise ValueError(f"no terminator at {start:#x}")
        after = pc + 8
        aligned = (after + 15) & ~15
        if aligned > end or any(text[after - BASE : aligned - BASE]):
            raise ValueError(f"delay slot or padding at {pc:#x}")
        if any(not start <= v < after for v in branches):
            raise ValueError(f"conditional branch crosses {start:#x}")
        if op == 2 and start <= direct_target(w) < after:
            raise ValueError(f"local jump at {pc:#x}")
        yield start, after - start, "tail" if op == 2 else "return"
        start = aligned


def phase_targets(text):
    """Resolve LUI + ADDIU + SW to the function pointer read by battle_drive."""
    if unpack_from("<3I", text, 0x2E9EF4 - BASE) != (
        0x3C010068,
        0x8C225840,
        0x0040F809,
    ):
        raise ValueError("phase indirect call")
    found = Counter()
    for pc in range(0x2E95D0, 0x2E9EE0, 4):
        store = word(text, pc)
        if store >> 21 != (43 << 5 | 1) or (store & 0xFFFF) != PHASE & 0xFFFF:
            continue
        reg = (store >> 16) & 31
        if not reg:
            continue
        seq = [word(text, p) for p in range(pc - 16, pc, 4)]
        if 0x3C010068 not in seq:
            raise ValueError(f"phase base at {pc:#x}")
        hi = [i for i, w in enumerate(seq) if w >> 16 == 0x3C00 + reg]
        lo = [i for i, w in enumerate(seq) if w >> 16 == 0x2400 + 33 * reg]
        if len(hi) != 1 or len(lo) != 1 or hi[0] >= lo[0]:
            raise ValueError(f"phase value at {pc:#x}")
        found[((seq[hi[0]] & 65535) << 16) + signed(seq[lo[0]])] += 1
    if set(found) != {0x2E95D0, 0x2E9670, 0x2E9C10}:
        raise ValueError("unresolved phase callback")
    return found


def call_switch(text, table, count, labels, end, targets):
    """Resolve a dense switch whose arms are JAL, NOP, B epilogue, NOP."""
    result = {}
    lo, hi = labels
    for op, label in enumerate(local_switch(text, table, 4 * count, lo, hi - lo)):
        if label & 15:
            raise ValueError(f"unaligned label {op} in {table:#x}")
        call, delay, branch, slot = unpack_from("<4I", text, label - BASE)
        if (
            call >> 26 != 3
            or delay
            or slot
            or branch != (0x10000000 | ((end - label - 12) // 4))
        ):
            raise ValueError(f"case call {op} in {table:#x}")
        target = direct_target(call)
        if target & 15 or not targets[0] <= target < targets[1]:
            raise ValueError(f"case target {op} in {table:#x}")
        result[op] = (label, target)
    return result


def actors(text, addresses=None):
    """Actor states 1 and 4 both dispatch to the idle hold routine."""
    table, tick, idle = ACTOR_TABLE, 0x303130, 0x302A70
    if addresses is not None:
        table = addresses["actor_cases"]
        tick, idle = addresses["tick_actor"], addresses["idle_actor"]
    result = call_switch(
        text, table, 8, (tick + 0x30, tick + 0xA0), tick + 0xB8, (idle, tick)
    )
    if len({v[1] for v in result.values()}) != 7 or result[1] != result[4]:
        raise ValueError("actor aliases")
    return result


def scenes(text, addresses=None):
    """34 scene commands, three of which share a single handler."""
    table, tick, count = SCENE_TABLE, 0x306650, 0x303240
    if addresses is not None:
        table = addresses["scene_cases"]
        tick, count = addresses["tick_scene"], addresses["count_scene"]
    result = call_switch(
        text, table, 34, (tick + 0x60, tick + 0x260), tick + 0x278, (count, tick)
    )
    if (
        len(set(v[1] for v in result.values())) != 32
        or not result[15] == result[30] == result[31]
    ):
        raise ValueError("scene aliases")
    return result


def inventory(text, layout):
    entries = {a: (n, kind) for a, n, kind in extents(text)}
    direct = Counter()
    for (w,) in iter_unpack("<I", memoryview(text)[: MAIN_END - BASE]):
        if w >> 26 in (2, 3):
            dest = direct_target(w)
            if CORE[0] <= dest < CORE[1]:
                direct[dest] += 1
    phases = phase_targets(text)
    if set(entries) != direct.keys() | phases.keys():
        raise ValueError("battle starts and references disagree")
    for spec in layout:
        pc = int(spec["address"], 0)
        if CORE[0] <= pc < CORE[1] and (
            pc not in entries or entries[pc][0] != int(spec["size"])
        ):
            raise ValueError(f"matched extent disagrees at {pc:#x}")
    world, layer = stages(text), scenes(text)
    if not {v[1] for v in [*world.values(), *layer.values()]} <= entries.keys():
        raise ValueError("dispatch target outside core")
    return [
        dict(
            address=hex(pc),
            size=n,
            exit=kind,
            direct=direct[pc],
            phase=phases[pc],
            world=",".join(str(k) for k, v in world.items() if v[1] == pc),
            scene=",".join(str(k) for k, v in layer.items() if v[1] == pc),
            original_sha256=sha256(text[pc - BASE : pc + n - BASE]).hexdigest(),
        )
        for pc, (n, kind) in entries.items()
    ]


def direct_calls(text, entries):
    """Preserve individual call sites, including repeated calls and direct tails."""
    addresses = {int(e["address"], 0) for e in entries}
    for entry in entries:
        start = int(entry["address"], 0)
        end = start + int(entry["size"])
        for pc in range(start, end, 4):
            w = word(text, pc)
            op = w >> 26
            if op not in (2, 3):
                continue
            target = direct_target(w)
            if not CORE[0] <= target < CORE[1]:
                continue
            if target not in addresses:
                raise ValueError(f"non-entry target from {pc:#x}")
            if op == 2 and (pc + 8 != end or entry["exit"] != "tail"):
                raise ValueError(f"non-terminal jump at {pc:#x}")
            yield dict(
                owner=hex(start),
                site=hex(pc),
                op="j" if op == 2 else "jal",
                target=hex(target),
            )
