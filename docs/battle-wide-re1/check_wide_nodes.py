"""Audit matrix choices in authored actor/shadow keys, before visibility tests."""

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
import hashlib
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

from check_world import eq
from entry_control import write
from script_assets import ARCHIVES, Archive, require, resource, tracks
from test_key_streams import KeyReplay, stream

DOC = Path(__file__).resolve().parent
KINDS = (128, 129, 130, 131)
ROUTES = ("parent", "scene", "switch", "nested", "custom", "slot")


@dataclass
class Track:
    bank: int
    sequence: int
    node: int
    kind: int
    offset: int
    category: str
    keys: bytes
    referenced: bool

    @property
    def role(self):
        return "actor" if self.kind < 130 else "shadow"


def classify(header, keys):
    # project15 is reached only at the parent branch. Its halfword
    # comparison also requires parent ID zero, type 0x80 or 0x82.
    parent, kind, _, side, member = struct.unpack_from("<BBHBB", header)
    require(kind in KINDS and keys and len(keys) % 60 == 0, "actor/shadow keys")
    if kind in (129, 131):
        return "custom"
    if parent:
        return "nested"
    if side >= 2 or member >= 4:
        return "slot"
    scene = [bool(b & 64) for b in keys[8 + 30 :: 60]]
    if all(scene):
        return "scene"
    return "switch" if any(scene) else "parent"


def block_tracks(block, origin, bank, engines):
    parsed = resource(block, 0, len(block))
    used = {index for index, repeat in parsed.items}
    meta = []
    table = bytearray()
    expected = bytearray()
    commands = [0] * 256
    for seq, (start, stop) in enumerate(zip(parsed.table, parsed.table[1:])):
        for node, offset, end in tracks(block, start, stop):
            if node <= 0 or block[offset + 1] not in KINDS:
                continue
            _, kind, count = struct.unpack_from("<BBH", block, offset)
            begin = offset + (12 if kind == 129 else 8)
            table.extend(struct.pack("<III", offset, begin, end))
            pos = len(expected)
            stream(block, begin, end, expected, commands)
            eq(len(expected) - pos, count * 60, "decoded keys")
            meta.append((seq, node, offset, kind, pos, len(expected)))
    if not meta:
        return
    # Validate the stateful decode (including inherited flag bits) with
    # the independent model before using it to interpret the branches.
    for engine in engines:
        actual = engine.keys(block, table, len(expected) // 60)
        eq(actual, bytes(expected), "actor/shadow key images")
    for seq, node, offset, kind, start, end in meta:
        keys = actual[start:end]
        state = classify(block[offset : offset + 8], keys)
        yield Track(bank, seq, node, kind, origin + offset, state, keys, seq in used)


def decode(archive, index, engines, baseline):
    data = archive.read(index)
    h = hashlib.sha256()
    nodes = {}
    for bank, a, b in archive.resources(index, data):
        h.update(struct.pack("<III", bank, a, b))
        h.update(data[a:b])
        for r in block_tracks(data[a:b], a, bank, engines):
            require(r.offset not in nodes, "overlapping script tracks")
            nodes[r.offset] = r
    eq(h.hexdigest(), baseline["source"], "RE1-S script blocks")
    kinds = Counter(r.kind for r in nodes.values())
    for kind in KINDS:
        eq(kinds[kind], int(baseline[f"type{kind}"]), "RE1-S actor/shadow count")
    return nodes


def sources():
    with (DOC / "key-streams.csv").open() as f:
        return {(r["archive"], int(r["index"])): r for r in csv.DictReader(f)}


def scan():
    refs = sources()
    rows = []
    switches = []
    with TemporaryDirectory() as d:
        engines = [KeyReplay(d, level) for level in ("-O0", "-O2")]
        for name, size in ARCHIVES.items():
            asset = Archive(name)
            counts = Counter()
            for i in range(size):
                nodes = decode(asset, i, engines, refs[name, i])
                if not nodes:
                    continue
                c = Counter((n.role, n.category) for n in nodes.values())
                counts.update(c)
                partition = {
                    r + "_" + k: c[r, k] for r in ("actor", "shadow") for k in ROUTES
                }
                rows.append(
                    dict(
                        archive=name,
                        index=i,
                        tracks=len(nodes),
                        referenced=sum(n.referenced for n in nodes.values()),
                        **partition,
                    )
                )
                for n in nodes.values():
                    if n.category != "switch":
                        continue
                    bits = [
                        (
                            struct.unpack_from("<H", n.keys, p)[0],
                            int(bool(n.keys[p + 38] & 64)),
                        )
                        for p in range(0, len(n.keys), 60)
                    ]
                    changed = [
                        f"{time}/{value}"
                        for j, (time, value) in enumerate(bits)
                        if not j or bits[j - 1][1] != value
                    ]
                    switches.append(
                        dict(
                            archive=name,
                            index=i,
                            bank=n.bank,
                            sequence=n.sequence,
                            node=n.node,
                            kind=n.kind,
                            offset=hex(n.offset),
                            referenced=int(n.referenced),
                            time_flag=" ".join(changed),
                        )
                    )
            print(name, sum(counts.values()), dict(counts))
    return {"wide-nodes.csv": rows, "wide-switches.csv": switches}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as d:
        for filename, rows in scan().items():
            result = Path(d) / filename
            write(result, rows)
            target = DOC / filename
            if args.write:
                target.write_bytes(result.read_bytes())
            else:
                eq(result.read_bytes(), target.read_bytes(), filename)
            print(filename, len(rows), hashlib.sha256(result.read_bytes()).hexdigest())
