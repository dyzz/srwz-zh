"""Freeze the one-hop shared function inventory independently of C coverage."""

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from struct import iter_unpack

import choice_build as cb
import core_graph as cg
import match
from record import digest
import setup_build as sb

P = sb.V.parent / "progress"
F = "shared.tsv"


def extent(text, start, end):
    """Walk through the last reachable exit, excluding alignment.

    The SDK also has 8-byte-aligned entries, early returns, multiple exits
    and a branch back to an earlier epilogue. A plain first-JR scan would
    split these routines. Validate jump table targets before accepting.
    """
    furthest = start
    exits = []
    tables = []
    for pc in range(start, end - 4, 4):
        w = cg.word(text, pc)
        op = w >> 26
        if (
            op in (4, 5, 6, 7, 20, 21, 22, 23)
            or (op == 1 and (w >> 16) & 31 < 4)
            or (op == 17 and (w >> 21) & 31 == 8)
        ):
            target = pc + 4 + 4 * cg.signed(w)
            if not start <= target < end:
                raise ValueError(f"branch leaves service {pc:#x}")
            furthest = max(furthest, target)
        if (w & 0xFC00003F) == 8 and w != 0x03E00008:
            # SLTIU bound, LUI, index shift, ADDIU, ADDU, LW, JR.
            bound = [
                cg.word(text, pc - k) & 65535
                for k in (28, 32)
                if cg.word(text, pc - k) >> 26 == 11
            ]
            hi, lo = cg.word(text, pc - 20), cg.word(text, pc - 12)
            if (
                len(bound) != 1
                or hi >> 26 != 15
                or lo >> 26 != 9
                or cg.word(text, pc - 4) >> 26 != 35
            ):
                raise ValueError(f"unexpected jump table at {pc:#x}")
            first = ((hi & 65535) << 16) + cg.signed(lo)
            labels = cg.local_switch(text, first, 4 * bound[0], start, end - start)
            furthest = max(furthest, *labels)
            tables.append((first, bound[0]))
        epilogue = bool(
            exits
            and not tables
            and w >> 16 == 0x1000
            and pc + 4 + 4 * cg.signed(w) <= exits[-1]
        )
        if w == 0x03E00008 or op == 2 or epilogue:
            exits.append(pc)
            if pc >= furthest:
                last = pc + 8
                if last > end:
                    raise ValueError("truncated delay slot")
                for a, n in tables:
                    cg.local_switch(text, a, 4 * n, start, last - start)
                return last - start, len(exits), sum(n for a, n in tables)
    raise ValueError(f"no exit before next known function at {start:#x}")


def scan(key, original, text, services):
    end = cg.MAIN_END if key == "sp" else sb.z.EDITIONS[key].main_end
    layout, tables = cb.settings(key)
    records = [r for r in services if r["edition"] == key]
    addresses = {int(r["address"], 0) for r in records}
    proof = json.loads((cb.W / "build.json").read_text())["editions"][key]
    if digest(original) != proof["reference_sha256"]:
        raise ValueError("reference changed")
    body = {
        i
        for r in layout
        for start in [int(r["address"], 0)]
        for i in range(start, start + int(r["size"]), 4)
    }
    calls = defaultdict(list)
    entries = {int(r["address"], 0) for r in layout} | addresses | {end}
    for i, (op,) in enumerate(iter_unpack("<I", memoryview(text)[: end - cg.BASE])):
        if op >> 26 in (2, 3):
            dest = cg.direct_target(op)
            calls[dest].append(cg.BASE + 4 * i)
            if op >> 26 == 3:
                entries.add(dest)
    reached = {
        target
        for target, sites in calls.items()
        if target not in body and any(pc in body for pc in sites)
    }
    if reached != addresses or len(reached) != len(records):
        raise ValueError("direct service inventory changed")
    result = []
    for r in records:
        a = int(r["address"], 0)
        if not cg.BASE <= a < end or a % 4:
            raise ValueError("outside main program")
        limit = min(x for x in entries if x > a)
        n, exits, labels = extent(text, a, limit)
        if any(
            not a <= s < a + n for p in range(a + 4, a + n, 4) for s in calls.get(p, ())
        ):
            raise ValueError("another entry into " + r["symbol"])
        if n % 8 and cg.word(text, a + n):
            raise ValueError("unexpected alignment")
        outside = [s for s in calls[a] if s not in body]
        if not outside or (
            len(calls[a]) - len(outside),
            len(outside),
            hex(outside[0]),
        ) != (int(r["calls"]), int(r["outside"]), r["example"]):
            raise ValueError("invalid external references")
        result.append(
            dict(
                edition=key,
                symbol=r["symbol"],
                address=r["address"],
                size=n,
                exits=exits,
                labels=labels,
                original_sha256=digest(text[a - cg.BASE : a + n - cg.BASE]),
            )
        )
    return result


def generate(args):
    data = match.rows(cb.W / "services.tsv")
    rows = []
    for key in cb.ED:
        batch = scan(key, *sb.reference(args.elf_dir, key), data)
        print(
            key,
            len(batch),
            sum(r["size"] for r in batch),
            "B",
            sum(r["labels"] for r in batch),
            "table entries",
        )
        rows.extend(batch)
    path = P / F
    lines = "".join(
        "\t".join(str(x) for x in line) + "\n"
        for line in [rows[0].keys(), *(r.values() for r in rows)]
    )
    if args.check:
        if path.read_text() != lines:
            raise ValueError("stale function inventory")
    else:
        P.mkdir(parents=True, exist_ok=True)
        path.write_text(lines)
    print(hashlib.sha256(lines.encode()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--elf-dir", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    generate(parser.parse_args())
