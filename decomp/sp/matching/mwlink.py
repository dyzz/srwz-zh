"""Cross-check RE1-B with MWLDPS2 and audit its retained MIPS relocations."""

import argparse
import collections
import dataclasses
import hashlib
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
from types import SimpleNamespace

import match
import tags
from matrix import Profile
from core_graph import SCENE_TABLE, local_switch, scenes
from menu_graph import BASE, TABLE, inspect_menu
from world_graph import WORLD_TABLE, stages

# b22 is distributed here without mwldps2. Label that control as a mixed pair.
B22 = "mwcps2-3.0b22-020926"
B38 = "mwcps2-3.0b38-030307"
B50 = match.DEFAULT_COMPILER
B52 = "mwcps2-3.0b52-030722"
PAIRS = [(B50, B50), (B52, B52), (B50, B38), (B38, B38), (B22, B38)]


def script(layout, tables, *, battle=False, imports=None):
    # Assign only span starts, leaving function alignment to the linker.
    symbols = match.linker_symbols(battle) if imports is None else imports
    symbols = re.sub(r"PROVIDE\((.*)\);", r"\1;", symbols)
    lines = [
        "MEMORY {",
        f"  MAIN (RWX) : ORIGIN = {BASE:#x}, LENGTH = 0x00000000",
        "}",
        "SECTIONS {",
        symbols,
        ".main_application :",
        "{",
    ]
    for group in match.spans(layout):
        lines.append("  . = " + group[0]["address"] + ";")
        for unit in dict.fromkeys(row["unit"] for row in group):
            lines.append(f"  {unit}.o(.text)")
    for row in tables:
        lines.append("  . = " + row["address"] + ";")
        lines.append(f"  {row['unit']}.o(.{row['section']})")
    return "\n".join([*lines, "} > MAIN", "}", ""])


def section(blob, key):
    ((pos, size),) = (
        (offset, n)
        for name, _, _, _, offset, n in match.elf_sections(blob)
        if name == key
    )
    data = blob[pos : pos + size]
    if len(data) != size:
        raise ValueError("truncated " + key)
    return data


def local_key(name, addr, size, tables):
    """Find the owner of an MWCC local object in the linked image."""
    owners = []
    for row in tables:
        start = int(row["address"], 0)
        if start <= addr and addr + size <= start + int(row["size"]):
            owners.append(row["unit"])
    if len(owners) != 1 or not size:
        raise ValueError(f"ambiguous MW local {name} at {addr:#x}")
    return owners[0] + "::" + name


def symbols(blob, *, unit=None, tables=None):
    names = section(blob, ".strtab")
    for i, addr, size, info, _, index in struct.iter_unpack(
        "<IIIBBH", section(blob, ".symtab")
    ):
        name = names[i : names.index(b"\0", i)].decode()
        # @NN is numbered inside the translation unit. In particular, RE1-L
        # emits @299 in both cue_speaker and settings. Qualify only defined
        # STB_LOCAL / STT_OBJECT entries. Output REL indices then identify
        # the same scoped object as the original input REL indices.
        if info == 1 and index and name.startswith("@"):
            if unit is not None:
                name = unit + "::" + name
            elif tables is not None:
                name = local_key(name, addr, size, tables)
        yield name, addr, size, info & 15, index


def pair_halves(records):
    """These MWCC objects emit one HI16 immediately followed by its LO16 in REL
    order. Instruction scheduling can place unrelated words between the two PCs.
    Reject other pairing schemes instead of guessing the addend.
    """
    pending = None
    for pc, kind, symbol, raw in records:
        if pending is not None:
            if kind != 6 or pending[2] != symbol:
                raise ValueError(f"unpaired HI16 at {pending[0]:#x}")
            yield (*pending, raw & 0xFFFF)
            pending = None
        elif kind == 6:
            raise ValueError(f"unpaired LO16 at {pc:#x}")
        if kind == 5:
            pending = (pc, kind, symbol, raw)
        else:
            yield pc, kind, symbol, raw, 0
    if pending is not None:
        raise ValueError(f"unpaired HI16 at {pending[0]:#x}")


def input_relocs(obj, final, *, unit):
    """Locate input REL entries by section index, including repeated .rodata."""
    sections = list(match.elf_sections(obj))
    shoff = struct.unpack_from("<I", obj, 32)[0]
    stride = struct.unpack_from("<H", obj, 46)[0]
    syms = list(symbols(obj, unit=unit))
    bases = {}
    for name, addr, _, kind, index in syms:
        if index and kind in (1, 2):
            base = final[name] - addr
            if bases.setdefault(index, base) != base:
                raise ValueError(f"object section moved within {name}")
    for i, (name, kind, _, _, offset, size) in enumerate(sections):
        if kind != 9:
            continue
        index = struct.unpack_from("<I", obj, shoff + i * stride + 28)[0]
        _, _, flags, _, start, extent = sections[index]
        if not flags & 2:  # MW debug categories are not loaded.
            continue
        records = []
        for pos, info in struct.iter_unpack("<II", obj[offset : offset + size]):
            if pos & 3 or pos + 4 > extent:
                raise ValueError(f"invalid {name} offset {pos:#x}")
            raw = struct.unpack_from("<I", obj, start + pos)[0]
            records.append((bases[index] + pos, info & 255, syms[info >> 8][0], raw))
        yield from pair_halves(records)


def relocated(kind, raw, target, gp, low=0):
    """Expected linked word for the five encodings in this sample, including REL addends."""
    if kind == 2:  # R_MIPS_32, including offsets into functions for switch cases
        return (target + raw) & 0xFFFFFFFF
    if kind == 4:  # R_MIPS_26
        if raw >> 26 not in (2, 3) or target & 3 or target >= 0x10000000:
            raise ValueError("unexpected J/JAL relocation")
        return raw + (target >> 2)
    if kind == 5 and raw >> 26 == 15:  # R_MIPS_HI16
        # The signed low addend can move a field past the 0x8000 boundary.
        # For example, active_battle + 0x34c8 needs 0x69 instead of 0x68.
        addend = ((raw & 0xFFFF) << 16) + (low & 0x7FFF) - (low & 0x8000)
        high = ((target + addend + 0x8000) >> 16) & 0xFFFF
        return (raw & 0xFFFF0000) | high
    if kind == 6:  # R_MIPS_LO16
        return (raw & 0xFFFF0000) | ((raw + target) & 0xFFFF)
    if kind == 7:  # R_MIPS_GPREL16
        delta = target - gp + (raw & 0x7FFF) - (raw & 0x8000)
        if -32768 <= delta < 32768:
            return (raw & 0xFFFF0000) | (delta & 0xFFFF)
    raise ValueError(f"unsupported relocation {kind} to {target:#x}")


def audit(blob, objects, layout, ranges, original, *, animation_tables=None):
    """Compare MW output against GNU output verified against the selected ELF."""
    ((start, data),) = (
        (addr, blob[pos : pos + size])
        for name, kind, flags, addr, pos, size in match.elf_sections(blob)
        if kind == 1 and flags & 2 and name == "MAIN"
    )
    if start != BASE or blob[36:40] != original[36:40]:
        raise ValueError("unexpected MW image base or MIPS flags")
    if tags.comment(blob) != tags.comment(original):
        raise ValueError("linker comment differs from reference")
    gp = struct.unpack_from("<I", section(original, ".reginfo"), 20)[0]
    animation = animation_tables is not None
    tables = (
        animation_tables
        if animation
        else match.specs(any(r["symbol"] == "battle_tick" for r in layout))[1]
    )
    syms = list(symbols(blob, tables=tables))
    final = {n: a for n, a, *_ in syms}
    funcs = {n: (a, s) for n, a, s, kind, _ in syms if kind == 2}
    if funcs != {r["symbol"]: (int(r["address"], 0), int(r["size"])) for r in layout}:
        raise ValueError("MW function addresses or sizes differ")
    if "battle_tick" in funcs:
        definitions = {n: (a, s) for n, a, s, kind, idx in syms if kind == 1 and idx}
        for row in tables if animation else match.battle_objects(tables):
            if row["symbol"].endswith("_cases"):
                continue
            expected = int(row["address"], 0), int(row["size"])
            if definitions.get(row["symbol"]) != expected:
                raise ValueError("MW data address or size differs for " + row["symbol"])
    if len(final) != len(syms):
        names = collections.Counter(s[0] for s in syms)
        raise ValueError(
            f"duplicate MW symbols: {[k for k, v in names.items() if v > 1]}"
        )
    if (
        final["_gp"] != gp
        or struct.unpack_from("<I", section(blob, ".reginfo"), 20)[0] != gp
    ):
        raise ValueError("GP mismatch")
    prev = 0
    for addr, expected in sorted(ranges.items()):
        at = addr - start
        status, why = match.compare(addr, expected, addr, data[at : at + len(expected)])
        if status != "MATCH":
            raise ValueError(f"MW {status} {why}")
        if at < prev or any(data[prev:at]):
            raise ValueError(f"unexpected data before {addr:#x}")
        prev = at + len(expected)
    if any(data[prev:]):
        raise ValueError("unexpected data after final table")

    out = {}
    for site, info in struct.iter_unpack("<II", section(blob, ".relMAIN")):
        if site in out:
            raise ValueError(f"duplicate MW relocation at {site:#x}")
        out[site] = (info & 255, syms[info >> 8][0])
    handlers, edges = ([], []) if animation else inspect_menu(data, layout)
    for edge in edges:
        pc = int(edge["site"], 0)
        if out.get(pc) != (4, edge["callee"]):
            raise ValueError(f"unresolved menu edge at {pc:#x}")
    names = {a: n for n, (a, _) in funcs.items()}
    for i, dest in enumerate(handlers):
        if out.get(TABLE + i * 4) != (2, names[dest]):
            raise ValueError(f"handler relocation {i}")
    if not animation and out.get(TABLE + 64) != (2, "view_frame"):
        raise ValueError("input frame relocation")
    if animation and ("viewer_tick" in final or "battle_drive" not in funcs):
        raise ValueError("unexpected animation entry")
    addresses = None
    if animation:
        addresses = {r["symbol"]: int(r["address"], 0) for r in layout + tables}
    if "battle_tick" in funcs:
        graph = stages(data, addresses)
        table = addresses["world_cases"] if animation else WORLD_TABLE
        for op in range(51):
            if out.get(table + op * 4) != (2, "battle_tick"):
                raise ValueError(f"world switch relocation {op}")
        for op, (label, target) in graph.items():
            kind, symbol = out.get(label, (0, ""))
            if (
                kind != 4
                or final.get(symbol) != target
                or (target in names and symbol != names[target])
            ):
                raise ValueError(f"world JAL relocation {op}")
    if "tick_scene" in funcs:
        table = addresses["scene_cases"] if animation else SCENE_TABLE
        for op, (label, target) in scenes(data, addresses).items():
            if out.get(table + op * 4) != (2, "tick_scene"):
                raise ValueError(f"scene switch relocation {op}")
            kind, symbol = out.get(label, (0, ""))
            if (
                kind != 4
                or final.get(symbol) != target
                or (target in names and symbol != names[target])
            ):
                raise ValueError(f"scene JAL relocation {op}")
    # Local case labels have an R_MIPS_32 addend relative to the containing
    # function. Require every word, even when two cases share a destination.
    if "battle_tick" in funcs:
        for table in tables if animation else match.rows(match.BATTLE / "tables.tsv"):
            if not table["symbol"].endswith("_cases"):
                continue
            addr = int(table["address"], 0)
            size = int(table["size"])
            edge = out.get(addr)
            if not edge or edge[0] != 2 or edge[1] not in funcs:
                raise ValueError(f"missing local switch relocation at {addr:#x}")
            owner = edge[1]
            if not any(
                r["symbol"] == owner and r["unit"] == table["unit"] for r in layout
            ):
                raise ValueError(f"wrong switch owner at {addr:#x}")
            local_switch(data, addr, size, *funcs[owner])
            for pc in range(addr, addr + size, 4):
                if out.get(pc) != edge:
                    raise ValueError(f"wrong switch relocation at {pc:#x}")
    counts = collections.Counter()
    for obj in objects:
        for pc, kind, name, raw, low in input_relocs(
            obj.read_bytes(), final, unit=obj.stem
        ):
            if out.pop(pc, None) != (kind, name):
                raise ValueError(f"MW relocation record mismatch at {pc:#x}")
            word = struct.unpack_from("<I", data, pc - BASE)[0]
            if relocated(kind, raw, final[name], gp, low) != word:
                raise ValueError(f"MW relocation result mismatch at {pc:#x}")
            counts[kind] += 1
            if kind == 4 and name in funcs:
                counts["internal"] += 1
    if out:
        raise ValueError(f"{len(out)} MW relocations without input")
    return dict(
        functions=len(funcs),
        regions=len(ranges),
        checked_bytes=sum(map(len, ranges.values())),
        r32=counts[2],
        r26=counts[4],
        hi16=counts[5],
        lo16=counts[6],
        gprel16=counts[7],
        internal_r26=counts["internal"],
        menu_sites=len(edges),
        gp=hex(gp),
        same_comment=True,
        result="MATCH",
        elf_sha256=hashlib.sha256(blob).hexdigest(),
    )


def link_native(options, stage, objects, name, *, entry="viewer_tick"):
    match.checked(
        (options.tools / options.compiler / "mwldps2.exe").read_bytes(),
        tags.LINKERS[options.compiler],
        "mwldps2",
    )
    subprocess.run(
        [
            *match.container_prefix(options, stage),
            'entry="$1"; shift; '
            "qemu-i386 /wibo /cc/mwldps2.exe -nodead -nostdlib -sdatathreshold 2 "
            '-main "$entry" -map -o "$@"',
            "link",
            entry,
            name,
            "joined.lcf",
            *(p.name for p in objects),
        ],
        check=True,
    )


def run(args, original, compiler, linkers):
    layout, tables = match.specs(args.battle)
    text = original[0x980 : 0x980 + 0x3CAD80]
    opt = Profile(compiler, zero_based=compiler in (B22, B38))
    options = SimpleNamespace(
        **dataclasses.asdict(opt),
        tools=args.tools,
        image=args.image,
        with_catalog=False,
        battle=args.battle,
    )
    units = sorted({r["unit"] for r in layout + tables})
    with tempfile.TemporaryDirectory(dir=match.ROOT / "work") as folder:
        stage = Path(folder)
        objects = [stage / (u + ".o") for u in units]
        match.compile_sources(options, stage)
        match.verify_joined(stage, layout, text, tables, battle=args.battle)
        ranges = match.joined_ranges(
            (stage / "joined.elf").read_bytes(), text, layout, tables
        )
        (stage / "joined.lcf").write_text(script(layout, tables, battle=args.battle))
        for linker in linkers:
            options.compiler = linker
            name = compiler[-6:] + "-" + linker[-6:] + ".elf"
            link_native(options, stage, objects, name)
            report = audit(
                (stage / name).read_bytes(), objects, layout, ranges, original
            )
            for f in (name, name + ".xMAP", "joined.lcf"):
                shutil.copyfile(stage / f, args.out / f)
            print(compiler, linker, report, flush=True)
            yield dict(
                compiler=compiler,
                linker_from=linker,
                zero_based=opt.zero_based,
                **report,
            )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--elf", type=Path)
    source.add_argument("--iso", type=Path)
    p.add_argument("--tools", type=Path, default=match.ROOT / "work/re1/match")
    p.add_argument("--out", type=Path, default=match.ROOT / "work/re1/mwlink")
    p.add_argument("--image", default="sdg-mwcc-qemu")
    p.add_argument("--battle", action="store_true", help="include the battle engine")
    variants = p.add_mutually_exclusive_group()
    variants.add_argument(
        "--paired", action="store_true", help="build b50 and b52 with their own linkers"
    )
    variants.add_argument(
        "--all",
        action="store_true",
        help="also check the alternate compiler/linker pairs",
    )
    args = p.parse_args()
    original = match.original_elf(args)
    args.out.mkdir(parents=True, exist_ok=True)
    pairs = PAIRS if args.all else PAIRS[:2] if args.paired else PAIRS[:1]
    results = []
    for compiler in dict.fromkeys(c for c, _ in pairs):
        results.extend(
            run(args, original, compiler, [ld for c, ld in pairs if c == compiler])
        )
    match.write_report(args.out / "mwlink.tsv", results)


if __name__ == "__main__":
    main()
