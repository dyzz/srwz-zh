"""The 16:9 battle data of one edition as a frozen patch of its archives.

docs/battle-wide-re1 bakes the scripts, cut-ins and backgrounds, which takes
minutes, a compiler and the drawings. `pack` lays the result into the archives
once and keeps, member by member, what differs from the disc's bytes; `patch`
needs nothing but that file. The scripts and backgrounds keep their places. If
one outgrows its room, the ones after it are packed tighter and move until the
archive is level again. The cut-ins and common pictures (MOVED) take the room
they need, and battle.py puts the archive elsewhere.

usage: battle_data.py pack DISC.iso OUT.pack --files DIR [DIR ...] --own DIR --japanese JP.iso
       DISC: a Chinese disc. DIR: baked members, decoded, NAMEnnnn.dat or
       TBGnnn.bin; a later DIR wins. Every member that DISC has changed must be
       in one that was baked from DISC (SRWZ_DISC), named by --own.
       battle_data.py check DISC.iso PACK [--tables]
       Does PACK fit DISC? --tables: only that it is the same edition, which
       the Japanese disc can tell. A member that changed since is named; bake
       it again from DISC and pack:
         SRWZ_EDITION=... SRWZ_DISC=DISC.iso bake_wide_library.py OUT.csv --files DIR --only TWP:630 TRICMN
         (backgrounds: bake_wide_backgrounds.py DIR 80)
"""
import argparse
import hashlib
import json
import lzma
import multiprocessing
import struct
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
from srwz import codec  # noqa: E402

MAGIC = b"SRWZBW01"
LEVEL = "TWP", "TBG"
MOVED = "TCI", "TRICMN"
PLAIN = "TRICMN"  # not compressed


def sha(data):
    return hashlib.sha256(data).hexdigest()


def offsets(segments):
    return list(struct.unpack(f"<{len(segments) // 4}I", segments))


def slots(archive, table):
    return [archive[a:b] for a, b in zip(table, table[1:])]


def same(m, old):
    """Is it the member the package was made for? Its tail is taken over as it is: the pictures, translated or not."""
    return len(old) == m["old"] and sha(old[:len(old) - m["tail"]]) == m["old_sha256"]


class Package:
    def __init__(self, path):
        data = Path(path).read_bytes()
        if data[:8] != MAGIC:
            raise ValueError("no battle package")
        try:
            data = lzma.decompress(data[8:])
        except lzma.LZMAError as error:
            raise ValueError("damaged battle package") from error
        size = int.from_bytes(data[:4], "little")
        self.index, self.literals = json.loads(data[4:4 + size]), data[4 + size:]

    def check(self, disc, common=(), *, tables=False):
        """Refuse a disc the package was not made for; `tables`: another edition's.
        `common`: the other languages' copies of TRICMN."""
        for name, entry in self.index.items():
            segments = disc.read(f"BTL/{name}.SEG")
            if sha(segments) != entry["segments"]:
                raise ValueError(f"{name}.SEG is not the one the battle package was made for: another edition's?")
        stale = [] if tables else list(dict.fromkeys(  # named as bake_wide_library.py --only wants it
            name if name == PLAIN else f"{name}:{m['member']}" for name, entry in self.index.items()
            for archive in [disc.read(f"BTL/{name}.BIN"), *(common if name == PLAIN else ())]
            for old in [slots(archive, offsets(disc.read(f"BTL/{name}.SEG")))]
            for m in entry["members"] if not same(m, old[m["member"]])))
        if stale:
            raise ValueError(f"changed since the battle package was made: {' '.join(stale)}. Bake them again from "
                             "this disc and pack: see tools/widescreen/battle_data.py")

    def patch(self, name, archive, segments):
        """(new archive, new segment table, changed spans of the archive)."""
        entry = self.index[name]
        if sha(segments) != entry["segments"]:
            raise ValueError(f"{name}.SEG is not the one the battle package was made for")
        table, out, spans = entry["table"], bytearray(), []
        members = {m["member"]: m for m in entry["members"]}
        for n, old in enumerate(slots(archive, offsets(segments))):
            new = self.member(name, members[n], old) if n in members else old
            if len(out) != table[n] or len(new) != table[n + 1] - table[n]:
                raise ValueError(f"{name}:{n} does not fit its place")
            if archive[len(out):len(out) + len(new)] != new:
                spans.append((len(out), len(out) + len(new)))
            out += new
        return bytes(out), struct.pack(f"<{len(table)}I", *table), spans

    def member(self, name, m, old):
        if not same(m, old):
            raise ValueError(f"{name}:{m['member']} is not the one the battle package was made for: pack it again")
        out, literal = bytearray(), m["literal"]
        for skip, start, length in zip(*[iter(m["copies"])] * 3):
            out += self.literals[literal:literal + skip] + old[start:start + length]
            literal += skip
        out += self.literals[literal:literal + m["new"] - len(out)]
        if sha(out[:len(out) - m["tail"]]) != m["new_sha256"]:
            raise ValueError(f"{name}:{m['member']} comes out wrong")
        return bytes(out)


def difference(name, n, old, new, literals):
    copies, at = [], 0
    m = {"member": n, "old": len(old), "new": len(new), "literal": len(literals), "tail": 0}
    for start, source, length in codec.copied_ranges(old, new):
        copies += start - at, source, length
        literals += new[at:start]
        at = start + length
        if name == PLAIN and at == len(new) and source + length == len(old):
            m["tail"] = length
    literals += new[at:]
    tail = m["tail"]
    m |= {"old_sha256": sha(old[:len(old) - tail]), "new_sha256": sha(new[:len(new) - tail]), "copies": copies}
    return m


def encode(task):
    """The member in `room` bytes if it fits, else at its natural size."""
    slot, data, room = task
    try:
        if not room:
            raise codec.CodecWorkerError("no limit")
        out = codec.splice_stream(slot, data, max_output_size=room)
    except codec.CodecWorkerError:
        out = codec.splice_stream(slot, data)
    size = max(room, len(out))
    return out + bytes(size - len(out) + -size % 16)


def lay(name, old, new, pool):
    """Every member of an archive in its place, or the ones after it moved."""
    tasks = {n: (old[n], data, len(old[n])) for n, data in new.items()}
    done = dict(zip(tasks, pool.map(encode, tasks.values(), 1)))
    out, late = [], 0
    for n, slot in enumerate(old):
        room = len(slot) - late
        if late and room > 0:
            data = new[n] if n in new else codec.decode_production(slot).output
            slot = encode((slot, data, room))
        else:
            slot = done.get(n, slot)
        late = len(slot) - room
        out.append(slot)
        if late:
            print(f"{name}:{n} ends {late} bytes late")
    if late:
        raise ValueError(f"{name} is {late} bytes too large")
    return out


def baked(folders, name, n):
    for folder in reversed(folders):
        for path in (folder / f"{name}{n:04d}.dat", folder / f"{name}{n:03d}.bin"):
            if path.exists():
                return path
    return None


def pack(disc, source, out, folders, own):
    index, literals = {}, bytearray()
    with multiprocessing.get_context("spawn").Pool(4) as pool:
        for name in (*LEVEL, *MOVED):
            segments = disc.read(f"BTL/{name}.SEG")
            table = offsets(segments)
            if segments != source.read(f"BTL/{name}.SEG"):
                raise ValueError(f"{name}.SEG differs from the Japanese disc")
            old = slots(disc.read(f"BTL/{name}.BIN"), table)
            new = {}
            for n, japanese in enumerate(slots(source.read(f"BTL/{name}.BIN"), table)):
                path = baked([*folders, *own], name, n)
                if path is None:
                    continue
                if old[n] != japanese and path.parent not in own:
                    raise ValueError(f"{name}:{n} is another one on this disc: bake it from there (--own)")
                data = path.read_bytes()
                if data != (old[n] if name == PLAIN else codec.decode_production(old[n]).output):
                    new[n] = data
            if name in LEVEL:
                laid = lay(name, old, new, pool)
            else:
                if name != PLAIN:
                    new = dict(zip(new, pool.map(encode, [(old[n], data, 0) for n, data in new.items()], 1)))
                laid = [new.get(n, slot) for n, slot in enumerate(old)]
                if any(len(slot) % 16 for slot in laid):
                    raise ValueError(f"{name} loses its alignment")
            ends = [0]
            for slot in laid:
                ends.append(ends[-1] + len(slot))
            index[name] = {"segments": sha(segments), "table": ends,
                           "members": [difference(name, n, a, b, literals)
                                       for n, (a, b) in enumerate(zip(old, laid)) if a != b]}
            print(name, len(new), "members baked,", len(index[name]["members"]), "slots changed,", len(literals), "bytes kept so far")
    head = json.dumps(index, separators=(",", ":")).encode()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(MAGIC + lzma.compress(len(head).to_bytes(4, "little") + head + bytes(literals), preset=6))
    package = Package(out)
    for name in (*LEVEL, *MOVED):
        package.patch(name, disc.read(f"BTL/{name}.BIN"), disc.read(f"BTL/{name}.SEG"))
    print(out, out.stat().st_size, "bytes")


def main():
    sys.path.insert(0, str(TOOLS / "widescreen"))
    from zh_hant.assemble_dual import Disc
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in "pack", "check":
        command = commands.add_parser(name)
        command.add_argument("disc", type=Path)
        command.add_argument("package", type=Path)
        if name == "check":
            command.add_argument("--tables", action="store_true")
            continue
        command.add_argument("--files", type=Path, nargs="+", required=True)
        command.add_argument("--own", type=Path, nargs="*", default=[])
        command.add_argument("--japanese", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "pack":
        pack(Disc(args.disc), Disc(args.japanese), args.package, args.files, args.own)
        return
    try:
        disc, common = Disc(args.disc), []
        if not args.tables:
            from battle import common_copies, language_patches
            common = [data for _, data in common_copies(disc, language_patches(disc))]
        Package(args.package).check(disc, common, tables=args.tables)
    except ValueError as error:
        raise SystemExit(f"{args.package}: {error}")


if __name__ == "__main__":
    main()
