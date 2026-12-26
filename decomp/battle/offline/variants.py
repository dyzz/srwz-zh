"""Synthetic scene-group probes. Treat an executed cursor as evidence, not just a requested group."""

import gzip
import hashlib
import json
import os
import struct
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from script_assets import Archive, resource

from common import get, guard, save, serial
from flight import cols

cache = Path(os.environ.get("MEDIA", "v4media"))
base = Path(os.environ.get("ROUTES_DIR", "clocked"))
manifest = {
    r[2]: r for r in json.loads((cache / "meta.json").read_bytes()) if r[1] == "TWP"
}
plan = json.loads(Path(os.environ.get("INPUTS", "inputs.json")).read_bytes())
ar = Archive("TWP")


def script(n):
    z = manifest[n]
    d = (cache / f"19-{z[3]}.dat").read_bytes()
    assert hashlib.sha256(d).hexdigest() == z[6]
    return d


def groups(n, d):
    for bank, a, b in ar.resources(n, d):
        r = resource(d, a, b)
        yield (
            bank,
            [tuple(r.items[i:j]) for i, j in zip(r.groups, r.groups[1:])],
            r.table,
        )


def seen(p):
    if p.suffix == ".gz":
        data = gzip.open(p, "rb").read()
    else:
        data = p.read_bytes()
    return set(
        (int(c[5]), int(c[7]), int(c[3]))
        for c in map(lambda s: s.split(b","), data.splitlines())
        if c
    )


def variation(entry, mode, branch):
    # Context.teams[2].flags controls stage_positions. In SP recompute=0
    # lets the caller supply the reaction. See setup_hit and demo_hits.
    b = bytearray(Path(entry["path"]).read_bytes())
    a = 3344
    side = get(b, a + 276)
    assert len(b) == 4296 and side in (0, 1)
    for j in (0, 1):
        struct.pack_into(
            "<I", b, 80 + 1628 * (j ^ side) + 1608, int(not (mode & (2 >> j)))
        )
    b[4272] = 0
    for i in range(get(b, a + 268)):
        h = a + 64 + 32 * i
        assert i < 3
        b[h + 5] = 0
        b[h + 7] = 0
        b[h + 8] = 0
        b[h + 17], b[h + 25], b[h + 26] = {
            1: (0, 0, 1),
            2: (2, 0, 0),
            3: (1, 1, 0),
            4: (0, 0, 0),
        }[branch]
        if branch != 1:
            struct.pack_into("<I", b, h + 20, 0)
    return b


def probe(n):
    record = plan[str(n)]
    data = script(n)
    paths = list(groups(n, data))
    main = next((q for q in paths if q[0] == 2), None)
    if not main:
        return []
    bank, g, table = main
    assert len(g) >= 20
    seen0 = seen(base / f"{n}.gz")
    matched = {o for b, k, o in seen0 if b == 2}
    {table[j] for row in g for j, _ in row}
    all_items = []
    groups0 = set()
    for mode in range(4):
        for kind in (1, 2, 3, 4):
            group = 5 * mode + kind
            idx = (g[5 * mode], g[group])
            if not idx[1]:
                continue
            if idx in groups0:
                continue
            groups0.add(idx)
            goal = {table[j] for row in idx for j, _ in row}
            if not (goal - matched):
                continue
            name = f"{n}-{mode}-{kind}"
            item = {
                "n": n,
                "mode": mode,
                "branch": kind,
                "name": name,
                "required": sorted(goal),
                "target": group,
            }
            path = out / name
            stamp = path.with_suffix(".json")
            if stamp.is_file():
                item = json.loads(stamp.read_bytes())
            else:
                guard()
                ctx = path.with_suffix(".ctx")
                ctx.write_bytes(variation(record, mode, kind))
                traces = path.with_suffix(".txt")
                cmd = [
                    os.getenv("SIM", "./sim"),
                    "start2/init.mem",
                    "30000",
                    "21",
                    "a",
                    str(ctx),
                    str(n),
                ]
                r = subprocess.run(
                    cmd,
                    env=dict(os.environ, ROUTES=str(traces)),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=75,
                )
                if r.returncode:
                    item["error"] = (
                        r.returncode,
                        r.stderr[-148:].decode("utf8", "replace"),
                    )
                else:
                    stat = dict(zip(cols, map(int, r.stdout.strip().split(b","))))
                    item["summary"] = stat
                    if stat["end"] != 1 or not stat["drew"]:
                        item["error"] = "incomplete"
                if traces.exists() and "error" not in item:
                    result = seen(traces)
                    item["main"] = sorted(set(o for b, k, o in result if b == 2))
                    item["all"] = sorted(set(o for b, k, o in result))
                    item["played"] = sorted(set(k for b, k, o in result if b == 2))
                    path.with_suffix(".gz").write_bytes(
                        gzip.compress(traces.read_bytes(), compresslevel=1)
                    )
                if traces.exists():
                    traces.unlink()
                save(stamp, item)
            if "error" not in item:
                matched.update(item["main"])
            all_items.append(item)
    return all_items


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(exist_ok=True)
    jobs = list(map(int, sys.argv[2:])) or sorted(map(int, plan))
    t = time.time()
    c = Counter()
    for i, items in enumerate(serial(probe, jobs)):
        for r in items:
            state = (
                "error"
                if "error" in r
                else "full"
                if set(r["required"]) <= set(r["main"])
                else "partial"
            )
            c[state] += 1
            if len(jobs) <= 10 or (state != "full" and c[state] < 5):
                print(r["name"], state, r.get("played"), r.get("error"), flush=True)
        if i % 20 == 0:
            print(i, round(time.time() - t, 1), c, flush=True)
    print(len(jobs), round(time.time() - t, 1), c)
