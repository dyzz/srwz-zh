"""Rebuild the frozen SP v4 RAM experiment and optionally replay an existing SP state."""
import argparse
import hashlib
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ENTRY = 0x8C9900
DIGEST = "740ecb1e1b43ac547263397152ee8881b10f74ac06a8430979521472d2ed9540"
IMPORTS = {"hud_standard": 0x8C8F28, "hud_keep_packed": 0x8C8EB8, "hud_mask_clear": 0x8C8F68}


def build():
    with tempfile.TemporaryDirectory() as directory:
        def run(tool, *args):
            return subprocess.check_output(["mipsel-linux-gnu-" + tool, *args], cwd=directory)
        run("as", "-march=5900", "-mabi=o64", "-EL", "-o", "sp.o", HERE / "sp.S")
        run("ld", "-EL", "-Ttext", hex(ENTRY), "-e", hex(ENTRY),
            *(f"--defsym={k}={v:#x}" for k, v in IMPORTS.items()), "-o", "sp.elf", "sp.o")
        run("objcopy", "-O", "binary", "-j", ".text", "sp.elf", "sp.bin")
        code = (Path(directory) / "sp.bin").read_bytes()
        if len(code) != 4096 or hashlib.sha256(code).hexdigest() != DIGEST:
            raise ValueError("Unexpected build. Refusing to install.")
        symbols = {r.split()[2]: int(r.split()[0], 16)
                   for r in run("nm", "sp.elf").decode().splitlines() if len(r.split()) == 3}
        return code, symbols


def install(vm, code, symbols):
    def words(*values):
        return struct.pack(f"<{len(values)}I", *values)

    def jump(target, link=False):
        return (0x0C000000 if link else 0x08000000) | (target >> 2)

    hooks = {
        0x8C8D0C: (words(0xAFA00020), words(0x7FA00020)),
        0x8C8F28: (words(0x240D0044, 0x152D000E), words(jump(ENTRY), 0)),
        0x2FF610: (words(0x327200FF, 0x2A410002), words(jump(symbols["pass15"]), 0)),
        0x8C975C: (words(0x94AD0000, 0x240E0002), words(jump(symbols["signed15"]), 0)),
    }
    for addr, old, name in [(0x300B98, 0x2F4C20, "project15"), (0x3012B8, 0x2F4C20, "project15"),
                            (0x3016C8, 0x2F4810, "panel14")]:
        hooks[addr] = words(jump(old, True)), words(jump(symbols[name], True))

    def require(addr, expected):
        if vm.read_ram(addr, len(expected)) != expected:
            raise RuntimeError(f"Unexpected SP memory at {addr:#x}")

    require(0x81DA50, words(1))
    require(ENTRY, bytes(len(code) + 32))
    for addr, (before, _) in hooks.items():
        require(addr, before)
    for i in range(0, len(code), 128):
        vm.cmd(f"poke {ENTRY+i:x} {code[i:i+128].hex()}")
    for addr, (_, after) in hooks.items():
        vm.cmd(f"poke {addr:x} {after.hex()}")

    def verify():
        require(ENTRY, code)
        for addr, (_, after) in hooks.items():
            require(addr, after)
    verify()
    return verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path)
    parser.add_argument("--advance", type=int, default=6)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--metal", action="store_true")
    args = parser.parse_args()
    code, symbols = build()
    print("SP v16", len(code), DIGEST)
    if not args.state:
        return
    if not args.out or args.advance < 1:
        parser.error("Replay needs --out and a positive --advance.")
    sys.path.insert(0, str(ROOT / "tools"))
    from srwz.armsx2_runtime import Armsx2Session
    iso = ROOT / "build/iso/test/battle-wide-v4-sp.iso"
    card = ROOT.parent / "work/sp-bgm-fixed/attacks-card/save/Mcd001.ps2"
    args.out.mkdir(parents=True, exist_ok=False)
    with Armsx2Session(iso, card, args.out.resolve(), renderer="metal" if args.metal else "sw",
                        upscale=4 if args.metal else 1, command_timeout=180) as vm:
        vm.run(170)
        vm.cmd("load " + str(args.state.resolve(strict=True)))
        verify = install(vm, code, symbols)
        vm.run(args.advance)
        verify()
        png = vm.shot("frame")
        print(png, hashlib.sha256(png.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
