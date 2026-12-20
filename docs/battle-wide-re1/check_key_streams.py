"""Exhaustive structural and native key-reader check of the six SP script archives.

A packed key is one authored update on one track, not a rendered frame.
Only counts and SHA-256 receipts are exported. No artwork or binary is written.
"""

import argparse
from collections import Counter
import hashlib
from pathlib import Path
import struct
import tempfile

from check_world import eq, write
from script_assets import ARCHIVES, Archive, require, resource, tracks
from test_key_streams import KeyReplay, stream


def scan_block(block, engines, stats, stamp, ops):
    parsed = resource(block, 0, len(block))
    stats["blocks"] += 1
    stats["groups"] += len(parsed.groups) - 1
    stats["items"] += len(parsed.items)
    stats["sequences"] += len(parsed.table) - 1
    stats["referenced"] += len({k for k, _ in parsed.items})
    plan = bytearray()
    for i, (a, b) in enumerate(zip(parsed.groups, parsed.groups[1:])):
        if a == b:
            stats["emptyGroups"] += 1
        for j, (index, repeat) in enumerate(parsed.items[a:b]):
            plan.extend(
                struct.pack("<4BI", i, j, index, repeat or 1, parsed.table[index])
            )
    for engine in engines:
        eq(
            engine.items(block, len(parsed.items)),
            bytes(plan),
            "group item and sequence",
        )
    stamp.update(plan)
    desc = bytearray()
    expected = bytearray()
    count = 0
    for seq, stop in zip(parsed.table, parsed.table[1:]):
        depths = []
        stats["maxNodes"] = max(stats["maxNodes"], block[seq])
        for index, offset, end in tracks(block, seq, stop):
            parent, kind, n = struct.unpack_from("<BBH", block, offset)
            require(n > 0, "track without a key")
            start = offset + 4
            if index < 0:
                stats["views"] += 1
            else:
                stats["nodes"] += 1
                stats["type" + str(kind)] += 1
                depth = depths[parent] + 1 if index else 0
                depths.append(depth)
                stats["depth"] = max(stats["depth"], depth)
                if index:
                    start += {128: 4, 129: 8, 130: 4, 131: 4}.get(kind, 0)
            desc.extend(struct.pack("<III", offset, start, end))
            count += n
            stream(block, start, end, expected, ops)
            eq(len(expected), count * 60, "header count vs next track offset")
            sizes = expected[60 * (count - n) + 2 : 60 * count : 60]
            stats["maxCommands"] = max(stats["maxCommands"], max(sizes))
            if max(sizes) > 8:
                stats["overEight"] += sum(size > 8 for size in sizes)
    stats["keys"] += count
    original = bytes(expected)
    for engine in engines:
        eq(
            engine.keys(block, desc, count),
            original,
            "every key, cursor and 52-byte sprite",
        )
    stamp.update(desc)
    stamp.update(original)


def scan_file(archive, i, engines):
    data = archive.read(i)
    source = hashlib.sha256()
    digest = hashlib.sha256()
    stats = Counter()
    ops = [0] * 256
    for bank, start, end in archive.resources(i, data):
        source.update(struct.pack("<III", bank, start, end))
        source.update(data[start:end])
        scan_block(data[start:end], engines, stats, digest, ops)
    require(
        stats["blocks"] or len(data) == 64 or (archive.name == "TRICMN" and not i),
        "unexpected empty segment",
    )
    keys = "blocks groups emptyGroups items sequences referenced nodes views maxNodes depth keys maxCommands overEight type128 type129 type130 type131 type132 type133"
    return dict(
        archive=archive.name,
        index=i,
        **{k: stats[k] for k in keys.split()},
        commands=sum(ops),
        codes=" ".join(f"{k}:{n}" for k, n in enumerate(ops) if n) or "-",
        source=source.hexdigest(),
        replay=digest.hexdigest(),
    )


def scan(names):
    rows = []
    with tempfile.TemporaryDirectory() as d:
        engines = [KeyReplay(d, level) for level in ("-O0", "-O2")]
        for name in names:
            archive = Archive(name)
            for i in range(ARCHIVES[name]):
                try:
                    rows.append(scan_file(archive, i, engines))
                except Exception as exc:
                    raise ValueError(f"{name} {i}") from exc
                if i % 100 == 0:
                    print(name, i, flush=True)
            block = rows[-ARCHIVES[name] :]
            print(
                name,
                len(block),
                {
                    k: sum(r[k] for r in block)
                    for k in ("blocks", "sequences", "keys", "commands")
                },
                flush=True,
            )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--archive", choices=list(ARCHIVES), nargs="+")
    args = parser.parse_args()
    write(args.out, scan(args.archive or ARCHIVES))
