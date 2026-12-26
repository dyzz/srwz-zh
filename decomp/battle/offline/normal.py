import csv
import gzip
import hashlib
import json
from collections import Counter
from itertools import groupby

from bench import R
from variants import base, groups, script


def normal(n):
    d = R / f"work/re1/run{n}"
    start = json.loads((d / "run.json").read_bytes())["start"]
    v = script(n)
    keys = next(set(b[:-1]) for a, g, b in groups(n, v))
    assert (
        hashlib.sha256(v).hexdigest()
        == json.loads((d / "run.json").read_bytes())["sha256"]
    )
    a = []
    b = []
    with (d / "trace.jsonl").open("rb") as f:
        for raw in f:
            if b"0x002ff5b0" not in raw:
                continue
            r = json.loads(raw)
            key = int(r["v0"], 16) - 0x1597AC0
            if key in keys:
                a.append((r["frame"] - start, key))
    with gzip.open(base / f"{n}.gz", "rt") as f:
        for row in csv.reader(f):
            if int(row[3]) in keys:
                b.append((int(row[0]), int(row[3])))

    def compact(q):
        return {
            h: sum(1 for _ in rows) for h, rows in groupby(q, key=lambda row: row[1])
        }

    c = Counter(k for t, k in a)
    p = Counter(k for t, k in b)
    print(
        n,
        len(a),
        len(b),
        tuple((c - p).values()),
        tuple((p - c).values()),
        [x[0] for x in (a[0], a[-1], b[0], b[-1])],
        len(c),
        len(p),
        list(compact(a)) == list(compact(b)),
        flush=True,
    )
    return a, b


if __name__ == "__main__":
    for r in csv.DictReader((R / "docs/battle-wide-re1/results.csv").open()):
        normal(int(r["twp"]))
