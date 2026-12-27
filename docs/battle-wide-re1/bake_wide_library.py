"""Bake every battle script and cut-in of an edition for 16:9 and list what
comes out: one row per member of TWP, TCI, TICI and TRICMN with its decoded
sizes and the hashes of the new and the old bytes. note: "full screen only"
where what paired and split turns need besides did not fit. One that is too
large, or takes more nodes than the game has where the disc's did not, fails
the run. nodes: the most in one frame of a changed one (under 1,080 only of the
first target), see wide_nodes.py.
make_packs.py runs this for the discs.

usage: bake_wide_library.py OUT.csv [--files DIR] [--workers 8] [--only TWP:630 TRICMN] [--sp SP.csv SPDIR] [--but CSV]
       (DIR gets the changed members, decoded; game data, keep in work/)
SRWZ_EDITION=original or best: of that edition, else of the Special Disc.
--sp: a run for SP by the same rules. What the main editions have byte for byte
the same is taken from there, about four files in five.
SRWZ_DISC=ISO bakes the members of another disc; not with --sp, which knows the
Japanese discs only. --but: leaves out those that CSV has, baked from the same bytes.
"""
import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
import multiprocessing
import sys
from hashlib import sha256
from shutil import copyfile
from pathlib import Path
from tempfile import TemporaryDirectory

from bake_wide_pieces import Baker
import scan_wide_units
from wide_player import archive, media
from wide_nodes import nodes
from wide_tracks import compiled, native
from script_assets import ARCHIVES, BAKED, DISC, JP, sp_numbers

COLUMNS = "archive member old new changed sha256 note old_sha256 nodes".split()
FAILS = "too large", "too many nodes"


def row(name, n, old, new, note="", nodes=0):
    return name, n, len(old), len(new), int(new != old), sha256(new).hexdigest(), note, sha256(old).hexdigest(), nodes


def write_table(path, rows):
    with open(path, "w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COLUMNS)
        w.writerows(rows)


def read_table(path):
    with open(path) as f:
        return {(r["archive"], int(r["member"])): r for r in csv.DictReader(f)}


def members():
    yield from ((name, n) for name in ("TWP", "TCI", "TICI") for n in range(ARCHIVES[name]))
    yield "TRICMN", None


def bake(b, name, n):
    """(member, old bytes, (new bytes, what was done)) of one entry of members()."""
    if name != "TRICMN":
        yield n, media(name, n)[0], b.bake(name, n)
        return
    for k, new in enumerate(b.bake_common()):
        yield k, archive(name).read(k), (new, {})
    for k in (2, 3, 4):
        yield k, archive(name).read(k), b.bake(name, k)


def begin(folder, files, table, owners):
    global baker, out, known
    native(folder)
    scan_wide_units.start(owners, folder)
    baker, out, known = Baker(folder), files, table


def is_known(name, n):
    """Does --but's table have it? TRICMN's members go together."""
    return all((name, k) in known and known[name, k]["old_sha256"] == sha256(archive(name).read(k)).hexdigest()
               for k in (range(ARCHIVES[name]) if n is None else [n]))


def work(entry):
    rows, name = [], entry[0]
    if known and is_known(*entry):
        return rows
    for n, old, (new, stats) in bake(baker, *entry):
        most, over = nodes(baker, name, n, new) if new != old and name != "TRICMN" else (0, False)
        note = "too large" if stats.get("too large") else "too many nodes" if over else \
            "full screen only" if stats.get("full screen only") else ""
        rows.append(row(name, n, old, new, note, most))
        if out and new != old:
            (out / f"{name}{n:04d}.dat").write_bytes(new)
        elif out:  # none left from an earlier run
            (out / f"{name}{n:04d}.dat").unlink(missing_ok=True)
    return rows


def size(entry):
    name, n = entry
    at = archive(name).offsets
    return at[-1] if n is None else at[n + 1] - at[n]


def from_sp(entries, table, sp_files, files):
    """(entries left to bake, rows of the others). TRICMN's members go together."""
    sp, left, rows = read_table(table), [], []
    for name, n in entries:
        twin, same = (None, None) if n is None else sp_numbers()[name, n]
        if same != "same":
            left.append((name, n))
            continue
        r = sp[name, twin]
        rows.append((name, n, *(int(r[k]) for k in ("old", "new", "changed")), r["sha256"], r["note"], r["old_sha256"], int(r["nodes"])))
        if not files:
            continue
        source, target = sp_files / f"{name}{twin:04d}.dat", files / f"{name}{n:04d}.dat"
        target.unlink(missing_ok=True)
        if rows[-1][4]:
            copyfile(source, target)
            if sha256(target.read_bytes()).hexdigest() != r["sha256"]:
                raise ValueError(f"{source} is not what {table} lists")
    return left, rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--files", type=Path)
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--only", nargs="+", metavar="ARCHIVE:N")
    p.add_argument("--sp", nargs=2, type=Path, metavar=("CSV", "DIR"))
    p.add_argument("--but", type=Path, metavar="CSV")
    args = p.parse_args()
    if BAKED:
        p.error("SRWZ_BAKED is for looking at a bake: it would be baked again")
    entries = [e for e in members() if not args.only or (e[0] if e[1] is None else f"{e[0]}:{e[1]}") in args.only]
    if args.only and len(entries) != len(args.only):
        p.error("no such member")
    if args.sp and DISC != JP:
        p.error("--sp is for the Japanese disc: SRWZ_DISC may have changed what it takes over")
    if args.sp and args.files and args.files.resolve() == args.sp[1].resolve():
        p.error("--files must be another folder than --sp's: the numbers differ")
    if args.files:
        args.files.mkdir(parents=True, exist_ok=True)
    entries, taken = from_sp(entries, *args.sp, args.files) if args.sp else (entries, [])
    entries.sort(key=size, reverse=True)  # the long ones first, so that no worker is left with one at the end
    known = read_table(args.but) if args.but else {}
    with TemporaryDirectory() as tmp:
        for name in ("wide_bake", "wide_keys"):  # once for all workers
            compiled(tmp, name)
        # Unlike multiprocessing.Pool this one gives up when begin fails.
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), begin,
                                 (tmp, args.files, known, scan_wide_units.attackers())) as pool:
            parts = list(pool.map(work, entries))
    rows = sorted([*taken, *(r for part in parts for r in part)], key=lambda r: (list(ARCHIVES).index(r[0]), r[1]))
    write_table(args.out, rows)
    print(len(rows), "members,", sum(r[4] for r in rows), "changed,", sum(r[3] - r[2] for r in rows), "bytes more")
    print("most nodes:", *(f"{r[0]}:{r[1]} {r[8]}" for r in sorted(rows, key=lambda r: -r[8])[:3]))
    for note in ("full screen only", *FAILS):
        print(note + ":", *(f"{r[0]}:{r[1]}" for r in rows if r[6] == note))
    return any(r[6] in FAILS for r in rows)


if __name__ == "__main__":
    sys.exit(main())
