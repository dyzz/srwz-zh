"""Put the 16:9 battle into a widescreen disc of any edition.

Runs after build.py, whose segment it extends by the battle code
(battle_code.py), and before the music player, which starts where that ends.
The animations come out of a frozen package (battle_data.py). In 4:3 the game
draws what it always did. The receipt goes on from build.py's, if that lies
beside the input: from the assembled disc to this one.

usage: battle.py EDITION INPUT.iso OUTPUT.iso PACKAGE [--replace]     (EDITION: original, best, sp)
"""
import argparse
from dataclasses import dataclass
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "widescreen")]
from battle_code import hooks, layer_call, link, native  # noqa: E402
from battle_data import LEVEL, MAGIC, Package  # noqa: E402
from special_disc.iso_relocation import append_members, verify_relocation, verify_untouched  # noqa: E402
from zh_hant import assemble_dual as dual  # noqa: E402

TAG = b"SRWZAR01"  # build.py's segment: tag, address of wide_enabled, panels, on SP the HUD code


@dataclass(frozen=True)
class Heap:
    segment: int  # where build.py put its segment, the heap behind it
    end: int      # the word that says where the heap begins
    setup: tuple  # lui a0 / addiu a0 with the segment's end
    spare: int    # what lies between the two


MAIN_SETUP = (0x1001D0, 0x1001D8), (0x140644, 0x140650)
HEAPS = {"original": Heap(0x7A0000, 0x3F3FB4, MAIN_SETUP, 0), "best": Heap(0x7A0000, 0x3F4734, MAIN_SETUP, 0),
         "sp": Heap(0x8C0000, 0x44E734, ((0x1001D0, 0x1001D8), (0x1410F4, 0x141100)), 0x10000)}
CUTINS, COMMON = "BTL/TCI.BIN", "BTL/TRICMN.BIN"  # COMMON has translated pictures: a copy per language
SECTOR = 2048
HEAP_UNIT = 4096  # vocal_bgm/build_image.py expects the heap whole units after the panels


def target(word):
    return (word & 0x3FFFFFF) << 2


def sector_count(size):
    return -(-size // SECTOR)


def heap_words(heap, end):
    words = {heap.end: end + heap.spare}
    for upper, lower in heap.setup:
        words |= {upper: 0x3C040000 | (end + 0x8000) >> 16, lower: 0x24840000 | end & 0xFFFF}
    return words


def install_code(edition, data):
    """(new executable, {address: bytes written}, code address, code)."""
    elf, heap = dual.Elf(data), HEAPS[edition]
    segment, base = heap.segment, elf.word(heap.end) - heap.spare
    if any(elf.word(address) != word for address, word in heap_words(heap, base).items()):
        raise ValueError("unexpected heap boundary")
    count, table = struct.unpack_from("<H", data, 44)[0], struct.unpack_from("<I", data, 28)[0]
    (header, offset, size, reserve), = [
        (at, h[1], h[4], h[5]) for at in range(table, table + 32 * count, 32)
        for h in [struct.unpack_from("<8I", data, at)] if h[0] == 1 and h[2] == segment]
    if (elf.get(segment, 8) != TAG or size != reserve or offset + size != len(data)
            or not segment + size <= base or base % 16):
        raise ValueError("no widescreen segment at the end of the executable")
    if any(segment < v + m and v < base + heap.spare for _, _, v, _, _, m, _, _ in elf.loads if v != segment):
        raise ValueError("another segment follows the widescreen one")
    code, symbols = link(edition, base, elf.word(segment + 8))
    call = elf.word(layer_call(symbols))
    layer = target(call)
    if call >> 26 != 3 or layer == symbols["submit_bins"]:
        raise ValueError("the disc has no widescreen battle_layer")
    writes = {}
    for address, (before, after) in hooks(edition, symbols, layer).items():
        if elf.get(address, len(before)) != before:
            raise ValueError(f"unexpected instruction at {address:#x}")
        writes[address] = after
    for address, own in native(symbols).items():
        if elf.word(address) >> 26 != 2 and elf.get(address) != own:
            raise ValueError(f"unexpected instruction at {address:#x}")
        writes[address] = own
    end = base + -(-len(code) // HEAP_UNIT) * HEAP_UNIT
    writes |= {address: struct.pack("<I", word) for address, word in heap_words(heap, end).items()}
    for address, value in writes.items():
        elf.put(address, value)
    elf.b += bytes(base - segment - size) + code
    struct.pack_into("<2I", elf.b, header + 16, *[base - segment + len(code)] * 2)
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


def common_copies(disc, patches):
    """[(sector, data)] of the common pictures, the disc's own first, then what the languages have instead."""
    entry, (key, lba, _) = disc.m[COMMON], disc.vmap()[COMMON]
    if lba != entry.extent_lba:
        raise ValueError("the sector table does not match the directory")
    copies = []
    with disc.path.open("rb") as f:
        for at in dict.fromkeys([lba, *(row[1] for row in (patch.row(key) for patch in patches) if row)]):
            f.seek(at * SECTOR)
            copies.append((at, f.read(entry.size)))
    return copies


def wide_receipt(edition, source):
    """build.py's receipt for `source`; without one, the start of a new one."""
    identity, path = dual.disc_identity(source), source.with_suffix(".receipt.json")
    if not path.exists():
        return {"edition": edition, "input": identity, "output": identity, "elf_words": {}}
    receipt = json.loads(path.read_text())
    if (receipt["edition"], receipt["output"]) != (edition, identity):
        raise ValueError(f"{path} is the receipt of another disc")
    return receipt


def build(edition, source, output, package, *, replace=False):
    if source.resolve() == output.resolve():
        raise ValueError("output aliases the input disc")
    if output.exists() and not replace:
        raise FileExistsError(output)
    exe = dual.EDITIONS[edition].exe
    disc, data, wide = dual.Disc(source), Package(package), wide_receipt(edition, source)
    executable, writes, base, code = install_code(edition, disc.read(exe))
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
    segments = disc.read("BTL/TRICMN.SEG")
    catalog, copies, common, pointers = disc.vmap(), {}, b"", []
    key = catalog[COMMON][0]
    if any(patch.row(catalog[f"BTL/{name}.BIN"][0]) for patch in patches for name in (*LEVEL, "TCI")):
        raise ValueError("a language has its own copy of an animation archive")
    for at, old in common_copies(disc, patches):
        new, table, _ = data.patch("TRICMN", old, segments)
        copies[at] = len(common) // SECTOR
        common += new + bytes(-len(new) % SECTOR)
    spots[disc.m["BTL/TRICMN.SEG"].extent_lba] = [(0, table)]
    sectors = sector_count(len(new))

    members = {exe: executable, COMMON: common, CUTINS: cutins}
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
        elf = dual.Elf(executable)
        words = [*wide["elf_words"], *(hex(a + i) for a, b in sorted(writes.items()) for i in range(0, len(b), 4))]
        battle = {"input": wide["output"],
                  "code": {"address": base, "size": len(code), "sha256": hashlib.sha256(code).hexdigest()},
                  "package": {"format": MAGIC.decode(), **dual.disc_identity(package)},
                  "changed_bytes": sum(b - a for a, b in spans), "language_copies": pointers}
        report = wide | {"output": dual.disc_identity(staged),
                         "elf_words": {a: elf.word(int(a, 16)) for a in words}, "battle": battle}
        receipt = Path(folder) / "verified.json"
        receipt.write_text(json.dumps(report, indent=2) + "\n")
        dual.publish(staged, output, receipt, output.with_suffix(".receipt.json"))
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("edition", choices=HEAPS)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("package", type=Path)
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    build(args.edition, args.source, args.output, args.package, replace=args.replace)
