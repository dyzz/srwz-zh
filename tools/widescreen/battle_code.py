"""The 16:9 battle code: compiled once, linked for each disc.

decomp/sp/wide needs the game's own compiler (docker). battle/ holds what it
made: a relocatable object for Special Disc, one for the original Z and The
Best, whose structures differ from SP's but not from each other, and a link
script for each edition. manifest.json binds them to the sources, and a build
only needs GNU ld.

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
MATCHING, WIDE, MAIN = ROOT / "decomp/sp/matching", ROOT / "decomp/sp/wide", ROOT / "decomp/z/matching"
PREBUILT = HERE / "battle"
UNITS = ("emit_mesh_wide", "submit_wide", "wide_units")
OBJECTS = {"sp": "sp.o", "original": "main.o", "best": "main.o"}  # by edition


def tool(name, *args, cwd=None):
    return subprocess.check_output(["mipsel-linux-gnu-" + name, *map(str, args)], cwd=cwd)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources():
    paths = [*WIDE.glob("*.[chS]"), *MATCHING.glob("*.h"), *(MATCHING / "battle").glob("*.h"),
             *(MATCHING / "battle" / name for name in ("symbols.ld", "layout.tsv", "tables.tsv")),
             *(MAIN / name for name in ("imports.tsv", "layout.tsv", "tables.tsv"))]
    return {str(path.relative_to(ROOT)): digest(path) for path in sorted(paths)}


def outputs():
    return {name: digest(PREBUILT / name) for name in sorted({*OBJECTS.values(), *(e + ".ld" for e in OBJECTS)})}


def check():
    manifest = json.loads((PREBUILT / "manifest.json").read_text())
    now = sources()
    changed = sorted(k for k in now.keys() | manifest["sources"].keys() if now.get(k) != manifest["sources"].get(k))
    if changed:
        raise ValueError("battle code is older than " + ", ".join(changed) + ": run tools/widescreen/battle_code.py")
    if manifest["outputs"] != outputs():
        raise ValueError("battle code differs from battle/manifest.json")


def docker(source, unit, *defines):
    match = ROOT / "work/re1/match"
    command = ("qemu-i386 /wibo /cc/mwccps2.exe -nostdinc -sdatathreshold 2 "
               f"-O4,p {' '.join(defines)} -I. -c {unit}.c -o {unit}.o")
    done = subprocess.run(
        ["docker", "run", "--rm", "--network", "none", "--cap-drop=ALL",
         "--security-opt", "no-new-privileges", "--tmpfs", "/tmp", "-e", "HOME=/tmp",
         "-v", f"{match}/mwcps2-3.0b50-030527:/cc:ro", "-v", f"{match}/wibo-i686:/wibo:ro",
         "-v", f"{source}:/src", "-w", "/src", "sdg-mwcc-qemu", "sh", "-c", command],
        capture_output=True, text=True)
    if done.returncode or not (Path(source) / f"{unit}.o").exists():
        raise RuntimeError(done.stdout + done.stderr)


def addresses(edition):
    """Where the game's functions, tables and data are."""
    def rows(path):
        head, *lines = (line.split("\t") for line in path.read_text().splitlines())
        return [dict(zip(head, line)) for line in lines]
    if edition == "sp":
        out = {name: int(value.rstrip(";"), 16) for name, _, value in
               (line.split() for line in (MATCHING / "battle/symbols.ld").read_text().splitlines() if line.strip())}
        folder, column, files = MATCHING / "battle", "address", ("layout.tsv", "tables.tsv")
    else:
        out, folder, column, files = {}, MAIN, edition, ("imports.tsv", "layout.tsv", "tables.tsv")
    return out | {r["symbol"]: int(r[column], 16) for name in files for r in rows(folder / name)}


def compile_code():
    before = sources()
    PREBUILT.mkdir(exist_ok=True)
    for output, defines in ("sp.o", ()), ("main.o", ("-DSRWZ_MAINLINE=1",)):
        with tempfile.TemporaryDirectory(dir=ROOT / "work") as directory:
            directory = Path(directory)
            for pattern in (MATCHING / "battle").glob("*.[ch]"), MATCHING.glob("*.h"), WIDE.glob("*.[chS]"):
                for path in pattern:
                    shutil.copy(path, directory)
            for unit in UNITS:
                docker(directory, unit, *defines)
            for name, source in ("entry", "wide_entry"), ("long", "long_sequence"):
                tool("as", "-march=5900", "-mabi=eabi", "-mgp64", "-EL", "-o", name + ".o", source + ".S", cwd=directory)
            tool("ld", "-EL", "-r", "--no-warn-mismatch", "entry.o", "long.o", *(u + ".o" for u in UNITS),
                 "-o", output, cwd=directory)
            shutil.copyfile(directory / output, PREBUILT / output)
    for edition in OBJECTS:
        (PREBUILT / f"{edition}.ld").write_text(
            "\n".join(f"{name} = {address:#x};" for name, address in addresses(edition).items())
            + "\nSECTIONS { . = code_base; .code : { *(.text*) *(.rodata*) . = ALIGN(16); wide_data = .;"
              " *(.data*) *(.sdata*) *(.sbss*) *(.bss*) *(COMMON) . = ALIGN(16); }"
              " /DISCARD/ : { *(.comment) *(.mwcats*) *(.reginfo) *(.pdr) *(.MIPS*) *(.gnu*) } }\n")
    if sources() != before:
        raise ValueError("the battle sources changed during the build")
    (PREBUILT / "manifest.json").write_text(
        json.dumps({"sources": before, "outputs": outputs()}, indent=1) + "\n")


def link(edition, base, switch, keep=None):
    """(code, symbols: ours and the game's) for `base`, with `switch` the address of wide_enabled."""
    check()
    with tempfile.TemporaryDirectory() as directory:
        elf, binary = Path(directory) / "wide.elf", Path(directory) / "wide.bin"
        tool("ld", "-EL", "-T", PREBUILT / f"{edition}.ld", "--no-warn-mismatch", f"--defsym=code_base={base:#x}",
             f"--defsym=wide_enabled={switch:#x}", PREBUILT / OBJECTS[edition], "-o", elf)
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


def layer_call(symbols):
    """battle_tick, per layer: jal battle_layer (viewport.S)."""
    return symbols["battle_tick"] + 0x480


def hooks(edition, symbols, layer):
    """{address: (bytes there, bytes to write)}; `layer` is battle_layer, what
    layer_call points at. The editions share these instructions; only
    tick_child is not the same before the last one."""
    s = symbols

    def call(at, old, new):  # jal old -> jal new
        return {at: (jump(s[old], True), jump(s[new], True))}
    actor = words(0x7A4200D0)
    return {
        # battle_layer's 16:9 path; its 4:3 path still jumps to submit_bins.
        layer + 0x14: (jump(s["submit_bins"]), jump(s["wide_layer_entry"])),
        **call(s["battle_tick"] + 0x80C, "submit_bins", "wide_final_entry"),  # the last pass
        **call(s["cue_text"] + 0xA0, "set_draw_offset", "set_draw_offset_wide"),
        # Sequences of more than 255 tracks, 4:3 as well: long_sequence.S.
        s["bind_node_keys"]: (words(0x27BDFFE0, 0x00061080), jump(s["long_bind"]) + bytes(4)),
        s["bind_view_keys"]: (words(0x90A20000, 0x24840190, 0x00021080),
                              words(0x24840190) + jump(s["long_bind_view"]) + words(0x0000102D)),
        **call(s["build_children"] + 0x5C, "reserve_tags", "long_count"),
        **call(s["build_children"] + 0x1A0, "bin_at", "long_parent"),
        s["tick_part"] + 0x64: (words(0x92930036), words(0x96930036)),  # lbu -> lhu
        s["tick_part"] + 0xE0: (words(0x327200FF), words(0x3272FFFF)),  # its loop: andi 0xff -> 0xffff
        # Where a unit stands (wide_units.c).
        **call(s["render_actor"] + 0x3FC, "combine_matrix", "place_unit"),
        **call(s["render_actor"] + 0x4D0, "combine_matrix", "place_unit"),
        s["tick_child"] + (0x404 if edition == "sp" else 0x40C):
            (actor + words(0x7E020290), jump(s["wide_mounted_entry"], True) + actor),
    }


def native(symbols):
    """emit_mesh, where viewport.S hooks its bounds: the game's own words again."""
    return {symbols["emit_mesh"] + 0x6D0: words(0x90E70016), symbols["emit_mesh"] + 0x7E8: words(0x8527021C)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    if not parser.parse_args().check:
        compile_code()
    check()
    for edition in OBJECTS:
        code, _ = link(edition, 0x8CAA00, 0x81DA50)
        print(edition, "battle code:", len(code), "bytes", hashlib.sha256(code).hexdigest())
