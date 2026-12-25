"""The 16:9 battle code of Special Disc: compiled once, linked for each disc.

decomp/sp/wide needs the game's own compiler (docker). battle/ holds what it
made, one relocatable object and its link script; manifest.json binds the two
to the sources, and a build only needs GNU ld.

usage: battle_code.py [--check]
"""
import argparse
import hashlib
import json
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MATCHING, WIDE = ROOT / "decomp/sp/matching", ROOT / "decomp/sp/wide"
PREBUILT = HERE / "battle"
UNITS = ("emit_mesh_wide", "submit_wide", "wide_units")
LAYER = 0x30EC30   # battle_tick, per layer: jal battle_layer (viewport.S)
FINAL = 0x30EFBC   # battle_tick, last pass: jal submit_bins
TEXT = 0x2FDA40    # cue_text: jal set_draw_offset
SUBMIT = 0x2FD040


def tool(name, *args, cwd=None):
    return subprocess.check_output(["mipsel-linux-gnu-" + name, *map(str, args)], cwd=cwd)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources():
    paths = [*WIDE.glob("*.[chS]"), *MATCHING.glob("*.h"), *(MATCHING / "battle").glob("*.h"),
             *(MATCHING / "battle" / name for name in ("symbols.ld", "layout.tsv", "tables.tsv"))]
    return {str(path.relative_to(ROOT)): digest(path) for path in sorted(paths)}


def outputs():
    return {name: digest(PREBUILT / name) for name in ("sp.o", "sp.ld")}


def check():
    manifest = json.loads((PREBUILT / "manifest.json").read_text())
    now = sources()
    changed = sorted(k for k in now.keys() | manifest["sources"].keys() if now.get(k) != manifest["sources"].get(k))
    if changed:
        raise ValueError("battle code is older than " + ", ".join(changed) + ": run tools/widescreen/battle_code.py")
    if manifest["outputs"] != outputs():
        raise ValueError("battle code differs from battle/manifest.json")


def docker(source, unit):
    match = ROOT / "work/re1/match"
    command = ("qemu-i386 /wibo /cc/mwccps2.exe -nostdinc -sdatathreshold 2 "
               f"-O4,p -I. -c {unit}.c -o {unit}.o")
    done = subprocess.run(
        ["docker", "run", "--rm", "--network", "none", "--cap-drop=ALL",
         "--security-opt", "no-new-privileges", "--tmpfs", "/tmp", "-e", "HOME=/tmp",
         "-v", f"{match}/mwcps2-3.0b50-030527:/cc:ro", "-v", f"{match}/wibo-i686:/wibo:ro",
         "-v", f"{source}:/src", "-w", "/src", "sdg-mwcc-qemu", "sh", "-c", command],
        capture_output=True, text=True)
    if done.returncode or not (Path(source) / f"{unit}.o").exists():
        raise RuntimeError(done.stdout + done.stderr)


def matched():
    """Addresses of the matched functions and tables."""
    return {r[1]: int(r[2], 16)
            for name in ("layout.tsv", "tables.tsv")
            for r in (line.split("\t") for line in
                      (MATCHING / "battle" / name).read_text().splitlines()[1:])}


def compile_code():
    before = sources()
    with tempfile.TemporaryDirectory(dir=ROOT / "work") as directory:
        directory = Path(directory)
        for pattern in (MATCHING / "battle").glob("*.[ch]"), MATCHING.glob("*.h"), WIDE.glob("*.[chS]"):
            for path in pattern:
                shutil.copy(path, directory)
        for unit in UNITS:
            docker(directory, unit)
        for name, source in ("entry", "wide_entry"), ("long", "long_sequence"):
            tool("as", "-march=5900", "-mabi=eabi", "-mgp64", "-EL", "-o", name + ".o", source + ".S", cwd=directory)
        tool("ld", "-EL", "-r", "--no-warn-mismatch", "entry.o", "long.o", *(u + ".o" for u in UNITS),
             "-o", "sp.o", cwd=directory)
        PREBUILT.mkdir(exist_ok=True)
        shutil.copyfile(directory / "sp.o", PREBUILT / "sp.o")
    (PREBUILT / "sp.ld").write_text(
        (MATCHING / "battle/symbols.ld").read_text() + "\n"
        + "\n".join(f"{name} = {address:#x};" for name, address in matched().items())
        + "\nSECTIONS { . = code_base; .code : { *(.text*) *(.rodata*) . = ALIGN(16); wide_data = .;"
          " *(.data*) *(.sdata*) *(.sbss*) *(.bss*) *(COMMON) . = ALIGN(16); }"
          " /DISCARD/ : { *(.comment) *(.mwcats*) *(.reginfo) *(.pdr) *(.MIPS*) *(.gnu*) } }\n")
    if sources() != before:
        raise ValueError("the battle sources changed during the build")
    (PREBUILT / "manifest.json").write_text(
        json.dumps({"sources": before, "outputs": outputs()}, indent=1) + "\n")


def link(base, switch, keep=None):
    """(code, symbols) for `base`, with `switch` the address of wide_enabled."""
    check()
    with tempfile.TemporaryDirectory() as directory:
        elf, binary = Path(directory) / "wide.elf", Path(directory) / "wide.bin"
        tool("ld", "-EL", "-T", PREBUILT / "sp.ld", "--no-warn-mismatch", f"--defsym=code_base={base:#x}",
             f"--defsym=wide_enabled={switch:#x}", PREBUILT / "sp.o", "-o", elf)
        tool("objcopy", "-O", "binary", "-j", ".code", elf, binary)
        symbols = {row.split()[2]: int(row.split()[0], 16)
                   for row in tool("nm", elf).decode().splitlines() if len(row.split()) == 3}
        if keep:
            shutil.copyfile(elf, keep)
        code = binary.read_bytes()
    return code + bytes(-len(code) % 16), symbols


def words(*values):
    return struct.pack(f"<{len(values)}I", *values)


def jump(target, link=False):
    return words((0x0C000000 if link else 0x08000000) | target >> 2)


def hooks(symbols, layer):
    """{address: (bytes there, bytes to write)}; `layer` is battle_layer, the
    word at LAYER points at it."""
    return {
        # battle_layer's 16:9 path; its 4:3 path still jumps to submit_bins.
        layer + 0x14: (jump(SUBMIT), jump(symbols["wide_layer_entry"])),
        FINAL: (jump(SUBMIT, True), jump(symbols["wide_final_entry"], True)),
        TEXT: (jump(0x2FD890, True), jump(symbols["set_draw_offset_wide"], True)),
        # Sequences of more than 255 tracks, 4:3 as well: long_sequence.S.
        0x2FFCA0: (words(0x27BDFFE0, 0x00061080), jump(symbols["long_bind"]) + bytes(4)),
        0x2F2CB0: (words(0x90A20000, 0x24840190, 0x00021080),
                   words(0x24840190) + jump(symbols["long_bind_view"]) + words(0x0000102D)),
        0x2FEEFC: (jump(0x2E8D20, True), jump(symbols["long_count"], True)),
        0x2FF040: (jump(0x2E8EB0, True), jump(symbols["long_parent"], True)),
        0x2FF594: (words(0x92930036), words(0x96930036)),  # tick_part: lbu -> lhu
        0x2FF610: (words(0x327200FF), words(0x3272FFFF)),  # its loop: andi 0xff -> 0xffff
        # render_actor and tick_child: where a unit stands (wide_units.c).
        0x30285C: (jump(0x2F4C20, True), jump(symbols["place_unit"], True)),
        0x302930: (jump(0x2F4C20, True), jump(symbols["place_unit"], True)),
        0x300C04: (words(0x7A4200D0, 0x7E020290), jump(symbols["wide_mounted_entry"], True) + words(0x7A4200D0)),
    }


# emit_mesh, where viewport.S hooks its bounds: the game's own words again.
NATIVE = {0x2FC270: words(0x90E70016), 0x2FC388: words(0x8527021C)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    if not parser.parse_args().check:
        compile_code()
    check()
    code, _ = link(0x8CAA00, 0x81DA50)
    print("battle code:", len(code), "bytes", hashlib.sha256(code).hexdigest())
