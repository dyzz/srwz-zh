"""Which file of Special Disc each battle file of the original Z and The Best is.

The two share their numbers; SP has more files and moved many. Most are the
same byte for byte, decoded. For the others: the SP file that shares the most
sequences, and the pictures behind them. `original` and `best`: same, or other;
best: original where The Best has the original's file, which is not SP's.

usage: match_mainline.py     (writes wide-mainline.csv; takes a minute)
"""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from multiprocessing import get_context
import os
import subprocess
import sys

NAMES = "TWP", "TRB", "TCI", "TICI", "TBG", "TRICMN"


def parts(args):
    """(archive, member, hash, hashes of its sequences and of its pictures)."""
    from script_assets import Archive, resource
    name, n = args
    archive = Archive(name)
    if name in ("TBG", "TRB"):
        return name, n, sha256(archive.read(n)).hexdigest(), []
    data, blocks = archive.file(n)
    out = []
    for bank, lo, hi in blocks:
        r = resource(data, lo, hi)
        out += [(bank, i, sha256(data[a:b]).hexdigest()) for i, (a, b) in enumerate(zip(r.table, r.table[1:]))]
    if blocks:
        out.append(("pictures", sha256(data[blocks[-1][2]:]).hexdigest()))
    return name, n, sha256(data).hexdigest(), out


def survey(edition):
    """All files of one edition, read by a process of its own."""
    import pickle
    code = "import match_mainline as m; m.child()"
    out = subprocess.run([sys.executable, "-c", code], cwd=os.path.dirname(os.path.abspath(__file__)),
                         env=os.environ | {"SRWZ_EDITION": edition}, stdout=subprocess.PIPE, check=True).stdout
    return pickle.loads(out)


def child():
    import pickle
    from script_assets import ARCHIVES
    with get_context("fork").Pool(4) as pool:
        rows = pool.map(parts, [(name, n) for name in NAMES for n in range(ARCHIVES[name])], 16)
    sys.stdout.buffer.write(pickle.dumps(rows))


def main():
    sp, whole, shared = survey("sp"), defaultdict(list), defaultdict(set)
    for name, n, digest, pieces in sp:
        whole[name, digest].append(n)
        for piece in pieces:
            shared[name, piece[-1]].add(n)
    found, first = {}, {}
    for edition in ("original", "best"):
        files = survey(edition)
        twins = {(name, n): (n if n in (q := whole[name, digest]) else q[0])
                 for name, n, digest, _ in files if whole[name, digest]}
        for name, n, digest, pieces in files:
            row = found.setdefault((name, n), {"sp": set()})
            row[edition] = ("same" if (name, n) in twins else "other" if first.get((name, n)) != digest else "original")
            first.setdefault((name, n), digest)
            twin = twins.get((name, n), n)
            if row[edition] != "same" and pieces:
                count = Counter()
                for piece in pieces:
                    count.update(shared[name, piece[-1]])
                # Moves of one unit share much; the files kept their order.
                near = Counter(twins[name, k] - k for k in range(n - 9, n + 10) if (name, k) in twins)
                here = n + near.most_common(1)[0][0]
                twin = min((k for k in count if count[k] >= max(count.values()) - 2), key=lambda k: (abs(k - here), k))
            row["sp"].add(twin)
    from script_assets import DOC
    with (DOC / "wide-mainline.csv").open("w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(("archive", "member", "sp", "original", "best"))
        for (name, n), row in found.items():
            number, = row["sp"]
            out.writerow((name, n, number, row["original"], row["best"]))


if __name__ == "__main__":
    main()
