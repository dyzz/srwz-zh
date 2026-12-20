"""Check RE1-S node bindings, shadow ownership and speaker requests without images."""

import argparse
import csv
import hashlib
import json
import struct
import tempfile
from collections import Counter
from pathlib import Path

from capture_bindings import ACTORS, TIMELINE, V4_STATES
from check_world import (
    code_check,
    eq,
    field,
    image,
    joined_ranges,
    mem,
    records,
    specs_at,
    write,
)
from core_graph import CORE
from test_bindings import (
    BindingReplay,
    CUE_BYTES,
    CUE_OUT,
    NODE_BYTES,
    PART_FIXED,
    KEY_BYTES,
)

HERE = Path(__file__).resolve().parent
CASES = ["jp", *map(str, V4_STATES)]
PART = 0x2FEEA0
CUES = 0x3057B0
COMMAND = 0x306858
SCENE = 0x6892F0
TURN = 0x75DC00


def pointer(b, off=0):
    return struct.unpack_from("<I", b, off)[0]


def signed(b, off=0):
    return struct.unpack_from("<i", b, off)[0]


def one(r, *registers):
    return tuple(field(r, k) for k in registers)


def pc(r):
    return field(r, "pc")


class Frame:
    """A call is atomic here. Consume every traced subcall in chronological order."""

    def __init__(self, rows, meta):
        self.rows = iter(rows)
        self.header = next(self.rows)
        self.case = meta["case"]
        self.frame = self.header["frame"] - meta["start"]
        self.index = 0
        self.next = None
        self.advance()

    def advance(self):
        self.next = next(self.rows, None)
        self.index += 1
        if self.next is not None:
            eq(self.next["frame"], self.header["frame"], "same video frame")

    def take(self, at):
        if self.next is None or pc(self.next) != at:
            got = "end" if self.next is None else hex(pc(self.next))
            raise ValueError(
                f"{self.case} +{self.frame} event {self.index}: {got}, expected {at:#x}"
            )
        r = self.next
        self.advance()
        return r

    def done(self):
        if self.next is not None:
            raise ValueError(f"unexpected subcall {pc(self.next):#x}")


def start_key(events, pre, key, header, width, tags, record, ret):
    eq(
        (pointer(pre, 240), pointer(pre, 248)),
        (header, header + width),
        "bound key header and cursor",
    )
    eq(pre[252:259], bytes(7), "key restart")
    first = events.take(0x2F3248)
    raw = mem(first, "s0:64")
    addr = header + width
    eq(one(first, "ra", "s1", "s0"), (ret, key, addr), "first key binding")
    end = addr + 8 + 4 * bin(pointer(raw, 4) & 0xFDF).count("1")
    row = events.take(0x2F3278)
    eq(one(row, "s1", "v0"), (key, end), "decoded key end")
    after = mem(row, "s1:264")
    eq(struct.unpack_from("<3I", after, 240), (header, addr, end), "key positions")
    eq(after[252:259], bytes(4) + raw[:3], "first key time and commands")
    record[:8] = tags
    record[9:11] = bytes([width, end - addr])
    record[12:15] = raw[:3]
    record[16:68] = after[80:132]
    return raw, after


def actor_tag(events, turn, base, kind, arg, inherited):
    tags = bytearray(inherited)
    target, member = arg[:2]
    tags[4], tags[1] = target, member
    if tags[2] > 1 or target > 1:
        raise ValueError("unrecognized scene or actor side")
    shot = 16 + 224 * tags[2]
    count = pointer(turn, shot + (220 if target else 116))
    if member >= count:
        return tags, None, None
    row = events.take(0x2EEFC4)
    addr = pointer(turn)
    caller = {128: 0x2FF130, 129: 0x2FF160, 130: 0x2FF250}[kind]
    offset = shot + (120 + member * 32 if target else member * 28)
    eq(
        one(row, "ra", "v0", "a0", "a3"),
        (caller, addr, base, base + offset),
        "actor tag lookup",
    )
    side = pointer(mem(row, "v0:304"), 276)
    ix = signed(turn, offset)
    tags[3] = target ^ side
    if ix >= 0:
        tags[0] = ix
    if tags[3] > 1 or tags[0] >= 4:
        raise ValueError("invalid actor")
    return tags, ACTORS + 5312 * tags[3] + 48 + 1296 * tags[0], side


def shadow(events, node, tags, dimensions, kind, expected):
    before = events.take(0x306C60)
    after = events.take(0x306D10)
    address = field(before, "a0")
    caller = 0x2FF2D0 if kind == 130 else 0x2FF318
    eq(
        one(before, "ra", "a1", "a2", "a3"),
        (caller, node, node + 32, 0),
        "shadow caller and transform",
    )
    eq(one(after, "ra", "v0"), (caller, address), "returned shadow")
    eq(mem(before, "a1:16")[8:16], tags, "shadow tags on parent")
    eq(mem(before, "a0:304")[288:294], dimensions + bytes(2), "shadow dimensions")
    sh = mem(after, "v0:304")
    eq(struct.unpack_from("<II", sh, 0), (node + 32, node), "shadow owner")
    eq(sh[8:16], tags, "shadow inherited tags")
    eq(sh[288:294], dimensions + bytes(2), "shadow dimensions after bind")
    expected[80] = sh[17]
    expected[82:88] = sh[288:294]
    expected[88:96] = sh[8:16]
    expected[96:148] = sh[224:276]
    expected[148:152] = sh[284:288]
    return address


def check_part(events, engines, totals, attached, digest):
    first = events.header
    part = mem(first, "a0:288")
    owner = mem(first, "a1:16")
    p, ptr = one(first, "a0", "a1")
    group = part[10]
    addr = pointer(part, 264)
    index = pointer(mem(first, "@75e6fc:4"))
    base = TURN + 468 * index
    load = events.take(0x2FEEF0)
    seq = mem(load, "a0:1028")
    size = seq[0]
    if not size or group > 1 or index >= 6:
        raise ValueError("part bounds")
    eq(
        one(load, "s3", "s4", "a0", "a1", "s7"),
        (p, ptr, addr, index, size),
        "part and sequence",
    )
    selected = events.take(0x2FEEFC)
    eq(one(selected, "a0", "s6"), (p + 20, base), "part list and active turn")
    turn = mem(selected, "s6:468")
    scene = SCENE + 4432 * group
    totals["parts"] += 1
    totals["nodes"] += size
    totals["overrides"] += int(part[284] != 0)
    totals["maxSize"] = max(totals["maxSize"], size)
    start = addr + size * 4 + 8
    packet = bytearray(PART_FIXED)
    packet[:4] = bytes([size, seq[1], group, part[284]])
    packet[8:16] = owner[8:16]
    packet[16:484] = turn
    expected = bytearray((size + 1) * NODE_BYTES)
    output = memoryview(expected)
    if seq[1]:
        totals["views"] += 1
        before = events.take(0x2FEF34)
        eq(field(before, "s5"), scene, "camera scene")
        view = pointer(mem(before, "s5:1048"), 1044)
        setup = events.take(0x2F2FE0)
        eq(
            one(setup, "a0", "a1", "ra"),
            (view + 400, start, 0x2FEF3C),
            "camera track header",
        )
        pre = events.take(0x2FEF84)
        eq(field(pre, "v0"), view, "scene camera")
        info = mem(pre, "v0:664")
        eq(info[:8], owner[8:16], "camera inherits unmodified owner tags")
        raw, _ = start_key(
            events,
            info[400:],
            view + 400,
            start,
            4,
            info[:8],
            output[:NODE_BYTES],
            0x2FEF8C,
        )
        h = mem(setup, "a1:12")
        eq(h[4:], raw[:8], "camera key bytes")
        packet += (h[:4] + raw).ljust(KEY_BYTES, b"\0")
    else:
        packet += bytes(KEY_BYTES)
    nodes = []
    action_side = None
    for i in range(size):
        dst = output[(i + 1) * NODE_BYTES : (i + 2) * NODE_BYTES]
        setup = events.take(0x2FFCA0)
        node = field(setup, "a0")
        eq(
            one(setup, "a1", "a2", "ra"),
            (addr, i, 0x2FF038 if i else 0x2FEFA4),
            "node sequence index",
        )
        hdr = start + 4 * pointer(seq, 4 + 4 * i)
        before = events.take(0x2F2FE0)
        eq(
            one(before, "a0", "a1", "ra"),
            (node + 240, hdr, 0x2FFCE0),
            "resolved header",
        )
        b = mem(before, "a1:12")
        parent, kind = b[:2]
        width = 4
        sh = 0
        placement = None
        dimensions = None
        target = None
        if i:
            if parent >= i:
                raise ValueError("parent not yet initialized")
            ref = events.take(0x2FF040)
            eq(one(ref, "a1", "v0", "s0", "s1"), (parent, hdr, node, i), "parent index")
            eq(mem(ref, "v0:12"), b, "child header")
            selected = events.take(0x2FF050)
            live, tags, depth = nodes[parent]
            depth += 1
            eq(field(selected, "a0"), live, "selected parent")
            eq(mem(selected, "a0:16")[8:], tags, "parent chain")
            inherited = events.take(0x2FF094)
            state = mem(inherited, "s0:512")
            eq(field(inherited, "s0"), node, "inherited node")
            eq(
                (pointer(state, 4), state[8:16]),
                (live, tags),
                "copy parent tags before overrides",
            )
            eq(pointer(state, 488), hdr + 4, "initial argument pointer")
            if kind in (128, 129, 130):
                width = 12 if kind == 129 else 8
                tags, target, action = actor_tag(events, turn, base, kind, b[4:], tags)
                if action is not None:
                    if action_side is not None:
                        eq(action, action_side, "active action side")
                    packet[4] = action_side = action
                if target is not None and kind == 129:
                    write_at = events.take(0x2FF1DC)
                    eq(
                        one(write_at, "s4", "v1"),
                        (hdr + 4, target),
                        "actor staging destination",
                    )
                    eq(mem(write_at, "s4:8"), b[4:], "actor inline coordinates")
                    z, x, y = struct.unpack_from("<hhh", b, 6)
                    placement = (x * (-1.0 if tags[3] else 1.0), float(y), float(z))
                if target is not None and kind == 130:
                    sized = events.take(0x2FF2A8)
                    eq(field(sized, "s4"), target, "actor shadow size source")
                    dimensions = mem(sized, "s4:1284")[1280:]
                    slot = 4 * tags[3] + tags[0]
                    packet[484 + slot * 4 : 488 + slot * 4] = dimensions
            elif kind == 131:
                width = 8
                dimensions = b[4:8]
            if dimensions is not None:
                sh = shadow(events, node, tags, dimensions, kind, dst)
            if kind in (128, 129, 130, 131):
                totals["type" + str(kind)] += 1
                w, h = struct.unpack("<HH", dimensions or bytes(4))
                attached.append(
                    dict(
                        case=events.case,
                        frame=events.frame,
                        turn=index,
                        layer=group,
                        part=totals["parts"],
                        node=i,
                        parent=parent,
                        depth=depth,
                        kind=kind,
                        tags=bytes(tags).hex(),
                        valid=int(target is not None) if kind != 131 else "",
                        x=int(placement[0]) if placement else "",
                        y=int(placement[1]) if placement else "",
                        z=int(placement[2]) if placement else "",
                        w=w,
                        h=h,
                    )
                )
            elif kind not in (0, 1, 2, 3, 132, 133):
                totals["other"] += 1
        else:
            live, tags, depth = ptr, bytearray(owner[8:16]), 0
            if part[284]:
                tags[6] = part[284]
        line = events.take(0x2FF320 if i else 0x2FEFF8)
        data = mem(line, "s0:512")
        if placement is not None:
            staged = mem(line, f"@{target + 944:x}:12")
            eq(staged, struct.pack("<3f", *placement), "signed actor placement")
            dst[68:80] = staged
        eq(
            one(line, "s0", "s1", "s5", "s6"),
            (node, i, scene, base),
            "bound node and turn",
        )
        eq(
            (pointer(data, 4), pointer(data, 232)),
            (live, sh),
            "live parent and shadow pointers",
        )
        eq(data[8:16], bytes(tags), "final node tags")
        eq(data[224:232], bytes(8), "node status reset")
        dst[8] = parent if i else 255
        raw, keys = start_key(
            events,
            data[240:],
            node + 240,
            hdr,
            width,
            data[8:16],
            dst,
            0x2FF328 if i else 0x2FF000,
        )
        eq(b[width:], raw[: 12 - width], "first key overlap")
        packet += (b[:width] + raw).ljust(KEY_BYTES, b"\0")
        finished = events.take(0x2FF328 if i else 0x2FF000)
        eq(field(finished, "s0"), node, "node after key")
        eq(mem(finished, "s0:512"), data[:240] + keys + data[504:], "initialized node")
        nodes.append((node, bytes(tags), depth))
        totals["depth"] = max(totals["depth"], depth)
    eq(field(events.take(0x2FF338), "s1"), size, "bound node count")
    events.done()
    for engine in engines:
        eq(
            engine.part(packet),
            bytes(expected),
            f"native part {events.case}/{totals['parts']}",
        )
    digest.update(packet)
    digest.update(expected)


def speaker_ids(scene):
    return b"".join(scene[1056 + 112 * i + 84 : 1056 + 112 * i + 108] for i in range(2))


def check_cues(events, engines, totals, requests, digest):
    first = events.header
    scene = field(first, "a0")
    eq(field(first, "ra"), COMMAND, "command 24")
    before = mem(first, "a0:2048")
    table = mem(first, TIMELINE)
    index = pointer(table, 2812)
    if not 0 < index < 6 or scene not in (SCENE, SCENE + 4432):
        raise ValueError("scene or turn bounds")
    offset = index * 468
    turn = table[offset : offset + 468]
    shot = turn[16:240]
    selected, skip = pointer(shot, 112), pointer(shot, 216)
    begin = events.take(0x3057F8)
    eq(
        one(begin, "v0", "s1", "s2"),
        (TURN + offset, pointer(turn), scene),
        "cue turn and action",
    )
    eq(mem(begin, "v0:468"), turn, "cue turn data")
    action = mem(begin, "s1:304")
    lock = before[1882]
    packet = bytearray(CUE_BYTES)
    packet[:4] = bytes([before[826], lock, 0, index])
    packet[28:332] = action
    packet[332:3148] = table
    for i in range(2):
        packet[3148 + i * 36 : 3184 + i * 36] = mem(first, f"@{ACTORS + 5312 * i:x}:36")
    packet[3268:3316] = speaker_ids(before)
    for j in range(1, index):
        prior = table[468 * j : 468 * (j + 1)]
        if prior[12] == 1:
            continue
        candidate = events.take(0x3059A8)
        eq(
            one(candidate, "t5", "t4", "a2"),
            (j, TURN + 468 * j, pointer(prior)),
            "prior speaker search",
        )
        side = mem(candidate, "a2:304")[276:280]
        packet[4 + 4 * j : 8 + 4 * j] = side
        if side == action[276:280]:
            break
    resolved = events.take(0x305A2C)
    eq(field(resolved, "s2"), scene, "resolved scene")
    speakers = speaker_ids(mem(resolved, "s2:2048"))
    expected = bytearray(CUE_OUT)
    expected[:48] = speakers
    totals["commands"] += 1
    totals["triple"] += int(bool(action[285]))
    count = 0
    seen_src = seen_hit = False
    while events.next is not None and pc(events.next) != 0x306204:
        at = pc(events.next)
        if at in (0x305B7C, 0x305BD4):
            eq(
                (seen_src, at == 0x305B7C),
                (False, bool(action[285])),
                "cue source branch",
            )
            r = events.take(at)
            eq(
                field(r, "v0"),
                pointer(shot, 28 * selected + 24),
                "source action record",
            )
            packet[3220:3236] = mem(r, "v0:16")
            seen_src = True
            continue
        if at == 0x305E80:
            eq(seen_hit, False, "single reaction read")
            r = events.take(at)
            eq(field(r, "t3"), pointer(shot, 144 + 32 * skip), "reaction record")
            packet[3236:3268] = mem(r, "t3:32")
            seen_hit = True
            continue
        call = events.take(0x2F1BF0)
        result = events.take(0x2F1F10)
        end = events.take(0x2F1F38)
        ra = field(call, "ra")
        if not CUES <= ra < 0x306228 or count >= 16:
            raise ValueError("unrecognized dialogue request")
        eq(field(call, "a0"), scene + 1056, "cue destination")
        eq(field(result, "s2"), field(call, "a1"), "cue arguments")
        eq(field(end, "ra"), ra, "cue return")
        args = mem(call, "a1:11")
        changed = mem(result, "s2:11")
        role, id_, extra, source, slot = [
            field(call, k) & 255 for k in ("a2", "a3", "t0", "t1", "t2")
        ]
        status = field(end, "v0")
        eq(status, field(result, "v0"), "dialogue result")
        if status not in (0, 1) or role > 3 or extra != 255:
            raise ValueError("unexpected cue role or result")
        eq(
            changed[:10],
            bytes([int(role >= 2), source]) + args[2:10],
            "dialogue argument writes",
        )
        if role != 1:
            eq(args[10], changed[10], "preserved list type")
        # Only status and the role-1 list type are supplied to the stub.
        packet[3316 + 2 * count : 3318 + 2 * count] = bytes(
            [status, changed[10] if role == 1 else 0]
        )
        i = 52 + 14 * count
        expected[i : i + 7] = bytes([role, id_, extra, source, slot]) + args[2:4]
        if role == 3:
            expected[i + 7 : i + 13] = args[4:10]
        if role == 0 and lock == 0:
            expected[i + 13] = args[10]
        requests.append(
            dict(
                case=events.case,
                frame=events.frame,
                turn=index,
                layer=(scene - SCENE) // 4432,
                current=before[826],
                lock=lock,
                mode=pointer(action, 280),
                triple=action[285],
                request=count,
                site=hex(ra - 8),
                role=role,
                id=id_,
                source=source,
                slot=slot if slot != 255 else -1,
                side=args[2],
                member=args[3],
                result=status,
                kind=changed[10] if role == 1 else "",
            )
        )
        count += 1
        totals["requests"] += 1
        totals["misses"] += status
    eq((seen_src, seen_hit), (not lock, True), "dialogue inputs")
    final = events.take(0x306204)
    eq(field(final, "s2"), scene, "scene return")
    after = mem(final, "s2:2048")
    eq(after[826], (before[826] + 1) & 255, "advance command")
    eq(speaker_ids(after), speakers, "speaker table after requests")
    expected[48:50] = bytes([after[826], count])
    events.done()
    for engine in engines:
        eq(engine.cues(packet), bytes(expected), f"native cue {events.case}/{index}")
    digest.update(packet)
    digest.update(expected)


def check_rows(rows, meta, engines, attached, requests):
    totals = Counter()
    digest = hashlib.sha256()
    group = None
    started = done = returned = False
    for r in rows:
        at = pc(r)
        if returned:
            raise ValueError("trace after returning to settings")
        if at == 0x440720:
            eq(started, False, "single launch")
            started = True
        elif at == 0x143BA8:
            eq((started, done, group), (True, False, None), "battle end")
            done = True
        elif done and at == 0x432048 and not field(r, "s0"):
            eq(field(r, "v0"), 0x42EB20, "settings handler")
            eq(r["frame"] - meta["start"], meta["returned"], "settings return time")
            returned = True
        elif at in (PART, CUES):
            eq((started, done, group), (True, False, None), "unnested playback call")
            group = [r]
        elif group is not None:
            group.append(r)
            if at in (0x2FF338, 0x306204):
                batch = Frame(group, meta)
                if pc(group[0]) == PART:
                    check_part(batch, engines, totals, attached, digest)
                else:
                    check_cues(batch, engines, totals, requests, digest)
                group = None
        elif at in (0x2FEEFC, 0x2FFCA0, 0x2FF338, 0x3057F8, 0x306204):
            raise ValueError("orphaned event")
    eq((started, done, returned, group), (True, True, True, None), "complete battle")
    if not totals["parts"] or not totals["commands"]:
        raise ValueError("missing part or command")
    counts = "parts nodes views overrides maxSize depth type128 type129 type130 type131 other commands triple requests misses"
    return dict(
        case=meta["case"],
        disc=meta["disc"],
        checked=meta["checked"],
        changed=len(meta["differences"]),
        returned=meta["returned"],
        **{k: totals[k] for k in counts.split()},
        replay=digest.hexdigest(),
    )


def check(root, joined, cases):
    discs = {d: image(d) for d in ("jp", "v4")}
    elf = joined.read_bytes()
    layout, tables = specs_at("RE1-S")
    ranges = joined_ranges(elf, discs["jp"], layout, tables)
    eq(len(ranges[CORE[0]]), CORE[1] - CORE[0], "entire battle window")
    watched = [
        (int(r["address"], 0), int(r["size"]))
        for r in layout
        if r["symbol"]
        in (
            "select_page",
            "build_children",
            "queue_standard_cues",
            "bind_node_keys",
            "append_cue",
            "update_tags",
            "valid_tag",
            "start_keys",
            "init_shadow",
        )
    ]
    eq(len(watched), 9, "binding function inventory")
    with (HERE / "world-routes.csv").open() as f:
        seeds = {r["case"]: r["seed"] for r in csv.DictReader(f)}
    results, attached, requests = [], [], []
    with tempfile.TemporaryDirectory() as d:
        engines = [BindingReplay(d, opt) for opt in ("-O0", "-O2")]
        for case in cases:
            path = root / case
            meta = json.loads((path / "meta.json").read_text())
            disc = "jp" if case == "jp" else "v4"
            eq(
                (meta["case"], meta["disc"], meta["seed"]),
                (case, disc, seeds[case]),
                "case and seed",
            )
            eq(meta["joined"], hashlib.sha256(elf).hexdigest(), "joined ELF")
            eq(meta["checked"], sum(map(len, ranges.values())), "checked bytes")
            target = discs[disc]
            changes = [list(x) for x in code_check(target, target, ranges)]
            eq(meta["differences"], changes, "loaded code differences")
            for address, _, _ in changes:
                if any(
                    start <= int(address, 0) < start + size for start, size in watched
                ):
                    raise ValueError("changed function in replay")
            result = check_rows(records(path), meta, engines, attached, requests)
            results.append(result)
            print(
                case,
                result["parts"],
                result["nodes"],
                result["requests"],
                "MATCH",
                flush=True,
            )
    return results, attached, requests


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("joined", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--only", nargs="+", choices=CASES)
    a = p.parse_args()
    out = check(a.root, a.joined, a.only or CASES)
    a.out.mkdir(parents=True, exist_ok=True)
    for name, rows in zip(("bindings", "attachments", "cue-requests"), out):
        write(a.out / (name + ".csv"), rows)
