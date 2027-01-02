"""The 16:9 battle data of one edition as a frozen patch of its archives.

docs/battle-wide-re1/make_packs.py bakes the scripts, cut-ins and backgrounds,
which takes minutes, a compiler and the drawings, and `pack` lays the result
into the archives once. It keeps, member by member, what differs from the disc's
bytes, and the hashes of what baked it; `patch` needs nothing but that file. The
scripts and backgrounds keep their places. If one outgrows its room, the ones
after it are packed tighter and move until the archive is level again. The
cut-ins and common pictures (MOVED) have separate slots. Keep the cut-ins
within the v0.5.3 allocation so a longer sleeve cannot move other archives.

usage: battle_data.py DISC.iso PACK [--tables]
       Is PACK made by the present baker, and from the members DISC has? One
       that changed since is named. --tables: of DISC only that it is the same
       edition, which the Japanese disc can tell.
"""
import argparse
import csv
import hashlib
import json
import lzma
import multiprocessing
import os
import struct
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
from srwz import codec  # noqa: E402

MAGIC = b"SRWZBW02"
MAKE = "docs/battle-wide-re1/make_packs.py"
LEVEL = "TWP", "TBG"
MOVED = "TCI", "TRICMN"
PLAIN = "TRICMN"  # not compressed
STALE = 3  # exit code: the package has to be made again
# TCI on v0.5.3 occupies 25,106,656 bytes on SP and 25,106,640 on
# original/The Best. All three end immediately before TBG.
TCI_SECTORS = 12260

# What decides how a member is baked, by folder; the disc formats in tools/srwz, which only read and write, do not.
BAKER = {
    "docs/battle-wide-re1": ("bake_wide_*.py", "wide_*.py", "script_assets.py", "tbg.py", "add_background_sky.py",
                             "write_wide_shots.py", "shots.txt", "cutin-sides.csv", "unit-pushes*.csv", "picture-pushes*.csv", "shadow-pushes*.csv",
                             "wide-mainline.csv", "wide-strips.csv", "wide-unseen.csv", "wide-tails.json", "wide-ray-joins.csv",
                             "scan_wide_units.py"),
    "decomp/sp/wide": ("wide.h", "wide_view.h", "rules/*.[ch]"),
    "decomp/sp/matching": ("test_key_streams.py", "test_bindings.py", "sp.h"),
    "decomp/sp/matching/tests": tuple(f"wide_{name}.c" for name in ("bake", "geometry", "keys", "play")),
    "decomp/sp/matching/battle": ("ak.h", "ee_math.h", "frame_types.h", *(f"{name}.c" for name in (
        "append_pose", "apply_color", "basis", "blend_key", "combine_matrix", "sprite_pose", "transform_point", "view_bounds"))),
}
DRAWINGS = "work/codex-handoff"  # not in git


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    """{path: hash} of the baker's own files, its tables and the drawings."""
    folders = BAKER | {DRAWINGS: ("strips/*.png", "strips/palettes.json", "final/background-0080.idx")}
    return {str(path.relative_to(ROOT)): sha(path.read_bytes())
            for folder, names in folders.items() for name in names for path in sorted((ROOT / folder).glob(name))}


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
            raise ValueError(f"no battle package of today's format: run {MAKE}")
        try:
            data = lzma.decompress(data[8:])
        except lzma.LZMAError as error:
            raise ValueError("damaged battle package") from error
        size = int.from_bytes(data[:4], "little")
        head, self.literals = json.loads(data[4:4 + size]), data[4 + size:]
        self.sources, self.index = head["sources"], head["archives"]

    def check(self, disc, common=(), *, tables=False):
        """Refuse a package that other rules or drawings made, or for another disc; `tables`: another edition's.
        `common`: the other languages' copies of TRICMN."""
        now = sources()
        changed = sorted(k for k in now.keys() | self.sources.keys() if now.get(k) != self.sources.get(k)
                         and (k in now or not k.startswith(DRAWINGS)))  # a checkout need not have the drawings
        if changed:
            raise ValueError(f"the battle package is older than {', '.join(changed)}: run {MAKE}")
        if "TCI" in self.index and self.index["TCI"]["table"][-1] > TCI_SECTORS * 2048:
            raise ValueError(f"cut-ins exceed the reserved sectors: run {MAKE}")
        for name, entry in self.index.items():
            segments = disc.read(f"BTL/{name}.SEG")
            if sha(segments) != entry["segments"]:
                raise ValueError(f"{name}.SEG is not the one the battle package was made for: another edition's?")
        stale = [] if tables else list(dict.fromkeys(
            f"{name}:{n}" for name, entry in self.index.items()
            for archive in [disc.read(f"BTL/{name}.BIN"), *(common if name == PLAIN else ())]
            for n, (m, old) in enumerate(zip(entry["members"], slots(archive, offsets(disc.read(f"BTL/{name}.SEG")))))
            if not same(m, old)))
        if stale:
            raise ValueError(f"changed since the battle package was made: {' '.join(stale)}: run {MAKE}")

    def patch(self, name, archive, segments):
        """(new archive, new segment table, changed spans of the archive)."""
        entry = self.index[name]
        if sha(segments) != entry["segments"]:
            raise ValueError(f"{name}.SEG is not the one the battle package was made for")
        table, out, spans = entry["table"], bytearray(), []
        for n, old in enumerate(slots(archive, offsets(segments))):
            new = self.member(f"{name}:{n}", entry["members"][n], old)
            if len(out) != table[n] or len(new) != table[n + 1] - table[n]:
                raise ValueError(f"{name}:{n} does not fit its place")
            if archive[len(out):len(out) + len(new)] != new:
                spans.append((len(out), len(out) + len(new)))
            out += new
        return bytes(out), struct.pack(f"<{len(table)}I", *table), spans

    def member(self, name, m, old):
        if not same(m, old):
            raise ValueError(f"{name} is not the one the battle package was made for: run {MAKE}")
        if "copies" not in m:
            return old
        out, literal = bytearray(), m["literal"]
        for skip, start, length in zip(*[iter(m["copies"])] * 3):
            out += self.literals[literal:literal + skip] + old[start:start + length]
            literal += skip
        out += self.literals[literal:literal + m["new"] - len(out)]
        if sha(out[:len(out) - m["tail"]]) != m["new_sha256"]:
            raise ValueError(f"{name} comes out wrong")
        return bytes(out)


def ranges(task):
    return list(codec.copied_ranges(*task))


def difference(name, old, new, copied, literals):
    """copied: ranges() of the two."""
    if old == new:
        return {"old": len(old), "tail": 0, "old_sha256": sha(old)}
    copies, at = [], 0
    m = {"old": len(old), "new": len(new), "literal": len(literals), "tail": 0}
    for start, source, length in copied:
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


def once(pool, work, tasks, known, chunk=1):
    """What work makes of each task; known: {of which task: what came out}, for two editions with the same files."""
    keys = [(work.__name__, *(sha(v) if isinstance(v, bytes) else v for v in task)) for task in tasks]
    new = {key: task for key, task in zip(keys, tasks) if key not in known}
    known.update(zip(new, pool.map(work, new.values(), chunk)))
    return [known[key] for key in keys]


def lay(name, old, new, pool, done_before):
    """Every member of an archive in its place, or the ones after it moved."""
    done = dict(zip(new, once(pool, encode, [(old[n], data, len(old[n])) for n, data in new.items()], done_before)))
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


def fit_cutins(old, new, laid, pool, known, budget=TCI_SECTORS * 2048):
    """Repack only changed streams, keeping the original tokens where possible.

    A member is independently decoded, so space can be recovered anywhere
    in TCI. Try large members first. The bounded encoder verifies the full
    decoded result and pads to 16 bytes. A failed attempt at a tighter limit
    must not replace a previous successful one with a longer stream.
    """
    left = sum(map(len, laid)) - budget
    if left <= 0:
        return laid
    out = laid.copy()
    candidates = sorted(new, key=lambda i: (-len(laid[i]), i))
    step = 1024
    while left and step >= 16:
        saved = 0
        for n in candidates:
            room = len(out[n]) - min(step, left)
            if room < 16:
                continue
            stream, = once(pool, encode, [(old[n], new[n], room)], known)
            gain = len(out[n]) - len(stream)
            if gain > 0:
                out[n] = stream
                saved += gain
                left -= gain
                if not left:
                    return out
        if not saved:
            step //= 2
    raise ValueError(f"TCI is {left} bytes too large for its slot")


def content_sha(task):
    name, slot = task
    return sha(slot if name == PLAIN else codec.decode_production(slot).output)


def baked(folders):
    """{(archive, member, hash of the bytes it was baked from): (hash, its file or None if it stays)} from the
    table FOLDER.csv of each folder; a later one wins."""
    out = {}
    for folder in folders:
        with open(f"{folder}.csv") as f:
            for r in csv.DictReader(f):
                name, n, changed = r["archive"], int(r["member"]), int(r["changed"])
                if r["note"].startswith("too ") or changed and name not in (*LEVEL, *MOVED):
                    raise ValueError(f"{name}:{n} cannot be packed: {r['note'] or 'its archive stays as it is'}")
                path = folder / (f"TBG{n:03d}.bin" if name == "TBG" else f"{name}{n:04d}.dat")
                out[name, n, r["old_sha256"]] = r["sha256"], path if changed else None
    return out


def pack(disc, out, folders, made_by, done_before=None, *, workers=None):
    """made_by: sources(), as the bake found them. done_before: a dict, for the packs of one process to share."""
    known, index, literals = baked(folders), {}, bytearray()
    done_before = {} if done_before is None else done_before
    if workers is None:
        workers = int(os.environ.get("SRWZ_WORKERS", "4"))
    with multiprocessing.get_context("spawn").Pool(max(1, min(4, workers))) as pool:
        for name in (*LEVEL, *MOVED):
            segments = disc.read(f"BTL/{name}.SEG")
            old = slots(disc.read(f"BTL/{name}.BIN"), offsets(segments))
            rows = [known.get((name, n, was)) for n, was in enumerate(once(pool, content_sha, [(name, s) for s in old], done_before, 8))]
            if None in rows:
                raise ValueError("not baked from this disc: " + " ".join(f"{name}:{n}" for n, r in enumerate(rows) if not r))
            new = {n: path.read_bytes() for n, (_, path) in enumerate(rows) if path}
            wrong = [str(rows[n][1]) for n, data in new.items() if sha(data) != rows[n][0]]
            if wrong:
                raise ValueError("not what its table lists: " + ", ".join(wrong))
            if name in LEVEL:
                laid = lay(name, old, new, pool, done_before)
            else:
                streams = new
                if name != PLAIN:
                    streams = dict(zip(new, once(pool, encode, [(old[n], data, 0) for n, data in new.items()], done_before)))
                laid = [streams.get(n, slot) for n, slot in enumerate(old)]
                if name == "TCI":
                    laid = fit_cutins(old, new, laid, pool, done_before)
                if any(len(slot) % 16 for slot in laid):
                    raise ValueError(f"{name} loses its alignment")
            ends = [0]
            for slot in laid:
                ends.append(ends[-1] + len(slot))
            changed = [(a, b) for a, b in zip(old, laid) if a != b]
            copied = iter(once(pool, ranges, changed, done_before))
            index[name] = {"segments": sha(segments), "table": ends,
                           "members": [difference(name, a, b, next(copied) if a != b else (), literals) for a, b in zip(old, laid)]}
            print(out.stem, name, len(new), "members baked,", len(literals), "bytes kept so far")
    head = json.dumps({"sources": made_by, "archives": index}, separators=(",", ":")).encode()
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
    parser.add_argument("disc", type=Path)
    parser.add_argument("package", type=Path)
    parser.add_argument("--tables", action="store_true")
    args = parser.parse_args()
    disc, common = Disc(args.disc), []            # a broken disc is no fault of the package
    if not args.tables:
        from battle import common_copies, language_patches
        common = [data for _, data in common_copies(disc, language_patches(disc))]
    try:
        Package(args.package).check(disc, common, tables=args.tables)
    except ValueError as error:
        print(f"{args.package}: {error}", file=sys.stderr)
        raise SystemExit(STALE)


if __name__ == "__main__":
    main()
