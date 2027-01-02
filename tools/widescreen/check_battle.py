"""Check the battle renderer and all packed animations on a finished disc.

    python tools/widescreen/check_battle.py BASE.iso ED.pack FINISHED.iso

BASE is the multilingual disc before widescreen, FINISHED has the receipt
from battle.py or a later stage. Checks the game program as installed and
each physical slot, including the language-dependent copies of TRICMN.
Use this before replay: a local renderer alone cannot detect stale game code.
"""
import argparse
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from widescreen import battle, battle_data as data  # noqa: E402


def require(ok, description):
    if not ok:
        raise ValueError(description)


def readback(source, result, name, package, old, new):
    """Compare the actual slot bytes, reporting the first mismatched member."""
    entry = package.index[name]
    offsets = entry["table"]
    expected = struct.pack(f"<{len(offsets)}I", *offsets)
    require(new == expected, f"{name}.SEG differs from package")
    require(data.sha(old) == entry["segments"], f"{name}.SEG input differs")
    before = data.offsets(old)
    require(len(before) == len(offsets) == len(entry["members"]) + 1, f"{name} table length")
    for n, member in enumerate(entry["members"]):
        key = f"{name}:{n}"
        src = source.read(before[n + 1] - before[n])
        want = package.member(key, member, src)
        require(len(want) == offsets[n + 1] - offsets[n], f"{key} length differs")
        require(result.read(len(want)) == want, f"{key} differs from package")
    return len(offsets) - 1


def location(disc, table, patches, key):
    """Return the base sector and the ones selected at boot, in patch order."""
    index, at, count = table[key]
    entry = disc.m[key]
    require((at, count) == (entry.extent_lba, battle.sector_count(entry.size)), f"{key} catalogue differs")
    rows = [p.row(index) for p in patches]
    if key != battle.COMMON:
        require(not any(rows), f"unexpected language copy of {key}")
    return [(at, count), *(r[1:] if r else (at, count) for r in rows)]


def cutin_layout(base, finished):
    """Check every archive before TCI that shares its relocation, and
    the boundary with the next file. Moving TCI must not move TBG."""
    last = base.m[battle.CUTINS]
    boundary = last.extent_lba + battle.sector_count(last.size)
    shift = data.TCI_SECTORS - battle.sector_count(last.size)
    cutins = finished.m[battle.CUTINS]
    require(cutins.extent_lba == boundary - data.TCI_SECTORS and
            battle.sector_count(cutins.size) <= data.TCI_SECTORS, "TCI sector allocation differs")
    require(base.m["BTL/TBG.BIN"].extent_lba == finished.m["BTL/TBG.BIN"].extent_lba == boundary,
            "TBG moved after TCI")
    for key, entry in base.m.items():
        if base.m[battle.COMMON].extent_lba < entry.extent_lba < last.extent_lba:
            require(finished.m[key].extent_lba == entry.extent_lba - shift, f"{key} relocation differs")
            require(finished.read(key) == base.read(key), f"{key} changed while relocating TCI")


def archives(base, finished, package):
    cutin_layout(base, finished)
    discs = base, finished
    tables = [d.vmap() for d in discs]
    patches = [battle.language_patches(d) for d in discs]
    require(len(patches[0]) == len(patches[1]) == 2, "expected two language patches")
    require(set(package.index) == set(data.LEVEL + data.MOVED), "incomplete battle package")
    with base.path.open("rb") as source, finished.path.open("rb") as result:
        for name in package.index:
            key, seg = f"BTL/{name}.BIN", f"BTL/{name}.SEG"
            for d, table, ps in zip(discs, tables, patches):
                location(d, table, ps, seg)
            old, new = (d.read(seg) for d in discs)
            sources, outputs = (location(*triple, key) for triple in zip(discs, tables, patches))
            size = package.index[name]["table"][-1]
            require(data.offsets(old)[-1] == base.m[key].size, f"{name} input length")
            copies = list(dict.fromkeys(sources))
            if key == battle.COMMON:
                slot = max(battle.COMMON_SLOT_SECTORS, battle.sector_count(size))
                start = outputs[0][0]
                for previous, current in zip(sources[1:], outputs[1:]):
                    if previous != sources[0]:
                        require(current == (start + slot * copies.index(previous), slot),
                                f"{name} language pointer differs")
                    else:
                        require(current == outputs[0], f"{name} language pointer differs")
                require(finished.m[key].size == len(copies) * slot * battle.SECTOR, f"{name} slot length")
            else:
                require(finished.m[key].size == size, f"{name} length differs")
            for (a, _), (b, _) in dict.fromkeys(zip(sources, outputs)):
                source.seek(a * battle.SECTOR)
                result.seek(b * battle.SECTOR)
                count = readback(source, result, name, package, old, new)
                if key == battle.COMMON:
                    remaining = slot * battle.SECTOR - size
                    require(result.read(remaining) == bytes(remaining), f"{name} padding differs")
            print(name, count, "members,", len(copies), "copies", flush=True)


def program(disc, receipt):
    """Relink for the actual address and check both the code and the call sites."""
    edition = receipt["edition"]
    elf = battle.dual.Elf(disc.read(battle.dual.EDITIONS[edition].exe))
    base = receipt["battle"]["code"]["address"]
    flag = elf.word(battle.HEAPS[edition].segment + 8)
    require(flag == receipt["wide_enabled"]["address"], "wrong aspect switch")
    code, symbols = battle.link(edition, base, flag)
    require(elf.get(base, len(code)) == code, "battle renderer differs from current build")
    call = elf.word(battle.layer_call(symbols))
    require(call >> 26 == 3, "missing battle layer call")
    sites = {a: new for a, (_, new) in battle.hooks(edition, symbols, battle.target(call)).items()}
    sites.update(battle.native(symbols))
    for address, value in sites.items():
        require(elf.get(address, len(value)) == value, f"battle hook differs at {address:#x}")
    battle.check_clear(battle.language_patches(disc), [(base, base + len(code)),
                       *((a, a + len(v)) for a, v in sites.items())])
    print(edition, len(code), "renderer bytes,", len(sites), "sites", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("base", type=Path)
    parser.add_argument("package", type=Path)
    parser.add_argument("finished", type=Path)
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    base, finished = (battle.dual.Disc(p) for p in (args.base, args.finished))
    package = data.Package(args.package)
    package.check(base, tables=True)
    archives(base, finished, package)
    receipt = args.receipt or args.finished.with_suffix(".receipt.json")
    program(finished, json.loads(receipt.read_bytes()))


if __name__ == "__main__":
    main()
