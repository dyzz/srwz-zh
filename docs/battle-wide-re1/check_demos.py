"""Check every indexed OP/ST record in the original Japanese SP image.

The EE instruction replay consumes original bytes, not the matched C.
The native decoder and planner run separately in two Clang builds.
No raw data, translated strings or game resources are written to the report.
"""

import argparse
from collections import Counter
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile

from capture_menu import JP, member_map, scan_iso9660
from check_world import eq, image, write
from ee_demos import CTX, TIMELINE, IndexedReplay
from test_demos import compile_decoder, decoder_request
from test_turns import compile_planner


def u32(b, p):
    return struct.unpack_from("<I", b, p)[0]


def i16(b, p):
    return struct.unpack_from("<h", b, p)[0]


def assets():
    keys = [name + "." + ext for name in ("OP", "ST") for ext in ("SEG", "BIN")]
    keys += [name + ".BIN" for name in ("SIBG", "SIRB", "SIPI", "SIWP")]
    result = {}
    members = member_map(scan_iso9660(JP))
    with JP.open("rb") as f:
        for key in keys:
            m = members["BTL/" + key]
            f.seek(2048 * m.extent_lba)
            result[key] = f.read(m.size)
            eq(len(result[key]), m.size, key)
    return result


def groups(jp, files, kind):
    """The SEG gives triples (table, data, end) at a stride of two words."""
    blob = files[kind + ".BIN"]
    outer = [x for (x,) in struct.iter_unpack("<I", files[kind + ".SEG"])]
    n = 3 if kind == "OP" else 28
    eq((len(outer), outer[0], outer[-1]), (2 * n + 1, 0, len(blob)), kind + " bounds")
    for i in range(n):
        a, b, c = outer[2 * i : 2 * i + 3]
        if not a < b < c or (a | b | c) & 15:
            raise ValueError("invalid segment")
        offsets = [x for (x,) in struct.iter_unpack("<I", blob[a:b])]
        count = u32(blob, b)
        eq(offsets[:2], [0, 16], "header")
        eq(offsets[2], 0x40450 if kind == "OP" else 16, "first record")
        if kind == "OP":
            eq(blob[b + 16 : b + 20], b"TIM2", "OP texture header")
        eq(offsets[count + 2], c - b, "end of data")
        if any(offsets[count + 3 :]):
            raise ValueError("nonzero index padding")
        rows = []
        for start, end in zip(offsets[2 : count + 2], offsets[3 : count + 3]):
            if not 0 < start < end <= c - b or (start | end) & 15 or end - start > 2048:
                raise ValueError("bad record offsets")
            rows.append((start, blob[b + start : b + end]))
        eq(len(rows), count, "entries")
        label = kind + " " + str(i + 1)
        if kind == "ST":
            ptr = u32(jp, 0x48ABF0 - 0x100000 + 4 * i)
            if not 0x4B6BB0 <= ptr < 0x4B6F00:
                raise ValueError("unexpected ST title")
            label = (
                jp[ptr - 0x100000 : ptr - 0x100000 + 80].split(b"\0")[0].decode("cp932")
            )
        yield i, label, rows


def shape(raw):
    """Walk the packed record without relying on the decoder's pointer."""
    count = raw[2]
    if raw[0] > 1 or not 1 <= count <= 3:
        raise ValueError("bad team or action count")
    pos = 16
    pilots = 0
    teams = []
    for _ in range(2):
        teams.append(i16(raw, pos))
        pos += 16
        for _ in range(8):
            k = u32(raw, pos + 4)
            if k > 7:
                raise ValueError("too many pilot records")
            pilots += k
            pos += 16 + 32 * k
    eq(pos + 16 * count, len(raw), "next record")
    actions = [raw[j : j + 16] for j in range(pos, len(raw), 16)]
    for a in actions:
        if a[1] >= 7 or a[6] > 4 or a[2] >= 4:
            raise ValueError("bad packed action")
    return pilots, actions, teams


def lookup(files, decoded):
    """Read the four index files independently of the code using them."""
    ctx = bytearray(decoded)

    def transfer(dst, key, idx, stride):
        src = files[key + ".BIN"]
        if idx < 0 or (idx + 1) * stride > len(src):
            raise ValueError(f"{key} row {idx}")
        ctx[dst : dst + stride] = src[idx * stride : (idx + 1) * stride]

    for off in (80, 1708):
        if ctx[4282]:
            struct.pack_into("<I", ctx, off + 1624, 16)
        transfer(off, "SIBG", u32(ctx, off + 1612) & 0xFFFF, 8)
        for j in range(8):
            m = off + 8 + 200 * j
            voice = i16(ctx, m + 192)
            if voice < 0:
                continue
            transfer(m, "SIRB", voice, 12)
            for k in range(7):
                p = m + 12 + 24 * k
                pilot = i16(ctx, p + 16)
                if pilot >= 0:
                    transfer(p, "SIPI", pilot, 16)
    for j in range(u32(ctx, 4256)):
        a = 3344 + 304 * j
        side = u32(ctx, a + 276)
        sources = []
        if ctx[a + 284]:
            sources.extend(a + 160 + 16 * i for i in range(u32(ctx, a + 272)))
        if ctx[a + 285]:
            sources.extend(a + 16 * i for i in range(u32(ctx, a + 264)))
        else:
            sources.append(a + 16 * u32(ctx, a + 256))
        for p in sources:
            v = i16(ctx, 80 + side * 1628 + 8 + 200 * ctx[p] + 192)
            w = struct.unpack_from("<b", ctx, p + 4)[0]
            if v >= 0 and w >= 0:
                transfer(p + 8, "SIWP", 21 * v + w, 8)
    return bytes(ctx)


def check_edge(replay, decoded, table):
    """Do not let the original four-target record enter a three-slot host loop."""
    eq(u32(decoded, 3344 + 268), 4, "four packed targets")
    eq(decoded[3344 + 160], 3, "fourth member")
    eq(
        [a for pc, a, _, _ in replay.reads if pc == 0x2E913C][-1],
        0x487780,
        "fourth type",
    )
    slot = TIMELINE + 468 + 16
    eq(
        [(pc, v) for pc, a, _, v in replay.writes if a == slot + 220],
        [(0x30DEF8, 4), (0x2EF504, 3)],
        "target count alias",
    )
    eq(u32(table, 468 + 16 + 220), 3, "visible limit")
    eq(u32(table, 468 + 16 + 240), CTX + 3344 + 160, "fourth pointer")


def native_tools(out):
    return [
        (compile_decoder(out, opt), compile_planner(out, opt, replay=True))
        for opt in ("-O0", "-O2")
    ]


def native_check(tools, ptr, raw, initial, decoded, before, plan, *, four=False):
    for decoder, planner in tools:
        for executable, request, expected in (
            (decoder, decoder_request(ptr, raw, initial), decoded),
            (planner, struct.pack("<I", CTX) + decoded + before, plan),
        ):
            run = subprocess.run([executable], input=request, stdout=subprocess.PIPE)
            if four:
                eq(
                    (run.returncode, run.stdout),
                    (2, b""),
                    "reject fourth target before host access",
                )
            else:
                run.check_returncode()
                eq(run.stdout, expected, executable.name)


def verify():
    jp = image("jp")
    replay = IndexedReplay(jp)
    files = assets()
    reports = []
    with tempfile.TemporaryDirectory() as tmp:
        tools = native_tools(tmp)
        for kind in ("OP", "ST"):
            for i, title, rows in groups(jp, files, kind):
                # Synthetic, reproducible starting state. Compare live captures separately.
                ctx = bytearray(4296)
                mode = 3 if kind == "OP" else 4
                opts = 0x4B3C20 - 0x100000 + 16 * mode
                ctx[4272:4283] = jp[opts : opts + 11]
                ctx[4289] = 1
                ctx[4290] = int(kind == "OP")
                ctx[4292] = i
                table = bytes(2816)
                stats = Counter()
                raw_hash = hashlib.sha256()
                digest = hashlib.sha256()
                for j, (offset, raw) in enumerate(rows):
                    pilots, actions, teams = shape(raw)
                    ptr = 0x1000000 + offset
                    trace = 4 in teams
                    decoded = replay.decode(raw, ptr, ctx, trace=trace)
                    eq(u32(decoded, 4256), len(actions), "action count")
                    plan = replay.plan(decoded, table, trace=trace)
                    eq(u32(plan, 2808), 2 + len(actions), "turn count")
                    eq(u32(plan, 2812), 0, "cursor")
                    four = any(
                        u32(decoded, 3344 + 304 * k + 268) == 4
                        for k in range(len(actions))
                    )
                    if four:
                        eq((kind, i, j), ("ST", 21, 20), "four-target record")
                        check_edge(replay, decoded, plan)
                    for k, a in enumerate(actions):
                        start = 3344 + 304 * k
                        if not a[6]:
                            eq((kind, i, j, k), ("ST", 9, 15, 1), "empty source record")
                            eq(
                                decoded[start : start + 64],
                                ctx[start : start + 64],
                                "old sources retained",
                            )
                            eq(u32(decoded, start + 264), 1, "default source count")
                        stats["zero"] += int(not a[6])
                        stats["wide"] += int(bool(a[0] & 16))
                        stats["multi"] += int(bool(a[0] & 64))
                        stats["support"] += int(a[1] == 2)
                    native_check(tools, ptr, raw, ctx, decoded, table, plan, four=four)
                    ctx = lookup(files, decoded)
                    table = plan
                    raw_hash.update(raw)
                    digest.update(decoded + table + ctx)
                    stats["actions"] += len(actions)
                    stats["pilots"] += pilots
                    stats["native"] += int(not four)
                    stats["four"] += int(four)
                report = dict(
                    kind=kind,
                    slot=i,
                    title=title,
                    records=len(rows),
                    **stats,
                    packed=raw_hash.hexdigest(),
                    replay=digest.hexdigest(),
                )
                reports.append(report)
                print(
                    kind,
                    i,
                    len(rows),
                    stats["actions"],
                    stats["native"],
                    "MATCH",
                    flush=True,
                )
    return reports


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    result = verify()
    if args.out:
        write(args.out, result)
