"""Rebuild and replay the SP v21 RAM experiment on a v4 wide gallery state."""
import argparse
import hashlib
import importlib.util
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ENTRY = 0x8CAA00
DIGEST = "f2ab56ba9922648f2477fb8862397314e19f941896ef924d4444df8b2ae761b2"
HOOKS = {
    "tile": (0x8C8C34, "8200073c50dae78c", "tile20"),
    "material": (0x2FB980, "9000bfdf8000be7b", "entry"),
    "row": (0x2FC1A0, "00000000f001a3a7", "row"),
    "portrait": (0x3016D0, "ae0142927c160200", "portrait"),
}

spec = importlib.util.spec_from_file_location("sp16", HERE.parent / "battle-wide-sp-v16/replay.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)


def build():
    with tempfile.TemporaryDirectory() as directory:
        def run(tool, *args):
            return subprocess.check_output(["mipsel-linux-gnu-" + tool, *args], cwd=directory)

        run("as", "-march=5900", "-mabi=o64", "-EL", "-o", "sp.o", HERE / "sp.S")
        run("ld", "-EL", "-Ttext", hex(ENTRY), "-e", hex(ENTRY), "-o", "sp.elf", "sp.o")
        run("objcopy", "-O", "binary", "-j", ".text", "sp.elf", "sp.bin")
        code = (Path(directory) / "sp.bin").read_bytes()
        if len(code) != 8112 or hashlib.sha256(code).hexdigest() != DIGEST:
            raise ValueError("Unexpected v21 build")
        symbols = {r.split()[2]: int(r.split()[0], 16)
                   for r in run("nm", "sp.elf").decode().splitlines() if len(r.split()) == 3}
        return code, symbols


def install(vm, frozen, extra, only=None):
    code, symbols = extra

    def require(addr, expected):
        if vm.read_ram(addr, len(expected)) != expected:
            raise RuntimeError(f"Unexpected SP memory at {addr:#x}")

    require(ENTRY, bytes(len(code)))
    patch = {}
    for name, (addr, original, label) in HOOKS.items():
        require(addr, bytes.fromhex(original))
        target = symbols[label]
        if not ENTRY <= target < ENTRY + len(code) or target % 4:
            raise ValueError(label)
        if only is None or name == only:
            patch[addr] = struct.pack("<II", 0x08000000 | (target >> 2), 0)
    verify_base = base.install(vm, *frozen)
    for i in range(0, len(code), 128):
        vm.cmd(f"poke {ENTRY+i:x} {code[i:i+128].hex()}")
    require(ENTRY, code)
    for addr, payload in patch.items():
        vm.cmd(f"poke {addr:x} {payload.hex()}")

    def verify():
        verify_base()
        require(ENTRY, code)
        for addr, original, _ in HOOKS.values():
            require(addr, patch.get(addr, bytes.fromhex(original)))
    verify()
    return verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path)
    parser.add_argument("--advance", type=int, default=6)
    parser.add_argument("--frames", type=int, default=1)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--metal", action="store_true")
    parser.add_argument("--only", choices=HOOKS, help="Apply one v21 change on top of v16")
    args = parser.parse_args()
    frozen, extra = base.build(), build()
    print("SP v16 + v21", len(frozen[0]), len(extra[0]), DIGEST)
    if not args.state:
        return
    if args.advance < 1 or args.frames < 1 or not args.out:
        parser.error("Specify --out and positive --advance and --frames")
    state = args.state.resolve(strict=True)
    sys.path.insert(0, str(ROOT / "tools"))
    from srwz.armsx2_runtime import Armsx2Session
    iso = ROOT / "build/iso/test/battle-wide-v4-sp.iso"
    card = ROOT.parent / "work/sp-bgm-fixed/attacks-card/save/Mcd001.ps2"
    args.out.mkdir(parents=True, exist_ok=False)
    with Armsx2Session(iso, card, args.out.resolve(), renderer="metal" if args.metal else "sw",
                        upscale=4 if args.metal else 1, command_timeout=180) as vm:
        vm.run(170)
        vm.cmd("load " + str(state))
        verify = install(vm, frozen, extra, args.only)
        for i in range(args.frames):
            vm.run(1 if i else args.advance)
            png = vm.shot(f"frame-{i:04}")
            print(png.name, hashlib.sha256(png.read_bytes()).hexdigest())
        verify()


if __name__ == "__main__":
    main()
