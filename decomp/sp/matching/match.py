"""Compile SP functions and compare their relocated code with SLPS_259.20."""

import argparse
import csv
import hashlib
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from core_graph import CORE
from menu_graph import inspect_menu
from world_graph import stages

HERE = Path(__file__).resolve().parent
BATTLE = HERE / "battle"
ROOT = HERE.parents[2]
PREFIX = "mipsel-linux-gnu-"
ELF_SHA = "9c345c4a19e7abd791b00af707fe1f44086da6b1b21b8a4344a5872b307c5101"
DEFAULT_COMPILER = "mwcps2-3.0b50-030527"
WIBO_SHA = "2575d3b0a2f408b2c2b0850db56f1af5d005a138394a6774eba77b6708ecc304"


def checked(data, digest, name):
    actual = hashlib.sha256(data).hexdigest()
    if actual != digest:
        raise ValueError(f"{name} SHA256 {actual}, expected {digest}")
    return data


def original_elf(args, *, member_name="SLPS_259.20", expected=ELF_SHA):
    if args.iso:
        sys.path.insert(0, str(ROOT / "tools"))
        from srwz.iso9660 import member_map, scan_iso9660

        member = member_map(scan_iso9660(args.iso))[member_name]
        with args.iso.open("rb") as f:
            f.seek(member.extent_lba * 2048)
            data = f.read(member.size)
    else:
        data = args.elf.read_bytes()
    return checked(data, expected, member_name)


def reference(args):
    # Section 4 in this exact stripped executable.
    return original_elf(args)[0x980 : 0x980 + 0x3CAD80]


def container_prefix(args, stage):
    cc = args.tools.resolve() / args.compiler
    wibo = args.tools.resolve() / "wibo-i686"
    record = next(
        r for r in rows(HERE / "toolchains.tsv") if r["build"] == args.compiler
    )
    checked((cc / "mwccps2.exe").read_bytes(), record["compiler_sha256"], "mwccps2")
    dll = next(p for p in cc.iterdir() if p.name.lower() == "lmgr326b.dll")
    checked(dll.read_bytes(), record["lmgr326b_sha256"], "LMGR326B")
    checked(wibo.read_bytes(), WIBO_SHA, "wibo")
    return [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt",
        "no-new-privileges",
        "--tmpfs",
        "/tmp",
        "-e",
        "HOME=/tmp",
        "-v",
        f"{cc}:/cc:ro",
        "-v",
        f"{wibo}:/wibo:ro",
        "-v",
        f"{stage}:/build",
        "-w",
        "/build",
        "--entrypoint",
        "sh",
        args.image,
        "-ec",
    ]


def sources(roots, units=None):
    for root in roots:
        for src in [*root.glob("*.c"), *root.glob("*.cpp"), *root.glob("*.h")]:
            if units is None or src.suffix == ".h" or src.stem in units:
                yield src


def compile_sources(
    args, stage, *, survey=False, roots=None, units=None, mainline=False
):
    if roots is None:
        roots = [HERE, BATTLE] if getattr(args, "battle", False) else [HERE]
    for src in sources(roots, units):
        if (stage / src.name).exists():
            raise ValueError(f"duplicate source: {src.name}")
        shutil.copyfile(src, stage / src.name)
    if getattr(args, "zero_based", False):
        # A source-only control for separating switch lowering from toolchain identity.
        subprocess.run(
            ["patch", "-s", "-p0", "-i", str(HERE / "controls/switch-base.patch")],
            cwd=stage,
            check=True,
        )
    if getattr(args, "with_focus", False):
        for name in ("focus_set.c", "focus_arrows.c"):
            shutil.copyfile(HERE / "controls" / name, stage / name)
    if args.with_catalog:
        shutil.copyfile(HERE / "controls/catalog.c", stage / "catalog.c")
    print(
        f"{args.compiler} -sdatathreshold {args.sdata} -O{args.opt} "
        f"propagation={args.propagation} intrinsics={args.intrinsics} "
        f"C++ depth={args.depth} exceptions={args.exceptions} "
        f"zero_based={getattr(args, 'zero_based', False)}",
        flush=True,
    )
    subprocess.run(
        [
            *container_prefix(args, stage),
            """
            opt="$1" size="$2" depth="$3" exceptions="$4" mode="$5" survey="$6" intrinsics="$7"
            edition="$8"
            for f in *.c *.cpp; do
              [ -f "$f" ] || continue
              set -- -nostdinc -sdatathreshold "$size" "$opt"
              if [ "$edition" = mainline ]; then set -- "$@" -DSRWZ_MAINLINE=1; fi
              case "$intrinsics" in
                on) set -- "$@" -opt intrinsics ;;
                off) set -- "$@" -opt nointrinsics ;;
              esac
              case "$mode" in
                default) set -- "$@" -DSP_DEFAULT_PROPAGATION=1 ;;
                off) set -- "$@" -flag no-opt_propagation ;;
              esac
              case "$f" in
                *.cpp)
                  set -- "$@" -Cpp_exceptions "$exceptions"
                  if [ "$depth" != "default" ]; then set -- "$@" -inline "level=$depth"; fi ;;
              esac
              if ! qemu-i386 /wibo /cc/mwccps2.exe "$@" -c "$f" -o "${f%.*}.o" > "$f.log" 2>&1; then
                if [ "$survey" != yes ]; then cat "$f.log"; exit 1; fi
                touch "${f%.*}.failed"
              fi
            done""",
            "compile",
            "-O" + args.opt,
            str(args.sdata),
            str(args.depth),
            args.exceptions,
            args.propagation,
            "yes" if survey else "no",
            args.intrinsics,
            "mainline" if mainline else "sp",
        ],
        check=True,
    )


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f, delimiter="\t"))


def specs(battle=False):
    """Preserve the frozen RE1-B reproducer while extending the joint build."""
    layout = rows(HERE / "layout.tsv")
    tables = rows(HERE / "tables.tsv")
    if battle:
        layout += rows(BATTLE / "layout.tsv")
        tables += rows(BATTLE / "tables.tsv")
        for group in (layout, tables):
            group.sort(key=lambda r: int(r["address"], 0))
        if len({r["symbol"] for r in layout + tables}) != len(layout) + len(tables):
            raise ValueError("duplicate registered symbol")
    return layout, tables


def linker_symbols(battle=False):
    symbols = (HERE / "symbols.ld").read_text()
    if battle:
        # A callee imported by the frozen menu build can now have a real
        # definition. Do not let an absolute assignment mask that definition.
        emitted = {r["symbol"]: r["address"] for r in rows(BATTLE / "layout.tsv")}
        kept = []
        for line in symbols.splitlines(keepends=True):
            name, _, value = line.partition(" = ")
            if name not in emitted:
                kept.append(line)
            elif value.strip() != emitted[name] + ";":
                raise ValueError("address changed for " + name)
        symbols = "".join(kept) + (BATTLE / "symbols.ld").read_text()
    return symbols


def data_sections(tables):
    """One output section per compilation unit and kind, in object file order."""
    for row in tables:
        kind = row["section"]
        unit = row["unit"]
        yield f".{kind}.{unit} {row['address']} : {{ {unit}.o(.{kind}) }}"


def battle_objects(tables):
    """Named data shared by battle units. Case tables are linker-local."""
    battle_units = {r["unit"] for r in rows(BATTLE / "tables.tsv")}
    return [
        r
        for r in tables
        if r["unit"] in battle_units and not r["symbol"].endswith("_cases")
    ]


def section_bytes(stage, elf, section):
    dest = elf + section + ".bin"
    subprocess.run(
        [PREFIX + "objcopy", "-O", "binary", "-j", section, elf, dest],
        cwd=stage,
        check=True,
    )
    return (stage / dest).read_bytes()


def table_bytes(stage, elf, tables):
    if not tables:
        return
    dump = subprocess.check_output(
        [PREFIX + "objdump", "-h", elf], cwd=stage, text=True
    )
    locations = {}
    for line in dump.splitlines():
        fields = line.split()
        if fields and fields[0].isdigit():
            locations[fields[1]] = int(fields[3], 16)
    for row in tables:
        section = f".{row['section']}.{row['unit']}"
        yield (
            row["symbol"],
            (
                locations.get(section, 0),
                section_bytes(stage, elf, section) if section in locations else b"",
            ),
        )


def link(stage, unit, layout, tables, *, survey=False, battle=False, imports=None):
    group = [r for r in layout if r["unit"] == unit]
    data = [r for r in tables if r["unit"] == unit]
    base = int(group[0]["address"], 0) if group else 0
    # Link each translation unit independently so oversized candidates cannot
    # overwrite neighbouring code. Cross-unit calls use the original addresses.
    script = linker_symbols(battle) if imports is None else imports
    for r in layout:
        if r["unit"] != unit:
            script += f"{r['symbol']} = {r['address']};\n"
    if battle:
        # Only the isolated comparison needs addresses for other units' data.
        # Both joint builds must resolve these objects from their definitions.
        for r in battle_objects(tables) if imports is None else tables:
            if r["symbol"].endswith("_cases"):
                continue
            if r["unit"] != unit:
                script += f"PROVIDE({r['symbol']} = {r['address']});\n"
    if imports is None and unit != "dispatch":
        script += "menu_handlers = 0x4a0970;\nviewer_input = 0x4a09b0;\n"
    script += f"SECTIONS {{ .text {base:#x} : {{ *(.text) }}\n"
    script += "\n".join(data_sections(data)) + "\n}\n"
    (stage / f"{unit}.ld").write_text(script)
    elf = unit + ".elf"
    subprocess.run(
        [PREFIX + "ld", "-EL", "-T", unit + ".ld", unit + ".o", "-o", elf],
        cwd=stage,
        stderr=subprocess.PIPE if survey else None,
        check=True,
    )
    symbols = text_symbols(stage, elf)
    if symbols.keys() != {r["symbol"] for r in group}:
        raise ValueError(f"unexpected symbols in {unit}: {symbols}")
    yield from table_bytes(stage, elf, data)
    if not group:
        return
    code = section_bytes(stage, elf, ".text")
    for name, (addr, size) in symbols.items():
        start = addr - base
        if start < 0 or not size or start + size > len(code):
            raise ValueError(name)
        yield name, (addr, code[start : start + size])


def text_symbols(stage, elf):
    nm = subprocess.check_output(
        [PREFIX + "nm", "-S", "--defined-only", elf], cwd=stage, text=True
    )
    symbols = {}
    for line in nm.splitlines():
        fields = line.split()
        if len(fields) == 4 and fields[2] in ("t", "T"):
            addr, size, _, name = fields
            symbols[name] = (int(addr, 16), int(size, 16))
    return symbols


def spans(layout):
    """Group neighbours separated only by natural 16-byte function alignment."""
    groups = []
    end = None
    for row in layout:
        addr = int(row["address"], 0)
        if end is None or addr != ((end + 15) & ~15):
            groups.append([])
        groups[-1].append(row)
        end = addr + int(row["size"])
    return groups


def span_bounds(group):
    """Include final alignment for the historic core or a declared aligned end.

    Earlier partial receipts end at their final return delay slot. A fully
    reconstructed section must also reproduce its trailing alignment bytes.
    """
    start = int(group[0]["address"], 0)
    end = int(group[-1]["address"], 0) + int(group[-1]["size"])
    if (start == CORE[0] and ((end + 15) & ~15) == CORE[1]) or group[-1].get(
        "align_end"
    ) == "16":
        end = (end + 15) & ~15
    return start, end


def elf_sections(data):
    """Read an ELF32 LE section table, including unnamed sections in the SP file."""
    if len(data) < 52 or data[:6] != b"\x7fELF\x01\x01":
        raise ValueError("expected ELF32 LE")
    offset = struct.unpack_from("<I", data, 32)[0]
    stride, count, names = struct.unpack_from("<HHH", data, 46)
    if stride < 40 or not 0 < names < count or offset + count * stride > len(data):
        raise ValueError("invalid ELF section table")
    records = [
        struct.unpack_from("<10I", data, offset + stride * i) for i in range(count)
    ]

    def extract(pos, size):
        if pos + size > len(data):
            raise ValueError("truncated section")
        return data[pos : pos + size]

    strings = extract(*records[names][4:6])
    for i, kind, flags, addr, pos, size, *_ in records:
        if i >= len(strings) or b"\0" not in strings[i:]:
            raise ValueError("invalid section name")
        name = strings[i:].split(b"\0", 1)[0].decode()
        yield name, kind, flags, addr, pos, size


def joined_ranges(image, text, layout, tables):
    """Inspect each allocated section separately. Never fill holes from the reference."""
    expected = {}
    for group in spans(layout):
        start, end = span_bounds(group)
        expected[f".text.{start:x}"] = (start, end - start)
    for t in tables:
        key = f".{t['section']}.{t['unit']}"
        if key in expected:
            raise ValueError(f"duplicate output section {key}")
        expected[key] = (int(t["address"], 0), int(t["size"]))
    result = {}
    for name, kind, flags, addr, pos, size in elf_sections(image):
        if not flags & 2 or size == 0:
            continue
        if name not in expected or kind != 1 or addr in result:
            raise ValueError(f"unexpected allocated section {name}")
        start, length = expected.pop(name)
        original = text[start - 0x100000 : start - 0x100000 + length]
        generated = image[pos : pos + size]
        if len(original) != length or len(generated) != size:
            raise ValueError(f"truncated {name}")
        status, where = compare(start, original, addr, generated)
        if status != "MATCH":
            raise ValueError(f"joined {name} {status} {where}")
        result[start] = generated
    if expected:
        raise ValueError(f"missing joined sections {sorted(expected)}")
    return result


def verify_joined(stage, layout, text, tables, *, battle=False, imports=None):
    """Resolve calls between units from real definitions and check padding too."""
    script = [linker_symbols(battle) if imports is None else imports, "SECTIONS {"]
    ranges = []
    objects = []
    for group in spans(layout):
        start, end = span_bounds(group)
        ranges.append((start, end))
        script.append(f".text.{start:x} {start:#x} : {{")
        for unit in dict.fromkeys(r["unit"] for r in group):
            objects.append(unit + ".o")
            script.append(f"  {unit}.o(.text)")
        if end > int(group[-1]["address"], 0) + int(group[-1]["size"]):
            script.append("  . = ALIGN(16);")
        script.append("}")
    script.extend(data_sections(tables))
    for row in tables:
        obj = row["unit"] + ".o"
        if obj not in objects:
            objects.append(obj)
    script.append("}")
    (stage / "joined.ld").write_text("\n".join(script) + "\n")
    subprocess.run(
        [PREFIX + "ld", "-EL", "-T", "joined.ld", *objects, "-o", "joined.elf"],
        cwd=stage,
        check=True,
    )
    expected = {r["symbol"]: (int(r["address"], 0), int(r["size"])) for r in layout}
    if text_symbols(stage, "joined.elf") != expected:
        raise ValueError("joined function addresses or sizes differ")
    joined_ranges((stage / "joined.elf").read_bytes(), text, layout, tables)
    if battle:
        addresses = {r["symbol"]: int(r["address"], 0) for r in layout + tables}
        graph = stages(text, addresses if imports is not None else None)
        names = {int(r["address"], 0): r["symbol"] for r in layout}
        write_report(
            stage / "world.tsv",
            [
                dict(op=op, label=hex(label), entry=hex(pc), symbol=names.get(pc, "-"))
                for op, (label, pc) in graph.items()
            ],
        )
    print(
        f"Joined {len(objects)} objects, {len(ranges)} spans,",
        sum(end - start for start, end in ranges),
        "bytes including alignment,",
        sum(int(t["size"]) for t in tables),
        "data bytes: MATCH",
    )


def compare(addr, original, actual_addr, generated):
    if actual_addr != addr:
        return "ADDRESS", f"{actual_addr:#x}"
    if original == generated:
        return "MATCH", "-"
    for i, (a, b) in enumerate(zip(original, generated)):
        if a != b:
            return "DIFF", f"{addr + i:#x} {a:02x}->{b:02x}"
    if len(original) != len(generated):
        return "SIZE", f"{addr + min(len(original), len(generated)):#x}"
    return "MATCH", "-"


def report(layout, built, text):
    end = 0
    result = []
    for r in layout:
        addr, size = int(r["address"], 0), int(r["size"])
        start = addr - 0x100000
        if (
            addr < end
            or start < 0
            or size <= 0
            or start + size > len(text)
            or addr & 3
            or ("section" not in r and size & 3)
        ):
            raise ValueError(r)
        end = addr + size
        original = text[start : start + size]
        actual, code = built.pop(r["symbol"])
        status, diff = compare(addr, original, actual, code)
        result.append(
            dict(
                **r,
                compiled=len(code),
                status=status,
                first_difference=diff,
                original_sha256=hashlib.sha256(original).hexdigest(),
                compiled_sha256=hashlib.sha256(code).hexdigest(),
            )
        )
    return result


def write_report(path, result):
    with path.open("w") as f:
        writer = csv.DictWriter(
            f, fieldnames=result[0].keys(), delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(result)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--elf", type=Path)
    source.add_argument("--iso", type=Path)
    p.add_argument("--tools", type=Path, default=ROOT / "work/re1/match")
    p.add_argument("--image", default="sdg-mwcc-qemu")
    p.add_argument(
        "--battle",
        action="store_true",
        help="include the battle engine in the RE1-B link",
    )
    p.add_argument(
        "--compiler",
        choices=sorted({r["build"] for r in rows(HERE / "toolchains.tsv")}),
        default=DEFAULT_COMPILER,
    )
    p.add_argument("--depth", choices=["default", *map(str, range(1, 9))], default="5")
    p.add_argument(
        "--intrinsics",
        choices=("default", "on", "off"),
        default="default",
        help="override the intrinsic expansion setting implied by -O",
    )
    p.add_argument(
        "--propagation",
        choices=("local", "default", "off"),
        default="local",
        help="clear_position only (local), MWCC default everywhere, or disabled globally",
    )
    p.add_argument("--exceptions", choices=("on", "off"), default="off")
    p.add_argument("--sdata", type=int, choices=range(9), default=2)
    p.add_argument(
        "--opt", choices=["2,p", "3", "3,s", "3,p", "4", "4,s", "4,p"], default="4,p"
    )
    p.add_argument(
        "--zero-based",
        action="store_true",
        help="rebase the four non-zero-minimum switches in temporary source copies",
    )
    p.add_argument(
        "--with-focus",
        action="store_true",
        help="also link the three focus callback controls",
    )
    p.add_argument(
        "--with-catalog",
        action="store_true",
        help="also test the independent 0x2f3eb0 loop probe",
    )
    p.add_argument("--out", type=Path, default=ROOT / "work/re1/matching-result")
    p.add_argument(
        "--strict",
        action="store_true",
        help="require every function to match and verify the combined link with alignment",
    )
    args = p.parse_args()
    text = reference(args)
    layout, tables = specs(args.battle)
    _, edges = inspect_menu(text, layout)
    if args.with_catalog:
        layout.extend(rows(HERE / "controls/layout.tsv"))
    if args.with_focus:
        layout.extend(rows(HERE / "controls/focus.tsv"))
    if args.with_catalog or args.with_focus:
        layout.sort(key=lambda r: int(r["address"], 0))
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "work") as tmp:
        stage = Path(tmp)
        compile_sources(args, stage)
        built = {}
        for unit in sorted({r["unit"] for r in layout + tables}):
            built.update(link(stage, unit, layout, tables, battle=args.battle))
        result = report(layout, built, text)
        data = report(tables, built, text)
        if built:
            raise ValueError(f"unexpected symbols: {list(built)}")
        for r in result + data:
            print(
                r["symbol"],
                r["size"],
                r["compiled"],
                r["status"],
                r["first_difference"],
            )
        if args.strict and all(r["status"] == "MATCH" for r in result + data):
            verify_joined(stage, layout, text, tables, battle=args.battle)
            if args.battle:
                shutil.copyfile(stage / "world.tsv", args.out / "world.tsv")
        for elf in stage.glob("*.elf"):
            shutil.copyfile(elf, args.out / elf.name)
    write_report(args.out / "menu-calls.tsv", edges)
    write_report(args.out / "report.tsv", result)
    write_report(args.out / "tables.tsv", data)
    print(f"{sum(r['status'] == 'MATCH' for r in data)}/{len(data)} data sections")
    matched = {r["symbol"] for r in result if r["status"] == "MATCH"}
    print(
        f"{len(matched)}/{len(result)} functions,",
        sum(int(r["size"]) for r in result if r["status"] == "MATCH"),
        "/",
        sum(int(r["size"]) for r in result),
        "bytes",
    )
    print("Menu: 16 dispatch entries, 277 direct calls to 110 registered functions")
    current = {r["symbol"]: r for r in result + data}
    expected = rows(HERE / "baseline.tsv") + rows(HERE / "data-baseline.tsv")
    if args.battle:
        expected += rows(BATTLE / "baseline.tsv") + rows(BATTLE / "data-baseline.tsv")
    for old in expected:
        new = current.get(old["symbol"])
        if not new or any(
            new[k] != old[k] for k in ("address", "size", "original_sha256")
        ):
            sys.exit(f"reference range changed: {old['symbol']}")
        if old["status"] == "MATCH" and new["status"] != "MATCH":
            sys.exit(f"regression: {old['symbol']}")
    return int(args.strict and any(r["status"] != "MATCH" for r in result + data))


if __name__ == "__main__":
    sys.exit(main())
