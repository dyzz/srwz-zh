"""Align full simulations by the ordered script cursors that drove an old save-state display update. No pixels are compared here."""

import csv
import gzip
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from bench import cw, ram, vw, windows
from common import get, serial


@lru_cache(3)
def full(n):
    d = defaultdict(list)
    with gzip.open(Path(os.getenv("ROUTES_DIR", "clocked")) / f"{n}.gz", "rt") as f:
        for line in f:
            t, _, p, seq, u, *rest = line.strip().split(",")
            d[int(t)].append((int(seq), int(u)))
    reverse = defaultdict(list)
    for t, items in d.items():
        reverse[tuple(items)].append(t)
    return reverse, d


def paths(k):
    n = int(k.split("-")[0])
    step, count, first, sha = windows()[k]
    s = vw.get(k) or cw[k]
    assert hashlib.sha256(s.read_bytes()).hexdigest() == sha
    with zipfile.ZipFile(s).open("GS.bin") as g:
        field = (get(g.read(132), 128) - 0x7900) // 8
    assert field in (0, 1)
    b = ram(k)
    r = meta[n]
    ok = hashlib.sha256(b[0x1597AC0 : 0x1597AC0 + r[5]]).hexdigest() == r[6]
    assert ok, (n, k)
    with tempfile.NamedTemporaryFile(dir=out) as tmp:
        tmp.write(b)
        tmp.flush()
        p = out / (k + ".layers")
        cmd = [sim, tmp.name, str(step + count + 2), "21", "r", str(step + count + 8)]
        subprocess.run(
            cmd,
            env=dict(os.environ, LAYERS=str(p)),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            check=True,
        )
    d = defaultdict(list)
    for row in csv.reader(p.open()):
        t, seq, u = map(int, row[:3])
        if 0 < seq < r[5]:
            d[t].append((seq, u))
    data, whole = full(n)
    result = []
    for j in range(count):
        tp = step + j
        key = tuple(d[tp])
        c = data.get(key, [])
        # Use surrounding cursor values to resolve repeated 30 Hz keys, not visual similarity.
        certain = [
            t
            for t in c
            if all(d.get(tp + q, []) == whole.get(t + q, []) for q in range(-3, 4))
        ]
        selected = c if len(c) == 1 else certain
        result.append(
            {
                "matches": len(selected),
                "t": selected[0] if len(selected) == 1 else "",
                "phase": (field + tp + selected[0]) % 2 if len(selected) == 1 else "",
                "k": k,
                "n": n,
                "sample": f"{n}-{first + j}",
                "step": tp,
                "i": j,
                "field": (field + tp) % 2,
                "length": len(key),
                "seq": key[0][0] if key else "",
                "clock": key[0][1] if key else "",
                "candidates": len(c),
                "first": c[0] if c else "",
                "last": c[-1] if c else "",
                "count": count,
            }
        )
    return result


def make():
    jobs = list(windows())
    result = [r for items in serial(paths, jobs) for r in items]
    seen = set()
    rows = []
    for r in result:
        if r["sample"] in seen:
            continue
        rows.append(r)
        seen.add(r["sample"])
    with (out / "index.csv").open("w") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(
        len(rows),
        sum(bool(r["t"]) for r in rows),
        Counter(
            "noTWP"
            if not r["length"]
            else "unique"
            if r["candidates"] == 1
            else "other"
            if not r["candidates"]
            else "held"
            for r in rows
        ),
    )
    print(Counter(r["n"] for r in rows if not r["candidates"]).most_common())
    print(Counter(r["n"] for r in rows if r["matches"] > 1).most_common())


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(exist_ok=True)
    meta = {
        r[2]: r
        for r in json.load(open(Path(os.getenv("MEDIA", "v4media")) / "meta.json"))
        if r[1] == "TWP"
    }
    sim = os.getenv("SIM", "./sim")
    make()
