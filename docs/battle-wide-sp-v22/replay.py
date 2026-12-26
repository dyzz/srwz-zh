"""Install SP v22 over the v21 RAM experiment and replay one existing state.

One state per call, a few frames. This is not a sweep.
"""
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
ENTRY = 0x8CCA00
DIGEST = "663e12733e6a754097bcf403e4440fd5c257dae9b4033b7531bb466361758b71"
WIDE = 0x81DA50
VIEW = 0x2F2420, bytes.fromhex("4800033c08000010")  # lui v1 / b 2f2448
ROW = 0x2FC1A0

spec = importlib.util.spec_from_file_location("sp21", HERE.parent / "battle-wide-sp-v21/replay.py")
v21 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v21)


def build(row21):
    with tempfile.TemporaryDirectory() as directory:
        def run(tool, *args):
            return subprocess.check_output(["mipsel-linux-gnu-" + tool, *args], cwd=directory)
        run("as", "-march=5900", "-mabi=o64", "-EL", "-o", "sp.o", HERE / "sp.S")
        run("ld", "-EL", "-Ttext", hex(ENTRY), "-e", hex(ENTRY), f"--defsym=ROW21={row21:#x}",
            "-o", "sp.elf", "sp.o")
        run("objcopy", "-O", "binary", "-j", ".text", "sp.elf", "sp.bin")
        code = (Path(directory) / "sp.bin").read_bytes()
        symbols = {r.split()[2]: int(r.split()[0], 16)
                   for r in run("nm", "sp.elf").decode().splitlines() if len(r.split()) == 3}
    if hashlib.sha256(code).hexdigest() != DIGEST:
        raise ValueError("Unexpected v22 build " + hashlib.sha256(code).hexdigest())
    return code, symbols


def jump(target):
    return struct.pack("<II", 0x08000000 | (target >> 2), 0)


def install(vm, frozen, extra, mine):
    code, symbols = mine
    v21.install(vm, frozen, extra)
    row21 = extra[1]["row"]
    hooks = {
        VIEW[0]: (VIEW[1], jump(symbols["view22"])),
        ROW: (jump(row21), jump(symbols["row22"])),
    }
    start, end = v21.base.ENTRY, v21.ENTRY + len(extra[0])
    older = vm.read_ram(start, end - start)

    def require(addr, expected):
        if vm.read_ram(addr, len(expected)) != expected:
            raise RuntimeError(f"Unexpected SP memory at {addr:#x}")

    require(ENTRY, bytes(len(code)))
    for addr, (before, _) in hooks.items():
        require(addr, before)
    for i in range(0, len(code), 128):
        vm.cmd(f"poke {ENTRY+i:x} {code[i:i+128].hex()}")
    for addr, (_, after) in hooks.items():
        vm.cmd(f"poke {addr:x} {after.hex()}")

    def verify():
        require(start, older)
        require(ENTRY, code)
        for addr, (_, after) in hooks.items():
            require(addr, after)
    verify()
    return verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path)
    parser.add_argument("--advance", type=int, default=6)
    parser.add_argument("--frames", type=int, default=1)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--metal", action="store_true")
    parser.add_argument("--old", action="store_true", help="v21 only, to check the replay itself")
    parser.add_argument("--classic", action="store_true", help="switch 16:9 off after installing")
    parser.add_argument("--budget", action="store_true", help="report the packet arena use")
    args = parser.parse_args()
    frozen, extra = v21.base.build(), v21.build()
    mine = build(extra[1]["row"])
    print("SP v22", len(mine[0]), DIGEST)
    if not args.state:
        return
    if args.advance < 1 or not 1 <= args.frames <= 120 or not args.out:
        parser.error("Specify --out, a positive --advance and 1 to 120 --frames")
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
        if args.old:
            verify = v21.install(vm, frozen, extra)
        else:
            verify = install(vm, frozen, extra, mine)
        if args.classic:
            vm.cmd(f"poke {WIDE:x} 00000000")
        if args.budget:
            vm.cmd("trace 2fcfe8 @68c9cc:4")  # emit_mesh done: packet write cursor
        for i in range(args.frames):
            vm.run(1 if i else args.advance)
            png = vm.shot(f"frame-{i:04}")
            print(png.name, hashlib.sha256(png.read_bytes()).hexdigest())
        verify()
        if args.budget:
            path = args.out.resolve() / "cursor.jsonl"
            reply = vm.cmd("tracedump " + str(path)).lines[-1]
            if not reply.endswith("(0 dropped)"):
                raise RuntimeError(reply)
            print(reply)


if __name__ == "__main__":
    main()
