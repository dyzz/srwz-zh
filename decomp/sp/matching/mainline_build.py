"""Build the original Z and The Best battle engine from the same MWCC objects."""

import argparse
from collections import defaultdict
from dataclasses import asdict, dataclass
from functools import partial
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import tempfile
from types import SimpleNamespace

import animation_build as ab
import core_graph as cg
import match
from matrix import Profile
import mwlink

Z = match.ROOT / "decomp/z/matching"
ROOTS = (*ab.ROOTS, Z)


@dataclass(frozen=True)
class Edition:
    member: str
    sha256: str
    size: int
    main_end: int
    window: tuple[int, int]


# Section 4 mixes code and data. The direct-call census stops at the aligned
# end of the main code, after the last return and delay slot before the data.
EDITIONS = {
    "original": Edition(
        "SLPS_258.87",
        "6c4c81c4e5aa3db1f52d70b8183ce11c01fc6b265ae4d53fa4d6a657c5019b50",
        0x34BC80,
        0x3F55B0,
        (0x2E2DC0, 0x308CF0),
    ),
    "best": Edition(
        "SLPS_732.70",
        "3a3dcd48565d826de04718b227b59184db28f0cd969f594c77dfd2f12492f5bb",
        0x34C480,
        0x3F5D30,
        (0x2E3190, 0x3090C0),
    ),
}


def reference_options(parser):
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--iso-dir", type=Path, help="original.iso and best.iso")
    source.add_argument("--elf-dir", type=Path, help="original.elf and best.elf")


def reference(args, key):
    spec = EDITIONS[key]
    source = SimpleNamespace(
        iso=args.iso_dir / (key + ".iso") if args.iso_dir else None,
        elf=args.elf_dir / (key + ".elf") if args.elf_dir else None,
    )
    blob = match.original_elf(source, member_name=spec.member, expected=spec.sha256)
    _, kind, flags, base, pos, size = list(match.elf_sections(blob))[4]
    if (kind, flags, base, pos, size) != (1, 7, cg.BASE, 0x1A80, spec.size):
        raise ValueError("unexpected section 4 in " + spec.member)
    return blob, blob[pos : pos + size]


def specs(key):
    """One shared layout. Only symbol addresses change between the two links."""

    def table(filename):
        rows = []
        for r in match.rows(Z / filename):
            row = dict(
                unit=r["unit"], symbol=r["symbol"], address=r[key], size=r["size"]
            )
            if "section" in r:
                row["section"] = r["section"]
            rows.append(row)
        return rows

    layout, tables = table("layout.tsv"), table("tables.tsv")
    symbols = set()
    for rows in [layout, tables]:
        limit = cg.BASE
        for r in rows:
            addr, size = int(r["address"], 0), int(r["size"])
            if (
                r["symbol"] in symbols
                or addr < limit
                or size <= 0
                or (addr | size) & 3
                or not re.fullmatch(r"\w+", r["unit"])
                or r.get("section", "data") not in ("data", "rodata")
            ):
                raise ValueError("invalid mainline layout: " + r["symbol"])
            symbols.add(r["symbol"])
            limit = addr + size
    units = set()
    for group in match.spans(layout):
        last = None
        for r in group:
            if r["unit"] != last:
                last = r["unit"]
                if last in units:
                    raise ValueError("split mainline unit: " + last)
                units.add(last)
    if (
        "battle_drive" not in symbols
        or "viewer_tick" in symbols
        or any(r["unit"] not in units for r in tables)
        or EDITIONS[key].window not in list(map(match.span_bounds, match.spans(layout)))
    ):
        raise ValueError("unexpected mainline scope")
    return layout, tables


def source_files():
    units = {r["unit"] for r in match.rows(Z / "layout.tsv")}
    files = list(match.sources(ROOTS, units))
    c = [p for p in files if p.suffix != ".h"]
    if len(c) != len(units) or {p.stem for p in c if p.suffix == ".c"} != units:
        raise ValueError("missing or duplicate mainline unit")
    return files


def source_digest():
    h = hashlib.sha256(b"SRWZ_MAINLINE=1\0")
    for p in sorted(
        [*source_files(), Z / "layout.tsv", Z / "tables.tsv", Z / "imports.tsv"]
    ):
        h.update(p.relative_to(match.ROOT).as_posix().encode() + b"\0")
        h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


def imports_for(key, objects, layout, tables):
    """Require precisely the external references. No absolute local overrides."""
    required = {"_gp"}
    for obj in objects:
        for name, _, _, _, idx in mwlink.symbols(obj.read_bytes(), unit=obj.stem):
            if name and not idx:
                required.add(name)
    required -= {r["symbol"] for r in layout + tables}
    spans = list(map(match.span_bounds, match.spans(layout)))
    spans += [
        (int(r["address"], 0), int(r["address"], 0) + int(r["size"])) for r in tables
    ]
    imports = {}
    for row in match.rows(Z / "imports.tsv"):
        name, addr = row["symbol"], int(row[key], 0)
        if name in imports or not re.fullmatch(r"\w+", name):
            raise ValueError("bad import: " + name)
        if any(lo <= addr < hi for lo, hi in spans):
            raise ValueError("mainline alias inside linked object: " + name)
        imports[name] = addr
    if set(imports) != required:
        raise ValueError(
            f"mainline import set differs: {sorted(set(imports) ^ required)}"
        )
    return "".join(f"{k} = {v:#x};\n" for k, v in sorted(imports.items()))


def census(spec, text, layout):
    """Verify both the entry census and reachability from non-animation callers."""
    lo, hi = spec.window
    if (
        len(text) != spec.size
        or cg.word(text, spec.main_end - 16) != 0x03E00008
        or any(text[spec.main_end - cg.BASE - 8 : spec.main_end - cg.BASE])
    ):
        raise ValueError("unexpected end of main code")
    extent = {int(r["address"], 0): int(r["size"]) for r in layout}
    inside = {p for p in extent if lo <= p < hi}
    helpers = extent.keys() - inside
    owners = {
        p: start for start, n in extent.items() for p in range(start, start + n, 4)
    }
    refs = defaultdict(list)
    for i, (word,) in enumerate(
        struct.iter_unpack("<I", memoryview(text)[: spec.main_end - cg.BASE])
    ):
        if word >> 26 in (2, 3):
            refs[cg.direct_target(word)].append(cg.BASE + 4 * i)
        elif word & 0xFC00003F == 9 and cg.BASE + 4 * i in owners:
            raise ValueError("unexpected indirect battle call")
    if {v for v in refs if lo <= v < hi} != inside:
        raise ValueError("mainline direct entry set differs")
    dedicated = {
        pc
        for pc, sites in refs.items()
        if pc not in inside and all(lo <= site < hi for site in sites)
    }
    if dedicated != helpers:
        raise ValueError("mainline helper set differs")
    for pc in helpers:
        end = (pc + extent[pc] + 15) & ~15
        if next(cg.extents(text, (pc, end)))[1] != extent[pc]:
            raise ValueError(f"helper extent differs at {pc:#x}")
    edges = defaultdict(set)
    inbound = []
    for target in extent:
        for site in refs[target]:
            if site in owners:
                edges[owners[site]].add(target)
            elif lo <= site < hi:
                raise ValueError("source in padding")
            else:
                inbound.append((site, target))
    pending = [t for _, t in inbound]
    visited = set()
    while pending:
        pc = pending.pop()
        if pc not in visited:
            visited.add(pc)
            pending.extend(edges[pc] - visited)
    if visited != set(extent):
        raise ValueError("unreachable battle functions")
    return [dict(site=hex(s), target=hex(t)) for s, t in sorted(inbound)]


def verify_bounds(text, layout, ranges, *, spec):
    entries = [
        {"address": hex(pc), "size": n} for pc, n, _ in cg.extents(text, spec.window)
    ]
    proof = cg.window_proof(text, entries, layout, ranges, bounds=spec.window)
    proof["inbound"] = census(spec, text, layout)
    return proof


def object_hash(objects):
    h = hashlib.sha256()
    for obj in sorted(objects):
        h.update(obj.name.encode() + b"\0")
        h.update(hashlib.sha256(obj.read_bytes()).digest())
    return h.hexdigest()


def build(args):
    refs = {k: reference(args, k) for k in EDITIONS}
    source = source_digest()
    units = {r["unit"] for r in match.rows(Z / "layout.tsv")}
    options = SimpleNamespace(
        **asdict(Profile(ab.BUILDS[args.compiler])),
        tools=args.tools,
        image=args.image,
        with_catalog=False,
    )
    if args.out.exists() and any(args.out.iterdir()):
        raise ValueError("output directory is not empty")
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=match.ROOT / "work") as folder:
        stage = Path(folder)
        match.compile_sources(options, stage, roots=ROOTS, units=units, mainline=True)
        objects = sorted(stage.glob("*.o"))
        if {p.stem for p in objects} != units:
            raise ValueError("unexpected mainline objects")
        initial = object_hash(objects)
        store = args.out / "objects"
        store.mkdir()
        for obj in objects:
            shutil.copyfile(obj, store / obj.name)
        for key, spec in EDITIONS.items():
            original, text = refs[key]
            layout, tables = specs(key)
            imports = imports_for(key, objects, layout, tables)
            result = ab.link_objects(
                stage,
                options,
                original,
                text,
                layout,
                tables,
                objects,
                imports,
                source,
                partial(verify_bounds, spec=spec),
            )
            if object_hash(objects) != initial or source_digest() != source:
                raise ValueError("mainline sources or objects changed during link")
            result.update(edition=key, object_sha256=initial)
            out = args.out / key
            out.mkdir()
            for filename in (
                "joined.elf",
                "joined.ld",
                "native.elf",
                "native.elf.xMAP",
                "joined.lcf",
                "imports.ld",
                "report.tsv",
                "tables.tsv",
                "calls.tsv",
                "world.tsv",
            ):
                shutil.copyfile(stage / filename, out / filename)
            (out / "receipt.json").write_text(json.dumps(result, indent=2) + "\n")
            print(key, result["window"]["sha256"], result["mw"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    reference_options(parser)
    parser.add_argument("--tools", type=Path, default=match.ROOT / "work/re1/match")
    parser.add_argument("--image", default="sdg-mwcc-qemu")
    parser.add_argument("--compiler", choices=ab.BUILDS, required=True)
    parser.add_argument("--out", type=Path, required=True)
    build(parser.parse_args())


if __name__ == "__main__":
    main()
