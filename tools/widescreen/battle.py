"""Put the 16:9 battle into a widescreen disc of Special Disc.

Runs after build.py, whose segment it extends by the battle code
(battle_code.py), and before the music player, which starts where that ends.
The animations come out of a frozen package (battle_data.py). In 4:3 the game
draws what it always did.

usage: battle.py INPUT.iso OUTPUT.iso PACKAGE [--replace]
"""
import argparse
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "widescreen")]
from battle_code import LAYER, NATIVE, SUBMIT, hooks, link  # noqa: E402
from battle_data import LEVEL, Package  # noqa: E402
from special_disc.iso_relocation import append_members, verify_relocation, verify_untouched  # noqa: E402
from zh_hant import assemble_dual as dual  # noqa: E402

EXE = dual.EDITIONS["sp"].exe
SEGMENT, TAG = 0x8C0000, b"SRWZAR01"  # build.py: tag, address of wide_enabled, panels, HUD code
HEAP = 0x44E734                       # end of the heap's scratch area, 0x10000 after the segment
HEAP_SETUP = (0x1001D0, 0x1001D8), (0x1410F4, 0x141100)  # lui a0 / addiu a0 with the segment's end
CUTINS, COMMON = "BTL/TCI.BIN", "BTL/TRICMN.BIN"  # COMMON has translated pictures: a copy per language
SECTOR = 2048


def target(word):
    return (word & 0x3FFFFFF) << 2


def sector_count(size):
    return -(-size // SECTOR)


def heap_words(end):
    words = {HEAP: end + 0x10000}
    for upper, lower in HEAP_SETUP:
        words |= {upper: 0x3C040000 | (end + 0x8000) >> 16, lower: 0x24840000 | end & 0xFFFF}
    return words


def install_code(data):
    """(new executable, {address: bytes written}, code address, code)."""
    elf = dual.Elf(data)
    base = elf.word(HEAP) - 0x10000
    if any(elf.word(address) != word for address, word in heap_words(base).items()):
        raise ValueError("unexpected heap boundary")
    count, table = struct.unpack_from("<H", data, 44)[0], struct.unpack_from("<I", data, 28)[0]
    (header, offset, size, reserve), = [
        (at, h[1], h[4], h[5]) for at in range(table, table + 32 * count, 32)
        for h in [struct.unpack_from("<8I", data, at)] if h[0] == 1 and h[2] == SEGMENT]
    if (elf.get(SEGMENT, 8) != TAG or size != reserve or offset + size != len(data)
            or not SEGMENT + size <= base or base % 16):
        raise ValueError("no widescreen segment at the end of the executable")
    if any(SEGMENT < v + m and v < base + 0x10000 for _, _, v, _, _, m, _, _ in elf.loads if v != SEGMENT):
        raise ValueError("another segment follows the widescreen one")
    code, symbols = link(base, elf.word(SEGMENT + 8))
    layer = target(elf.word(LAYER))
    if elf.word(LAYER) >> 26 != 3 or layer == SUBMIT:
        raise ValueError("the disc has no widescreen battle_layer")
    writes = {}
    for address, (before, after) in hooks(symbols, layer).items():
        if elf.get(address, len(before)) != before:
            raise ValueError(f"unexpected instruction at {address:#x}")
        writes[address] = after
    for address, native in NATIVE.items():
        if elf.word(address) >> 26 != 2 and elf.get(address) != native:
            raise ValueError(f"unexpected instruction at {address:#x}")
        writes[address] = native
    writes |= {address: struct.pack("<I", word) for address, word in heap_words(base + len(code)).items()}
    for address, value in writes.items():
        elf.put(address, value)
    elf.b += bytes(base - SEGMENT - size) + code
    struct.pack_into("<2I", elf.b, header + 16, *[base - SEGMENT + len(code)] * 2)
    return bytes(elf.b), writes, base, code


class LanguagePatch:
    """A patch the boot code applies for another language: rows that repoint
    members, then the writes into the executable."""

    def __init__(self, lba, data):
        self.lba, (_, self.rows, self.records, size, total) = lba, struct.unpack_from("<5I", data, 4)
        self.data = bytearray(data[:32 + size])
        if self.sum() != total:
            raise ValueError("damaged language patch")

    def sum(self):
        return sum(struct.unpack(f"<{len(self.data) // 4 - 8}I", self.data[32:])) & 0xFFFFFFFF

    def writes(self):
        at = 32 + 12 * self.rows
        for _ in range(self.records):
            address, size = struct.unpack_from("<2I", self.data, at)
            yield address, address + size
            at += 8 + size + -size % 4

    def row(self, key):
        """(offset of its extent in the patch, sector, sectors) of a member's row."""
        for at in range(32, 32 + 12 * self.rows, 12):
            row, lba, count = struct.unpack_from("<3I", self.data, at)
            if row == key:
                return at + 4, lba, count
        return None

    def repoint(self, at, lba, count):
        struct.pack_into("<2I", self.data, at, lba, count)
        struct.pack_into("<I", self.data, 20, self.sum())


def language_patches(disc):
    dummy = disc.m["DMY/DMY.BIN"]
    data = disc.read("DMY/DMY.BIN")
    return [LanguagePatch(dummy.extent_lba + at // SECTOR, data[at:at + 0x100000])
            for at in range(0, len(data), SECTOR) if data[at:at + 8] == b"ZHTP\1\0\0\0"]


def build(source, output, package, *, replace=False):
    if source.resolve() == output.resolve():
        raise ValueError("output aliases the input disc")
    if output.exists() and not replace:
        raise FileExistsError(output)
    disc, data = dual.Disc(source), Package(package)
    executable, writes, base, code = install_code(disc.read(EXE))
    patches = language_patches(disc)
    ours = [(a, a + len(b)) for a, b in writes.items()] + [(base, base + len(code))]
    if any(a < end and start < b for patch in patches for start, end in patch.writes() for a, b in ours):
        raise ValueError("a language patch writes over the battle code")

    spots = {}  # what changes in place: sector -> [(offset, bytes)]
    for name in LEVEL:
        entry, segments = disc.m[f"BTL/{name}.BIN"], disc.read(f"BTL/{name}.SEG")
        new, table, spans = data.patch(name, disc.read(f"BTL/{name}.BIN"), segments)
        if len(new) != entry.size:
            raise ValueError(f"{name} changes its size")
        spots[entry.extent_lba] = [(a, new[a:b]) for a, b in spans]
        if table != segments:
            spots[disc.m[f"BTL/{name}.SEG"].extent_lba] = [(0, table)]

    # The cut-ins grow into the room of the common pictures, which move to the
    # end; the files between the two slide towards the front. The common pictures
    # have a copy for each language, and one file takes them all.
    cutins, table, _ = data.patch("TCI", disc.read(CUTINS), disc.read("BTL/TCI.SEG"))
    spots[disc.m["BTL/TCI.SEG"].extent_lba] = [(0, table)]
    entry, segments = disc.m[COMMON], disc.read("BTL/TRICMN.SEG")
    catalog, copies, common, pointers = disc.vmap(), {}, b"", []
    key, lba, _ = catalog[COMMON]
    if any(patch.row(catalog[f"BTL/{name}.BIN"][0]) for patch in patches for name in (*LEVEL, "TCI")):
        raise ValueError("a language has its own copy of an animation archive")
    if lba != entry.extent_lba:
        raise ValueError("the sector table does not match the directory")
    for at in [lba, *(row[1] for row in (patch.row(key) for patch in patches) if row)]:
        if at in copies:
            continue
        with source.open("rb") as f:
            f.seek(at * SECTOR)
            new, table, _ = data.patch("TRICMN", f.read(entry.size), segments)
        copies[at] = len(common) // SECTOR
        common += new + bytes(-len(new) % SECTOR)
    spots[disc.m["BTL/TRICMN.SEG"].extent_lba] = [(0, table)]
    sectors = sector_count(len(new))

    members = {EXE: executable, COMMON: common, CUTINS: cutins}
    first, last = disc.m[COMMON].extent_lba, disc.m[CUTINS].extent_lba
    shift = sector_count(len(cutins)) - sector_count(disc.m[CUTINS].size)
    place = {CUTINS: last - shift}
    for name, m in disc.m.items():
        if first < m.extent_lba < last:
            members[name], place[name] = disc.read(name), m.extent_lba - shift

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        staged = Path(folder) / "image.iso"
        subprocess.run(["cp", "-c", source, staged], check=True)
        proof = append_members(staged, disc.m, members, allowed_udf=set(members), catalog_policy="inherit",
                               place=place)
        verify_relocation(staged, disc.m, members, proof)
        start = proof["changes"][COMMON][0]
        for patch in patches:
            if row := patch.row(key):
                patch.repoint(row[0], start + copies[row[1]], sectors)
                spots[patch.lba] = [(0, bytes(patch.data))]
                pointers.append({"patch": patch.lba, "sector": start + copies[row[1]], "sectors": sectors})
        spans = [(lba * SECTOR + at, lba * SECTOR + at + len(new)) for lba, items in spots.items() for at, new in items]
        with staged.open("r+b") as f:
            for lba, items in spots.items():
                for at, new in items:
                    f.seek(lba * SECTOR + at)
                    f.write(new)
        final = dual.Disc(staged)
        with staged.open("rb") as f:
            for lba, items in spots.items():
                for at, new in items:
                    f.seek(lba * SECTOR + at)
                    if f.read(len(new)) != new:
                        raise ValueError("battle data readback differs")
        if any(final.read(name) != value for name, value in members.items()):
            raise ValueError("readback differs")
        verify_untouched(source, staged, [*proof["touched_spans"], *spans])
        report = {"edition": "sp", "input": dual.disc_identity(source), "output": dual.disc_identity(staged),
                  "code": {"address": base, "size": len(code), "sha256": hashlib.sha256(code).hexdigest()},
                  "elf_words": {hex(a): b.hex() for a, b in sorted(writes.items())},
                  "package": {"sha256": hashlib.sha256(package.read_bytes()).hexdigest()},
                  "changed_bytes": sum(b - a for a, b in spans), "language_copies": pointers}
        receipt = Path(folder) / "verified.json"
        receipt.write_text(json.dumps(report, indent=2) + "\n")
        dual.publish(staged, output, receipt, output.with_suffix(".receipt.json"))
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("package", type=Path)
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    build(args.source, args.output, args.package, replace=args.replace)
