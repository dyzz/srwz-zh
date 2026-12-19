"""Compile SP functions and compare their relocated code with SLPS_259.20."""

import argparse
import csv
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PREFIX = "mipsel-linux-gnu-"
ELF_SHA = "9c345c4a19e7abd791b00af707fe1f44086da6b1b21b8a4344a5872b307c5101"
CC_SHA = "c894c769efbce7938f7c334ee408e6e3c1fae2da033e02cbdecfe9f88210f236"
WIBO_SHA = "2575d3b0a2f408b2c2b0850db56f1af5d005a138394a6774eba77b6708ecc304"


def checked(data, digest, name):
    actual = hashlib.sha256(data).hexdigest()
    if actual != digest:
        raise ValueError(f"{name} SHA256 {actual}, expected {digest}")
    return data


def reference(args):
    if args.iso:
        sys.path.insert(0, str(ROOT / "tools"))
        from srwz.iso9660 import member_map, scan_iso9660

        member = member_map(scan_iso9660(args.iso))["SLPS_259.20"]
        with args.iso.open("rb") as f:
            f.seek(member.extent_lba * 2048)
            data = f.read(member.size)
    else:
        data = args.elf.read_bytes()
    # Section 4 in this exact stripped executable.
    return checked(data, ELF_SHA, "SLPS_259.20")[0x980 : 0x980 + 0x3CAD80]


def compile_sources(args, stage):
    cc = args.tools.resolve() / "mwcps2-3.0.3-020716"
    wibo = args.tools.resolve() / "wibo-i686"
    checked((cc / "mwccps2.exe").read_bytes(), CC_SHA, "mwccps2")
    checked(wibo.read_bytes(), WIBO_SHA, "wibo")
    for src in [*HERE.glob("*.c"), HERE / "sp.h"]:
        shutil.copyfile(src, stage / src.name)
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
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
            'for f in *.c; do qemu-i386 /wibo /cc/mwccps2.exe -nostdinc -sdatathreshold 0 -O3 -c "$f" -o "${f%.c}.o"; done',
        ],
        check=True,
    )


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f, delimiter="\t"))


def link(stage, unit, layout):
    group = [r for r in layout if r["unit"] == unit]
    base = int(group[0]["address"], 0)
    # Link each translation unit independently so oversized candidates cannot
    # overwrite neighbouring code. Cross-unit calls use the original addresses.
    script = (HERE / "symbols.ld").read_text()
    for r in layout:
        if r["unit"] != unit:
            script += f"{r['symbol']} = {r['address']};\n"
    script += f"SECTIONS {{ .text {base:#x} : {{ *(.text) }} }}\n"
    (stage / f"{unit}.ld").write_text(script)
    elf = unit + ".elf"
    subprocess.run(
        [PREFIX + "ld", "-EL", "-T", unit + ".ld", unit + ".o", "-o", elf],
        cwd=stage,
        check=True,
    )
    nm = subprocess.check_output(
        [PREFIX + "nm", "-S", "--defined-only", elf], cwd=stage, text=True
    )
    symbols = {}
    for line in nm.splitlines():
        fields = line.split()
        if len(fields) == 4 and fields[2] in ("t", "T"):
            addr, size, _, name = fields
            symbols[name] = (int(addr, 16), int(size, 16))
    if symbols.keys() != {r["symbol"] for r in group}:
        raise ValueError(f"unexpected symbols in {unit}: {symbols}")
    subprocess.run(
        [PREFIX + "objcopy", "-O", "binary", "-j", ".text", elf, unit + ".bin"],
        cwd=stage,
        check=True,
    )
    code = (stage / (unit + ".bin")).read_bytes()
    for name, (addr, size) in symbols.items():
        start = addr - base
        if start < 0 or not size or start + size > len(code):
            raise ValueError(name)
        yield name, (addr, code[start : start + size])


def compare(addr, original, actual_addr, generated):
    if actual_addr != addr:
        return "ADDRESS", f"{actual_addr:#x}"
    for i, (a, b) in enumerate(zip(original, generated)):
        if a != b:
            return "DIFF", f"{addr + i:#x} {a:02x}->{b:02x}"
    if len(original) != len(generated):
        return "SIZE", f"{addr + min(len(original), len(generated)):#x}"
    return "MATCH", "-"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--elf", type=Path)
    source.add_argument("--iso", type=Path)
    p.add_argument("--tools", type=Path, default=ROOT / "work/re1/match")
    p.add_argument("--image", default="sdg-mwcc-qemu")
    p.add_argument("--out", type=Path, default=ROOT / "work/re1/matching-result")
    p.add_argument("--strict", action="store_true")
    args = p.parse_args()
    text = reference(args)
    layout = rows(HERE / "layout.tsv")
    args.out.mkdir(parents=True, exist_ok=True)
    result = []
    with tempfile.TemporaryDirectory(dir=ROOT / "work") as tmp:
        stage = Path(tmp)
        compile_sources(args, stage)
        built = {}
        for unit in sorted({r["unit"] for r in layout}):
            built.update(link(stage, unit, layout))
        end = 0
        for r in layout:
            addr, size = int(r["address"], 0), int(r["size"])
            start = addr - 0x100000
            if (
                addr < end
                or start < 0
                or size <= 0
                or start + size > len(text)
                or (addr | size) & 3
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
            print(r["symbol"], size, len(code), status, diff)
        for elf in stage.glob("*.elf"):
            shutil.copyfile(elf, args.out / elf.name)
    with (args.out / "report.tsv").open("w") as f:
        writer = csv.DictWriter(
            f, fieldnames=result[0].keys(), delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(result)
    matched = {r["symbol"] for r in result if r["status"] == "MATCH"}
    print(
        f"{len(matched)}/{len(result)} functions,",
        sum(int(r["size"]) for r in result if r["status"] == "MATCH"),
        "/",
        sum(int(r["size"]) for r in result),
        "bytes",
    )
    current = {r["symbol"]: r for r in result}
    for old in rows(HERE / "baseline.tsv"):
        new = current.get(old["symbol"])
        if not new or any(
            new[k] != old[k] for k in ("address", "size", "original_sha256")
        ):
            sys.exit(f"reference range changed: {old['symbol']}")
        if old["status"] == "MATCH" and new["status"] != "MATCH":
            sys.exit(f"regression: {old['symbol']}")
    return int(args.strict and len(matched) != len(result))


if __name__ == "__main__":
    sys.exit(main())
