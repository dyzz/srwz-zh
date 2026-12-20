"""Jointly rebuild the battle setup and animation code of all three discs."""

import argparse
from dataclasses import asdict
from functools import partial
import hashlib
import json
from pathlib import Path
import re
import shutil
from struct import iter_unpack
import tempfile
from types import SimpleNamespace

import animation_build as ab
import core_graph as cg
import mainline_build as z
import match
from matrix import Profile
import mwlink
from record import digest

V = match.ROOT / "decomp/battle/setup"
ED = (*z.EDITIONS, "sp")
LIMITS = dict(original=0x30AB80, best=0x30AF50, sp=0x3110D0)
CALLERS = dict(original=0x2589EC, best=0x258DAC, sp=0x25EBFC)
GROUPS = {"z": tuple(z.EDITIONS), "sp": ("sp",)}
UNIT = "map_setup"
PRODUCTS = (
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
)


def reference(folder, key):
    if key == "sp":
        data = match.original_elf(SimpleNamespace(iso=None, elf=folder / "sp.elf"))
        return data, data[0x980 : 0x980 + 0x3CAD80]
    return z.reference(SimpleNamespace(elf_dir=folder, iso_dir=None), key)


def base(key):
    if key == "sp":
        return ab.specs()
    return z.specs(key)


def window(key):
    return ab.WINDOW if key == "sp" else z.EDITIONS[key].window


def source_digest(key):
    header = ab.source_digest(*ab.specs()) if key == "sp" else z.source_digest()
    h = hashlib.sha256(bytes.fromhex(header))
    for name in (
        "map_setup.c",
        "map_setup.h",
        "layout.tsv",
        "tables.tsv",
        "imports.tsv",
    ):
        h.update(name.encode() + b"\0")
        h.update(hashlib.sha256((V / name).read_bytes()).digest())
    return h.hexdigest()


def settings(key):
    layout, tables = base(key)
    released = window(key)
    cursor = released[1]
    for file, rows in (("layout", layout), ("tables", tables)):
        for item in match.rows(V / (file + ".tsv")):
            record = dict(
                unit=item["unit"],
                symbol=item["symbol"],
                address=item[key],
                size=item["sp_size" if key == "sp" else "size"],
            )
            addr, size = int(record["address"], 0), int(record["size"])
            if (
                item["unit"] != UNIT
                or addr % 16
                or size <= 0
                or size % 4
                or not re.fullmatch(r"\w+", item["symbol"])
            ):
                raise ValueError("invalid preparation layout")
            if file == "layout":
                if addr != cursor:
                    raise ValueError("non-contiguous battle setup")
                cursor = (addr + size + 15) & ~15
            else:
                record["section"] = item["section"]
            rows.append(record)
    # The final JR delay slot is followed by one word of natural alignment.
    for r in layout:
        r["align_end"] = "16" if r is layout[-1] else ""
    tables.sort(key=lambda r: int(r["address"], 0))
    if (
        cursor != LIMITS[key]
        or len({r["symbol"] for r in layout + tables}) != len(layout) + len(tables)
        or (released[0], cursor)
        not in [match.span_bounds(g) for g in match.spans(layout)]
    ):
        raise ValueError("incomplete animation and setup layout")
    return layout, tables


def imports_for(key, objects, layout, tables):
    """No imports may override an animation definition, even by alias."""
    roots = base(key)
    obj = next(o for o in objects if o.stem == UNIT)
    previous = [o for o in objects if o != obj]
    old = (
        ab.dependencies(previous, *roots)
        if key == "sp"
        else z.imports_for(key, previous, *roots)
    )
    symbols = {r["symbol"] for r in layout + tables}
    required = {
        n for n, _, _, _, idx in mwlink.symbols(obj.read_bytes()) if n and not idx
    }
    if required & symbols != {"init_battle_info", "select_animation_mode"}:
        raise ValueError("missing or unexpected link to animation")
    externals = {n: int(v, 0) for n, v in re.findall(r"(\w+) = (0x[0-9a-f]+);", old)}
    extra = set()
    for r in match.rows(V / "imports.tsv"):
        n = r["symbol"]
        if not re.fullmatch(r"\w+", n) or n in externals or n in symbols:
            raise ValueError("duplicate preparation import: " + n)
        extra.add(n)
        externals[n] = int(r[key], 0)
    if required - symbols != extra:
        raise ValueError("incorrect preparation imports")
    areas = [match.span_bounds(g) for g in match.spans(layout)]
    areas += [
        (int(r["address"], 0), int(r["address"], 0) + int(r["size"])) for r in tables
    ]
    for n, addr in externals.items():
        if n in symbols or any(lo <= addr < hi for lo, hi in areas):
            raise ValueError("import inside animation: " + n)
    return "".join(f"{n} = {addr:#x};\n" for n, addr in sorted(externals.items()))


def verify_window(text, layout, ranges, *, key):
    """Require two adjacent setup calls in the map handler and all reachable bodies."""
    lo, start = window(key)
    hi = LIMITS[key]
    entries = [dict(address=hex(pc), size=n) for pc, n, _ in cg.extents(text, (lo, hi))]
    proof = cg.window_proof(text, entries, layout, ranges, bounds=(lo, hi))
    ends = cg.MAIN_END if key == "sp" else z.EDITIONS[key].main_end
    funcs = {int(r["address"], 0): r["symbol"] for r in layout}
    owners = {
        a: p
        for r in layout
        if r["unit"] == UNIT
        for p in [int(r["address"], 0)]
        for a in range(p, p + int(r["size"]), 4)
    }
    edges = {p: set() for p in set(owners.values())}
    inbound = []
    calls = internal = 0
    for i, (op,) in enumerate(iter_unpack("<I", memoryview(text)[: ends - cg.BASE])):
        pc = cg.BASE + 4 * i
        if op >> 26 not in (2, 3):
            if pc in owners and op & 0xFC00003F == 9:
                raise ValueError("unexpected indirect setup call")
            continue
        dest = cg.direct_target(op)
        if start <= dest < hi and dest not in edges:
            raise ValueError("branch into setup body")
        if pc in owners:
            calls += 1
            internal += int(dest in edges)
            if dest in edges:
                edges[owners[pc]].add(dest)
        elif start <= dest < hi:
            if op >> 26 != 3:
                raise ValueError("unexpected tail entry")
            inbound.append((pc, dest))
    if [(p, funcs[d]) for p, d in inbound] != [
        (CALLERS[key], "begin_battle_setup"),
        (CALLERS[key] + 8, "prepare_animation"),
    ]:
        raise ValueError("different setup entry sites")
    pending = [d for _, d in inbound]
    seen = set()
    while pending:
        pc = pending.pop()
        if pc not in seen:
            pending.extend(edges[pc] - seen)
            seen.add(pc)
    if seen != edges.keys():
        raise ValueError("unreachable battle setup code")
    body = sum(int(r["size"]) for r in layout if r["unit"] == UNIT)
    proof["setup"] = dict(
        start=hex(start),
        end=hex(hi),
        size=hi - start,
        body=body,
        padding=hi - start - body,
        functions=len(seen),
        calls=calls,
        internal=internal,
        map_sites=[hex(p) for p, d in inbound],
        sha256=digest(text[start - cg.BASE : hi - cg.BASE]),
    )
    return proof


def build(
    args,
    *,
    specs=settings,
    fingerprint=source_digest,
    dependencies=imports_for,
    verify=verify_window,
    extra_roots=(),
):
    options = SimpleNamespace(
        **asdict(Profile(ab.BUILDS[args.compiler])),
        tools=args.tools,
        image=args.image,
        with_catalog=False,
    )
    if args.out.exists() and any(args.out.iterdir()):
        raise ValueError("use a fresh output folder")
    args.out.mkdir(parents=True, exist_ok=True)
    for tag, editions in GROUPS.items():
        key = editions[0]
        layout, tables = specs(key)
        units = {r["unit"] for r in layout}
        source = fingerprint(key)
        roots = z.ROOTS if tag == "z" else ab.ROOTS
        with tempfile.TemporaryDirectory(dir=match.ROOT / "work") as tmp:
            stage = Path(tmp)
            match.compile_sources(
                options,
                stage,
                roots=(*roots, V, *extra_roots),
                units=units,
                mainline=tag == "z",
            )
            objs = sorted(stage.glob("*.o"))
            if {p.stem for p in objs} != units:
                raise ValueError("missing or unexpected animation units")
            obj_hash = z.object_hash(objs)
            store = args.out / (tag + "-objects")
            store.mkdir()
            for p in objs:
                shutil.copyfile(p, store / p.name)
            for edition in editions:
                original, text = reference(args.elf_dir, edition)
                layout, tables = specs(edition)
                imports = dependencies(edition, objs, layout, tables)
                result = ab.link_objects(
                    stage,
                    options,
                    original,
                    text,
                    layout,
                    tables,
                    objs,
                    imports,
                    source,
                    partial(verify, key=edition),
                )
                if source != fingerprint(edition) or z.object_hash(objs) != obj_hash:
                    raise ValueError("setup inputs changed during the build")
                result.update(edition=edition, object_sha256=obj_hash)
                out = args.out / edition
                out.mkdir()
                for f in PRODUCTS:
                    shutil.copyfile(stage / f, out / f)
                (out / "receipt.json").write_text(json.dumps(result, indent=2) + "\n")
                print(edition, result["window"]["setup"], result["mw"], flush=True)


def options(description):
    p = argparse.ArgumentParser(description=description)
    p.add_argument("--elf-dir", type=Path, required=True)
    p.add_argument("--tools", type=Path, default=match.ROOT / "work/re1/match")
    p.add_argument("--image", default="sdg-mwcc-qemu")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--compiler", choices=ab.BUILDS, required=True)
    return p.parse_args()


if __name__ == "__main__":
    build(options(__doc__))
