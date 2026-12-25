"""Bake every battle script and cut-in of the SP disc for 16:9 and list what
comes out: one row per member of TWP, TCI, TICI and TRICMN with its decoded
sizes and the hash of the new bytes. note: "full screen only" where what paired
and split turns need besides did not fit. One that is too large fails the run.

usage: bake_wide_library.py OUT.csv [--files DIR] [--workers 4] [--only TWP:630 TRICMN]
       (DIR gets the changed members, decoded; game data, keep in work/)
SRWZ_SP_DISC=ISO bakes the members of another disc, for those it has changed.
"""
import argparse
import csv
import multiprocessing
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from bake_wide_pieces import Baker
from wide_player import archive, media
from script_assets import ARCHIVES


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


def work(args):
    entries, files = args
    rows = []
    with TemporaryDirectory() as tmp:
        b = Baker(tmp)
        for name, entry in entries:
            for n, old, (new, stats) in bake(b, name, entry):
                note = "too large" if stats.get("too large") else "full screen only" if stats.get("full screen only") else ""
                rows.append((name, n, len(old), len(new), int(new != old), sha256(new).hexdigest(), note))
                if files and new != old:
                    (files / f"{name}{n:04d}.dat").write_bytes(new)
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--files", type=Path)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--only", nargs="+", metavar="ARCHIVE:N")
    args = p.parse_args()
    entries = [e for e in members() if not args.only or (e[0] if e[1] is None else f"{e[0]}:{e[1]}") in args.only]
    if args.only and len(entries) != len(args.only):
        p.error("no such member")
    if args.files:
        args.files.mkdir(parents=True, exist_ok=True)
    with multiprocessing.get_context("spawn").Pool(args.workers) as pool:
        parts = pool.map(work, [(entries[k::args.workers], args.files) for k in range(args.workers)], 1)
    rows = sorted((r for part in parts for r in part), key=lambda r: (list(ARCHIVES).index(r[0]), r[1]))
    with args.out.open("w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow("archive member old new changed sha256 note".split())
        w.writerows(rows)
    print(len(rows), "members,", sum(r[4] for r in rows), "changed,", sum(r[3] - r[2] for r in rows), "bytes more")
    for note in ("full screen only", "too large"):
        print(note + ":", *(f"{r[0]}:{r[1]}" for r in rows if r[6] == note))
    return any(r[6] == "too large" for r in rows)


if __name__ == "__main__":
    sys.exit(main())
