"""Link the 16:9 battle code (tools/widescreen/battle_code.py) for a RAM patch
over the SP v4 wide test image, and replay one existing state.

One state per call, a few frames. This is not a sweep.
"""
import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools/widescreen"))
from battle_code import hooks, layer_call, link, native  # noqa: E402

ENTRY = 0x8CAA00      # after the v16 experiment's RAM, inside the zeroed run
SWITCH = 0x81DA50     # wide_enabled of the v4 image
TICK = 0x30E7B0       # battle_tick
FIELD = 294912000 / 59.94  # EE cycles
RENDERER, BATTLE = 0x68B5C0, 0x685870
MAPS = BATTLE + 13512           # active_battle.background.maps
STATE = BATTLE + 13280          # and its state: 1 loaded, 4 loading
BACKGROUND = 0x75E840           # background_base: the decoded TBG member


def word(value):
    return struct.pack("<I", value)


def words(*values):
    return struct.pack(f"<{len(values)}I", *values)


def install(vm, built):
    code, symbols = built

    def require(address, expected):
        if vm.read_ram(address, len(expected)) != expected:
            raise RuntimeError(f"Unexpected SP memory at {address:#x}")

    def target(address):
        return (struct.unpack("<I", vm.read_ram(address, 4))[0] & 0x3FFFFFF) << 2
    sites = hooks("sp", symbols, target(layer_call(symbols)))
    for address, own in native(symbols).items():  # v4 had hooked the bounds of emit_mesh
        sites[address] = vm.read_ram(address, 4), own
    require(ENTRY, bytes(len(code)))
    for address, (before, _) in sites.items():
        require(address, before)
    for i in range(0, len(code), 128):
        vm.cmd(f"poke {ENTRY+i:x} {code[i:i+128].hex()}")
    for address, (_, after) in sites.items():
        vm.cmd(f"poke {address:x} {after.hex()}")

    fixed = symbols["wide_data"] - ENTRY

    def verify():
        require(ENTRY, code[:fixed])
        for address, (_, after) in sites.items():
            require(address, after)
    verify()
    return verify


def swap_background(vm, data):
    """Put another decoded TBG member in place and have it loaded again."""
    base = int.from_bytes(vm.read_ram(BACKGROUND, 4), "little")
    if vm.read_ram(STATE, 1) != b"\1" or len(data) > 0x9A400:
        raise RuntimeError("no loaded background, or too large")
    # No layers until the reload: the old layer pointers would hang emit_mesh.
    vm.cmd(f"poke {MAPS:x} {word(base).hex()}")
    for i in range(0, len(data), 1024):
        vm.cmd(f"poke {base+i:x} {data[i:i+1024].hex()}")
    for table in (RENDERER, RENDERER + 258):  # image and palette pages of bank 17
        pages = vm.read_ram(table, 256)
        for k in range(0, 256, 8):
            if pages[k + 2] == 17:
                vm.cmd(f"poke {table+k+6:x} 00")
    ram, key = vm.read_ram(0, 0x2000000), word(MAPS)
    at = ram.find(key, 0x600000)
    while at >= 0:  # MapState.maps; the scroll of each layer starts at 0
        if at % 4 == 0:
            vm.cmd(f"poke {at-528:x} {bytes(512).hex()}")
        at = ram.find(key, at + 1)
    vm.cmd(f"poke {STATE:x} 04")


def swap_script(vm, old, new, free=0):
    """Lay the sequence blocks of `new`, a decoded TWP that bake_wide_pieces.py
    wrote, after `old`, the one in memory, and point the game's records at
    them. The part being played ends on the old data; from the next sequence
    on the new one plays. free: where to lay them instead. Returns the end."""
    ram = vm.read_ram(0, 0x2000000)
    base = ram.find(old)
    if base < 0:
        raise RuntimeError("the script is not in memory")

    def sections(d):
        count, start = struct.unpack_from("<2I", d)
        size, first = struct.unpack_from("<I", d, 12)[0], start + struct.unpack_from("<I", d, 16)[0]
        table = struct.unpack_from(f"<{size // 4}I", d, start)
        table = table[:table.index(struct.unpack_from("<I", d, 20)[0]) + 1]
        return [(first + a, first + b) for a, b in zip(table, table[1:])]
    free = free or base + len(old)
    for (a, b), (c, e) in zip(sections(old), sections(new), strict=True):
        if old[a:b] == new[c:e]:
            continue
        record = ram.find(word(base + a) + word(base + a + 4))
        _, groups, count, items = new[c:c + 4]
        at = [0, 4, 4 + 4 * (groups + 1)]
        at.append(at[-1] + 2 * items)
        at.append(at[-1] + 4 * (count + 1))
        was = struct.unpack_from("<5I", ram, record)
        if record < 0 or any(ram[free:free + e - c]) or was != tuple(base + a + k for k in at):
            raise RuntimeError("no room after the script, or another record layout")
        for i in range(c, e, 1024):
            vm.cmd(f"poke {free + i - c:x} {new[i:min(i + 1024, e)].hex()}")
        vm.cmd(f"poke {record:x} {words(*(free + k for k in at)).hex()}")
        free += e - c
    return free


def lay_bands(vm):
    """Write the loaded background's bands (bake_wide_backgrounds.py) into its
    layer headers, which the game reads anew every frame."""
    sys.path.insert(0, str(ROOT / "docs/battle-wide-re1"))
    from bake_wide_backgrounds import bake
    base = int.from_bytes(vm.read_ram(BACKGROUND, 4), "little")
    size = int.from_bytes(vm.read_ram(base + 24, 4), "little") + 32
    if vm.read_ram(STATE, 1) != b"\1" or size > 0x9A400:
        raise RuntimeError("no loaded background")
    old = vm.read_ram(base, size)
    new, sides = bake(old, 0), 0
    for at in range(0, size, 4):
        if old[at:at + 4] != new[at:at + 4]:
            vm.cmd(f"poke {base + at:x} {new[at:at + 4].hex()}")
            sides += 1
    print("background layers that go on:", sides)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path)
    parser.add_argument("--advance", type=int, default=6)
    parser.add_argument("--frames", type=int, default=1)
    parser.add_argument("--every", type=int, default=1, help="frames between shots")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--metal", action="store_true")
    parser.add_argument("--native", action="store_true", help="v4 only, nothing installed")
    parser.add_argument("--classic", action="store_true", help="switch 16:9 off")
    parser.add_argument("--background", type=Path, help="decoded TBG member to show instead")
    parser.add_argument("--bands", action="store_true", help="bake the loaded background")
    parser.add_argument("--script", type=Path, nargs=2, action="append", default=[], metavar=("OLD", "NEW"),
                        help="decoded TWP or TCI in memory, and the baked one for the next sequence on")
    parser.add_argument("--budget", action="store_true", help="report packet arena use")
    parser.add_argument("--elf", type=Path, help="keep the linked ELF")
    args = parser.parse_args()
    built = None if args.native else link("sp", ENTRY, SWITCH, args.elf)
    if built:
        print("SP v25", len(built[0]), hashlib.sha256(built[0]).hexdigest())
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
        verify = install(vm, built) if built else lambda: None
        if args.classic:
            vm.cmd(f"poke {SWITCH:x} 00000000")
        free = 0  # a cut-in's buffer has no room, so its blocks follow the TWP's
        for pair in args.script:
            free = swap_script(vm, *(path.read_bytes() for path in pair), free)
        if args.background:
            swap_background(vm, args.background.read_bytes())
        elif args.bands:
            lay_bands(vm)
        if args.budget:
            vm.cmd(f"trace {TICK:x}")
            vm.cmd(f"trace {TICK + 0x814:x} @68c9cc:4")
        for i in range(args.frames):
            vm.run(args.every if i else args.advance)
            png = vm.shot(f"frame-{i:04}")
            print(png.name, hashlib.sha256(png.read_bytes()).hexdigest())
        verify()
        if args.budget:
            path = args.out.resolve() / "cursor.jsonl"
            print(vm.cmd("tracedump " + str(path)).lines[-1])
            report(path)


def report(path):
    """Packet arena use at the end of battle_tick, battle ticks per field, and
    the EE time of a tick as a share of a field."""
    hits = [json.loads(line) for line in path.read_text().splitlines()]
    rows = [r for r in hits if "mem" in r]
    cost = [((b["cycle"] - a["cycle"]) / FIELD, b["frame"] - rows[0]["frame"])
            for a, b in zip(hits, hits[1:]) if "mem" not in a and "mem" in b]
    used = sorted((int.from_bytes(bytes.fromhex(next(iter(r["mem"].values()))), "little") & 0xFFFFFFF)
                  - 0x519950 for r in rows)
    fields = rows[-1]["frame"] - rows[0]["frame"] + 1
    print(f"packet bytes: max {used[-1]}, median {used[len(used) // 2]}, of 524288; "
          f"{len(rows)} ticks in {fields} fields")
    print("tick time: median {:.0%}, most {}".format(sorted(cost)[len(cost) // 2][0], ", ".join(
        f"{share:.0%} at field {at}" for share, at in sorted(cost, reverse=True)[:4])))
    print("missed:", *(a["frame"] - rows[0]["frame"] + 1 for a, b in zip(rows, rows[1:])
                       if b["frame"] - a["frame"] > 1))


if __name__ == "__main__":
    main()
