"""Read the two local SP discs in place. Cache only the required battle members."""

import csv
import hashlib
import json
import struct
from pathlib import Path

from capture_menu import V4
from replay import F
from script_assets import (
    ARCHIVES,
    JP,
    Archive,
    decode_production,
    member_map,
    scan_iso9660,
    words,
)
from srwz.gunleon_sprite import repair_animation

from common import R, guard


def prepare_assets(path):
    path.mkdir(exist_ok=True, parents=True)
    members = member_map(scan_iso9660(JP))
    old = {(int(r["index"]), r["archive"]): r["source"] for r in csvs2()}
    with JP.open("rb") as iso:

        def read(part, at=0, n=None):
            m = members["BTL/" + part]
            iso.seek(m.extent_lba * 2048 + at)
            return iso.read(m.size if n is None else n)

        for x in ("SIBG", "SIPI", "SIRB", "SIWP"):
            (path / (x + ".BIN")).write_bytes(read(x + ".BIN"))
        manifest = []
        for i, name in enumerate(
            ["SRVC", "TWP", "TBG", "TRB", "TCI", "TBA", "TICI", "TRICMN"], 18
        ):
            guard()
            archive = Archive(name) if name in ARCHIVES else None
            seg = read(name + ".SEG")
            o = words(seg, 0, len(seg) // 4)
            n = 0
            intervals = (
                [(0, o[2]), *zip(o[2:], o[3:])] if name == "TRICMN" else zip(o, o[1:])
            )
            for j, (lo, hi) in enumerate(intervals):
                cached = F / "raw" / f"{name}{j:04}"
                p = path / f"{i}-{lo}.dat"
                sha = old.get((j, name)) if name != "TRICMN" else None
                data = read(name + ".BIN", lo, hi - lo)
                if name not in ("TRICMN", "SRVC"):
                    data = decode_production(data).output
                if cached.exists() and cached.read_bytes() == data:
                    if not p.exists():
                        p.symlink_to(cached.resolve())
                    n += 1
                elif not p.exists():
                    p.write_bytes(data)
                assert p.read_bytes() == data
                h = hashlib.sha256(data).hexdigest()
                if sha:
                    hh = hashlib.sha256()
                    for bank, s, e in archive.resources(j, data):
                        hh.update(struct.pack("<III", bank, s, e))
                        hh.update(data[s:e])
                    assert hh.hexdigest() == sha, (name, j, hh.hexdigest(), sha)
                manifest.append([i, name, j, lo, hi, p.stat().st_size, h])
            print(i, name, len(o) - 1, n, flush=True)
        (path / "meta.json").write_text(json.dumps(manifest))


def csvs2():
    return list(csv.DictReader((R / "docs/battle-wide-re1/key-streams.csv").open()))


def original_match(source, folder):
    folder.mkdir(exist_ok=True)
    members = member_map(scan_iso9660(V4))
    prior = member_map(scan_iso9660(JP))
    with V4.open("rb") as v, JP.open("rb") as j:

        def read(f, index, name, off=0, size=None):
            m = index["BTL/" + name]
            f.seek(m.extent_lba * 2048 + off)
            return f.read(size if size is not None else m.size)

        for name in ("SIBG", "SIPI", "SIRB", "SIWP"):
            p = folder / (name + ".BIN")
            data = read(v, members, p.name)
            assert data == (source / p.name).read_bytes()
            if not p.exists():
                p.write_bytes(data)
        manifest = []
        different = []
        table = json.loads((source / "meta.json").read_bytes())
        for name in dict.fromkeys(r[1] for r in table):
            guard()
            seg = name + ".SEG"
            blob = name + ".BIN"
            assert read(v, members, seg) == read(j, prior, seg)
            for i, part, n, lo, hi, size, h in table:
                if part != name:
                    continue
                p = folder / f"{i}-{lo}.dat"
                q = source / p.name
                a = read(v, members, blob, lo, hi - lo)
                assert hashlib.sha256(q.read_bytes()).hexdigest() == h
                if a != read(j, prior, blob, lo, hi - lo):
                    if name == "TWP":
                        a = decode_production(a).output
                        assert a == repair_animation(q.read_bytes())
                    else:
                        assert name in ("TRICMN", "SRVC")
                    different.append([i, n, h, hashlib.sha256(a).hexdigest()])
                    if not p.exists():
                        p.write_bytes(a)
                    assert p.read_bytes() == a
                    h = hashlib.sha256(a).hexdigest()
                    size = len(a)
                elif not p.exists():
                    p.symlink_to(q.resolve())
                assert hashlib.sha256(p.read_bytes()).hexdigest() == h
                manifest.append([i, part, n, lo, hi, size, h])
    (folder / "meta.json").write_text(json.dumps(manifest))
    (folder / "changed.json").write_text(json.dumps(different))
    from collections import Counter

    print(Counter(i for i, *_ in different))


if __name__ == "__main__":
    prepare_assets(Path("media"))
    original_match(Path("media"), Path("v4media"))
