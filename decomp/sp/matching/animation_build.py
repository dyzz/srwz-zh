"""Recompile just the battle animation objects and verify their two links."""

import argparse
from collections import defaultdict
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import re
import shutil
from struct import iter_unpack
import tempfile
from types import SimpleNamespace

import core_graph as cg
import match
import mwlink
from matrix import Profile
import record

A = match.HERE / "animation"
ROOTS = (match.HERE, match.BATTLE, A)
WINDOW = (0x2E89C0, 0x30F1F0)
BUILDS = {"b50": mwlink.B50, "b52": mwlink.B52}


def specs():
    layout = [
        r
        for r in match.specs(True)[0]
        if cg.CORE[0] <= int(r["address"], 0) < cg.CORE[1]
    ]
    layout.extend(match.rows(A / "layout.tsv"))
    tables = match.rows(match.BATTLE / "tables.tsv")
    if (A / "tables.tsv").exists():
        tables.extend(match.rows(A / "tables.tsv"))
    both = layout + tables
    if len(set(r["symbol"] for r in both)) != len(both):
        raise ValueError("duplicate animation symbol")
    for group in (layout, tables):
        group.sort(key=lambda r: int(r["address"], 0))
    seen = set()
    last = None
    for span in match.spans(layout):
        last = None
        for row in span:
            unit = row["unit"]
            if unit != last and unit in seen:
                raise ValueError("split animation translation unit: " + unit)
            seen.add(unit)
            last = unit
    return layout, tables


def source_digest(layout, tables):
    units = {r["unit"] for r in layout + tables}
    files = list(match.sources(ROOTS, units))
    files.extend(root / "symbols.ld" for root in ROOTS)
    h = hashlib.sha256()
    for path in sorted(files):
        h.update(path.relative_to(match.HERE).as_posix().encode() + b"\0")
        h.update(hashlib.sha256(path.read_bytes()).digest())
    h.update(json.dumps([layout, tables], sort_keys=True).encode())
    return h.hexdigest()


def imports_for(required, layout, tables):
    """Import only undefined references outside the verified allocations."""
    catalogue = match.linker_symbols(True) + (A / "symbols.ld").read_text()
    candidates = re.findall(r"(\w+)\s*=\s*(0x[0-9a-fA-F]+)", catalogue)
    candidates.extend((r["symbol"], r["address"]) for r in match.specs(True)[0])
    definitions = {r["symbol"]: int(r["address"], 0) for r in layout + tables}
    missing = (set(required) | {"_gp"}) - definitions.keys()
    ranges = list(map(match.span_bounds, match.spans(layout)))
    ranges += [
        (int(r["address"], 0), int(r["address"], 0) + int(r["size"])) for r in tables
    ]
    imports = {}
    for name, raw in candidates:
        addr = int(raw, 0)
        if name in definitions and definitions[name] != addr:
            raise ValueError("import disagrees with definition of " + name)
        if name in missing:
            if any(lo <= addr < hi for lo, hi in ranges):
                raise ValueError("absolute alias inside animation: " + name)
            if imports.setdefault(name, addr) != addr:
                raise ValueError("conflicting addresses for " + name)
    if imports.keys() != missing:
        raise ValueError(
            f"missing animation imports: {sorted(missing - imports.keys())}"
        )
    return "".join(f"{k} = {v:#x};\n" for k, v in sorted(imports.items()))


def dependencies(objects, layout, tables):
    undefined = {
        name
        for obj in objects
        for name, _, _, _, idx in mwlink.symbols(obj.read_bytes(), unit=obj.stem)
        if name and not idx
    }
    return imports_for(undefined, layout, tables)


def dedicated(text):
    """Which direct callees of the core have no other J or JAL in SP main?"""
    seen = defaultdict(list)
    for i, (op,) in enumerate(iter_unpack("<I", text[: cg.MAIN_END - cg.BASE])):
        if op >> 26 in (2, 3):
            seen[cg.direct_target(op)].append(cg.BASE + 4 * i)
    lo, hi = cg.CORE
    return {
        pc: sites
        for pc, sites in seen.items()
        if not lo <= pc < hi and all(lo <= site < hi for site in sites)
    }


def verify_calls(blob, text, layout, tables, imports):
    """Match each direct transfer to its own MW relocation, including tails."""
    syms = list(mwlink.symbols(blob, tables=tables))
    external = {
        name: int(addr, 0)
        for name, addr in re.findall(r"(\w+) = (0x[0-9a-f]+);", imports)
    }
    calls = {}
    for site, info in iter_unpack("<II", mwlink.section(blob, ".relMAIN")):
        if info & 255 == 4:
            if site in calls or info >> 8 >= len(syms):
                raise ValueError(f"invalid R_MIPS_26 at {site:#x}")
            calls[site] = syms[info >> 8]
    names = {int(r["address"], 0): r["symbol"] for r in layout}
    edges = []
    for row in layout:
        start = int(row["address"], 0)
        for site in range(start, start + int(row["size"]), 4):
            op = cg.word(text, site)
            if op >> 26 not in (2, 3):
                continue
            target = cg.direct_target(op)
            name, addr, size, kind, idx = calls.pop(
                site, (None, None, None, None, None)
            )
            if addr != target:
                raise ValueError(f"missing or wrong call relocation at {site:#x}")
            if target in names:
                if kind != 2 or not 0 < idx < 0xFF00 or names[target] != name:
                    raise ValueError(f"undefined animation call at {site:#x}")
            # MWLDPS2 assigns script symbols to MAIN too. They have no
            # type or size and must appear explicitly in the import list.
            elif size or kind or external.get(name) != target:
                raise ValueError(f"unexpected local definition at {site:#x}")
            edges.append(
                dict(
                    owner=row["address"],
                    site=hex(site),
                    op="jal" if op >> 26 == 3 else "j",
                    target=hex(target),
                    symbol=name,
                    scope="local" if target in names else "external",
                )
            )
    if calls:
        raise ValueError("extra animation call relocations")
    return edges


def verify_bounds(text, layout, ranges):
    reference = list(cg.extents(text, WINDOW))
    entries = [{"address": hex(pc), "size": n} for pc, n, _ in reference]
    proof = cg.window_proof(text, entries, layout, ranges, bounds=WINDOW)
    lo, hi = cg.CORE
    core = ranges[WINDOW[0]][lo - WINDOW[0] : hi - WINDOW[0]]
    if (
        cg.window_proof(text, cg.inventory(text, layout), layout, {lo: core})["sha256"]
        != cg.CORE_SHA256
    ):
        raise ValueError("battle core changed")
    callers = dedicated(text)
    for r in layout:
        pc = int(r["address"], 0)
        if lo <= pc < hi:
            continue
        end = (pc + int(r["size"]) + 15) & ~15
        if pc not in callers or next(cg.extents(text, (pc, end)))[1] != int(r["size"]):
            raise ValueError(f"unconfirmed animation helper at {pc:#x}")
    return proof


def build(args, original, layout, tables, stage):
    source = source_digest(layout, tables)
    text = original[0x980 : 0x980 + 0x3CAD80]
    units = sorted({r["unit"] for r in layout + tables})
    objects = [stage / (u + ".o") for u in units]
    options = SimpleNamespace(
        **asdict(Profile(BUILDS[args.compiler])),
        tools=args.tools,
        image=args.image,
        with_catalog=False,
    )
    match.compile_sources(options, stage, roots=ROOTS, units=set(units))
    if sorted(stage.glob("*.o")) != objects:
        raise ValueError("unexpected animation objects")
    imports = dependencies(objects, layout, tables)
    summary = link_objects(
        stage,
        options,
        original,
        text,
        layout,
        tables,
        objects,
        imports,
        source,
        verify_bounds,
    )
    if source != source_digest(*specs()):
        raise ValueError("animation sources changed during build")
    print(json.dumps(summary, indent=2))
    (stage / "receipt.json").write_text(json.dumps(summary, indent=2) + "\n")


def link_objects(
    stage, options, original, text, layout, tables, objects, imports, source, bounds
):
    """Verify isolated objects, then independently link and audit one edition."""
    (stage / "imports.ld").write_text(imports)
    isolated = {}
    for unit in (obj.stem for obj in objects):
        isolated.update(
            match.link(stage, unit, layout, tables, battle=True, imports=imports)
        )
    for name, group in [("report.tsv", layout), ("tables.tsv", tables)]:
        records = match.report(group, isolated, text)
        match.write_report(stage / name, records)
        for row in records:
            if row["status"] != "MATCH":
                raise ValueError(
                    f"{row['symbol']}: {row['status']} {row['first_difference']}"
                )
    if isolated:
        raise ValueError("unregistered isolated output")
    match.verify_joined(stage, layout, text, tables, battle=True, imports=imports)
    gnu = (stage / "joined.elf").read_bytes()
    ranges = match.joined_ranges(gnu, text, layout, tables)
    window = bounds(text, layout, ranges)
    (stage / "joined.lcf").write_text(mwlink.script(layout, tables, imports=imports))
    mwlink.link_native(options, stage, objects, "native.elf", entry="battle_drive")
    native = (stage / "native.elf").read_bytes()
    result = mwlink.audit(
        native, objects, layout, ranges, original, animation_tables=tables
    )
    record.check_native(
        text, stage / "native.elf", result, ranges, animation=(layout, tables)
    )
    edges = verify_calls(native, text, layout, tables, imports)
    match.write_report(stage / "calls.tsv", edges)
    return dict(
        compiler=options.compiler,
        reference_sha256=record.digest(original),
        source_sha256=source,
        objects=len(objects),
        gnu_sha256=record.digest(gnu),
        window=window,
        mw=result,
        calls_sha256=record.digest((stage / "calls.tsv").read_bytes()),
        imports_sha256=record.digest(imports.encode()),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--elf", type=Path)
    source.add_argument("--iso", type=Path)
    p.add_argument("--tools", type=Path, default=match.ROOT / "work/re1/match")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--image", default="sdg-mwcc-qemu")
    p.add_argument("--compiler", choices=BUILDS, default="b50")
    p.add_argument(
        "--save-objects",
        action="store_true",
        help="retain local .o files for relocation analysis",
    )
    args = p.parse_args()
    original = match.original_elf(args)
    layout, tables = specs()
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=match.ROOT / "work") as folder:
        stage = Path(folder)
        build(args, original, layout, tables, stage)
        if args.save_objects:
            (args.out / "objects").mkdir(exist_ok=True)
            for obj in stage.glob("*.o"):
                shutil.copyfile(obj, args.out / "objects" / obj.name)
        for name in (
            "joined.elf",
            "native.elf",
            "native.elf.xMAP",
            "joined.ld",
            "joined.lcf",
            "imports.ld",
            "report.tsv",
            "tables.tsv",
            "calls.tsv",
            "receipt.json",
        ):
            shutil.copyfile(stage / name, args.out / name)


if __name__ == "__main__":
    main()
