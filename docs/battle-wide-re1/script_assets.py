"""Walk the animation archives via the same tables as asset_chunk and parse_resource.

SRWZ_EDITION=original or best reads those discs instead of Special Disc's.
What is listed by file, here and in the scripts that use this, goes by SP's
numbers: sp_number says which one a file is."""

from collections import Counter
import csv
from dataclasses import dataclass
from functools import lru_cache
import os
from pathlib import Path
import re
import struct
import sys

DOC = Path(__file__).resolve().parent
ROOT = DOC.parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "decomp/sp/matching")]
from srwz.codec import decode_production  # noqa: E402
from srwz.iso9660 import member_map, scan_iso9660  # noqa: E402
from test_key_streams import stream  # noqa: E402

EDITION = os.environ.get("SRWZ_EDITION", "sp")
JP = ROOT.parent / "srwz-zh/build/iso/sources" / {
    "sp": "Super Robot Taisen Z - Special Disc [J].iso", "original": "original.iso", "best": "best.iso"}[EDITION]
# The disc the archives are read from; a Chinese one where it has other members.
DISC = Path(os.environ.get("SRWZ_DISC", JP))
# To look at what was baked before it is on a disc: the folder of bake_wide_library.py --files, whose members stand
# in for the disc's. Or some, with a colon between: the first that has a member gives it.
BAKED = [Path(p) for p in os.environ.get("SRWZ_BAKED", "").split(os.pathsep) if p]


def read_table(path):
    """A table of bake_wide_library.py, by member."""
    with open(path) as f:
        return {(r["archive"], int(r["member"])): r for r in csv.DictReader(f)}


def require(ok, where):
    if not ok:
        raise ValueError(where)


def fmt(data, offset, layout):
    return struct.unpack_from("<" + layout, data, offset)


def words(data, at, n):
    if at < 0 or at % 4 or at + 4 * n > len(data):
        raise ValueError("word table extent")
    return struct.unpack_from(f"<{n}I", data, at)


ARCHIVES = {"TWP": 1263, "TRB": 338, "TCI": 171, "TICI": 229, "TBA": 11, "TRICMN": 5, "TBG": 155}
if EDITION != "sp":
    ARCHIVES |= {"TWP": 1244, "TRB": 335, "TICI": 217, "TBG": 150}


@lru_cache(None)
def sp_numbers():
    """{(archive, member of this edition): (member of SP, same)}, by
    match_mainline.py. same: it is byte for byte. If not, it is other, or for
    The Best original, the same as there; SP's is what it was made into."""
    if EDITION == "sp":
        return {(name, n): (n, "same") for name, count in ARCHIVES.items() for n in range(count)}
    with (DOC / "wide-mainline.csv").open() as f:
        return {(r["archive"], int(r["member"])): (int(r["sp"]), r[EDITION]) for r in csv.DictReader(f)}


def sp_number(name, n):
    return sp_numbers()[name, n][0]


@lru_cache(None)
def members(disc=DISC):
    return member_map(scan_iso9660(disc))


def kept_in(words):
    """The chain of hud_regular_matte in these instructions: lw t5, a first depth in t6, then `beq t5,t6` with the
    next step to t6 in its delay slot, for as long as it goes."""
    for i in range(len(words) - 4):
        if words[i] != 0x8CAD0018 or words[i + 1] >> 16 != 0x3C0E or words[i + 2] >> 16 != 0x35CE:
            continue
        z, out, i = (words[i + 1] & 0xFFFF) << 16 | words[i + 2] & 0xFFFF, [], i + 3
        while i + 1 < len(words) and words[i] >> 16 == 0x11AE:
            out.append(z >> 4)
            if words[i + 1] >> 16 != 0x25CE:
                break
            z += (words[i + 1] & 0xFFFF ^ 0x8000) - 0x8000
            i += 2
        return tuple(out)
    return ()


@lru_cache(None)
def fills_kept(disc=DISC):
    """The depths, GS Z >> 4, whose plain fills a disc's program (tools/widescreen/hud.S) shows 4/3 as wide as every
    picture beside them. Of a bake with no disc yet: what hud.S has now."""
    if disc != JP:
        return tuple(z for name, r in members(disc).items() if name.startswith("SLPS_") for z in kept_in(program_words(disc, r)))
    text = (ROOT / "tools/widescreen/hud.S").read_text().partition("hud_regular_matte:\n")[0].rpartition("hud_scene_checked:")[2]
    steps = re.findall(r"^\s+(?:li|addiu)\s+\$t6,(?:\$t6,)?(-?)(0x[0-9a-f]{3,5})\b", text, re.M)
    depths = [int(s + v, 16) for s, v in steps]
    return tuple(sum(depths[:i + 1]) >> 4 for i in range(len(depths)))


def program_words(disc, record):
    with disc.open("rb") as f:
        f.seek(record.extent_lba * 2048)
        data = f.read(record.size & ~3)
    return struct.unpack(f"<{len(data) // 4}I", data)


class Archive:
    def __init__(self, name, disc=DISC):
        self.name, self.disc = name, disc
        directory, blob = (members(disc)[f"BTL/{name}.{k}"] for k in ("SEG", "BIN"))
        with disc.open("rb") as fp:
            fp.seek(directory.extent_lba * 2048)
            self.offsets = words(fp.read(directory.size), 0, ARCHIVES[name] + 1)
        require(
            directory.size == 4 * len(self.offsets)
            and self.offsets[0] == 0
            # The Chinese discs keep the other languages' copies behind it.
            and (self.offsets[-1] == blob.size or name == "TRICMN" and self.offsets[-1] < blob.size),
            "archive bounds",
        )
        require(
            all(
                a < b and not (a | b) % 16
                for a, b in zip(self.offsets, self.offsets[1:])
            ),
            "segment alignment",
        )
        self.base = blob.extent_lba * 2048

    def read(self, index, own=False):
        """The decoded member. own: the disc's, whatever is baked."""
        require(0 <= index < len(self.offsets) - 1, "archive index")
        for folder in () if own else BAKED:
            if (baked := folder / f"{self.name}{index:04d}.dat").exists():
                return baked.read_bytes()
        start, end = self.offsets[index : index + 2]
        with self.disc.open("rb") as fp:
            fp.seek(self.base + start)
            raw = fp.read(end - start)
        require(len(raw) == end - start, "short archive read")
        return raw if self.name == "TRICMN" else decode_production(raw).output

    def file(self, index, own=False):
        """(decoded member, its script blocks); none in an empty one."""
        data = self.read(index, own)
        return data, list(self.resources(index, data))

    def resources(self, index, data):
        if self.name == "TRICMN":
            # load_world installs two banks from the shared segment. The
            # three random triple attack segments are plain resources.
            if index == 1:
                offsets = words(self.read(0), 0, 5)
                require(offsets[0] == 0 and offsets[-1] == len(data), "common table")
                for bank, i in ((11, 0), (9, 1)):
                    yield bank, offsets[i], offsets[i + 1]
            elif 2 <= index <= 4:
                yield 2, 0, len(data)
            return
        if len(data) == 64:
            return
        # asset_chunk(0x1CA650) uses a count, data origin and 8-byte pairs.
        count, base, t0, n0, t1, n1, end = words(data, 0, 7)
        require(
            count == 2
            and base == 32
            and not t0
            and t1 == n0
            and t1 + n1 == end
            and base + end == len(data)
            and n0 >= 12
            and n0 % 4 == 0,
            "asset chunks",
        )
        offsets = words(data, base, n0 // 4)
        origin = base + t1
        require(offsets[0] == 0 and offsets[1] >= 8, "resource flags")
        flags = words(data, origin, 1)[0]
        if self.name == "TWP":
            banks = [k + 2 for k in range(5) if flags & (1 << k)]
        else:
            banks = [{"TRB": 0, "TCI": 7, "TICI": 8, "TBA": 10}[self.name]]
        require(len(offsets) >= len(banks) + 2, "short asset table")
        for j, bank in enumerate(banks, 1):
            a, b = offsets[j : j + 2]
            require(a < b <= n1 and (a | b) % 16 == 0, "resource boundaries")
            yield bank, origin + a, origin + b


@dataclass(frozen=True)
class Resource:
    start: int
    end: int
    groups: tuple
    items: tuple
    table: tuple


def resource(data, start, end):
    require(0 <= start <= end - 8 and end <= len(data), "resource extent")
    _, groups, sequences, items = data[start : start + 4]
    p = start + 4 + 4 * groups
    require(p + 4 + 2 * items <= end and items % 2 == 0, "item alignment")
    # The next group's offset terminates the previous group. Equal offsets
    # describe zero items and must not be treated as one more reference.
    g = tuple(data[start + 4 : p + 1 : 4])
    require(
        len(g) == groups + 1
        and g[0] == 0
        and tuple(sorted(g)) == g
        and 0 <= items - g[-1] <= 1,
        "group offsets",
    )
    pairs = tuple(struct.iter_unpack("<BB", data[p + 4 : p + 4 + 2 * g[-1]]))
    require(all(k < sequences for k, _ in pairs), "sequence id")
    p += 4 + items * 2
    refs = words(data, p, sequences + 1)
    base = p + 4 * (sequences + 1)
    table = tuple(base + 4 * offset for offset in refs)
    require(
        not refs[0]
        and 0 <= end - table[-1] < 16
        and all(a < b for a, b in zip(table, table[1:])),
        "sequence offsets",
    )
    return Resource(start, end, g, pairs, table)


def high(word):
    """What wide_tracks.py keeps in the two bits of a track offset that
    the game shifts out: hundreds of 256 of the track count in the first
    track's, of the parent's number in any other's. The disc has none."""
    return word >> 30 << 8


def tracks(data, seq, stop):
    """Return the camera at -1, root at 0, and children in allocation order."""
    require(seq + 8 <= stop <= len(data), "sequence size")
    n, camera = data[seq], data[seq + 1]
    n += high(words(data, seq + 4, 1)[0])
    offsets = tuple(q & 0x3FFFFFFF for q in words(data, seq + 4, n + 1))
    base = seq + 8 + 4 * n
    require(n and camera <= 1 and base + offsets[-1] * 4 == stop, "track offsets")
    if any(a >= b for a, b in zip(offsets, offsets[1:])) or bool(camera) != bool(offsets[0]):
        # Some lie in other sequences: wide_files.share.
        if camera:
            yield -1, base, track_end(data, base, -1)
        for j, a in enumerate(offsets[:-1]):
            p = base + 4 * (a - (a >> 29 << 30))
            require(not j or parent(data, seq, j, p) < j, "track parent order")
            yield j, p, track_end(data, p, j)
        return
    if camera:
        yield -1, base, base + 4 * offsets[0]
    for j, (a, b) in enumerate(zip(offsets, offsets[1:])):
        p = base + 4 * a
        require(a < b and (not j or parent(data, seq, j, p) < j), "track parent order")
        yield j, p, base + 4 * b


def parent(data, seq, j, p):
    """The parent of track j at p, for j > 0."""
    return data[p] + high(words(data, seq + 4 + 4 * j, 1)[0])


# Bytes a child has between its count and its first key, by kind.
HEAD = {128: 4, 129: 8, 130: 4, 131: 4}


def first_key(data, j, p):
    return p + 4 + (HEAD.get(data[p + 1], 0) if j > 0 else 0)


def walk(data, j, p):
    """[(clock, [(place, bytes) of each command])] of the keys of track j at p,
    in the order accept_key takes them, and where they end."""
    n, out = int.from_bytes(data[p + 2:p + 4], "little"), []
    p = first_key(data, j, p)
    for _ in range(n):
        clock, count, _, mask = struct.unpack_from("<HBBI", data, p)
        p += 8 + 4 * (mask & 0xFDF).bit_count()
        told = []
        for _ in range(count):
            size = 4 + 4 * data[p + 1]
            told.append((p, bytes(data[p:p + size])))
            p += size
        out.append((clock, told))
    return out, p


def track_end(data, p, j):
    """Where the keys of track j at p end."""
    return walk(data, j, p)[1]


def commands(data, j, p, end):
    """[(clock, [command bytes])] of the keys of track j."""
    keys, stop = walk(data, j, p)
    require(stop == end, "command walk")
    return [(t, [q for _, q in told]) for t, told in keys]


def decode(d, idx, p, end):
    _, k, n = fmt(d, p, "BBH")
    start = first_key(d, idx, p)
    packed = bytearray()
    stream(d, start, end, packed, Counter())
    require(n and len(packed) == 60 * n, "key count")
    return struct.pack("<III", p, start, end), bytes(packed)
