import gzip
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from common import save, serial
from variants import cols, groups, plan, script


def trial(n, seed=None):
    entry = plan[str(n)]
    name = f"{n}-" + ("primary" if seed is None else str(seed))
    p = out / name
    cmd = [
        os.getenv("SIM", "./sim"),
        "start2/init.mem",
        "30000",
        "21",
        "a",
        entry["path"],
        str(n),
    ]
    if "expected" in entry:
        cmd.append(entry["expected"])
    env = dict(os.environ, ROUTES=str(p.with_suffix(".txt")), TRI_TRACE="1")
    if seed is not None:
        env["RNG"] = str(seed)
    r = subprocess.run(cmd, env=env, capture_output=True, check=True, timeout=60)
    ids = [int(off) for _, off in re.findall(rb"triple (\d+) (\d+)", r.stderr)]
    stat = dict(zip(cols, map(int, r.stdout.strip().split(b","))))
    assert stat["end"] == 1 and stat["drew"] and ids
    q = p.with_suffix(".txt")
    data = q.read_bytes()
    q.unlink()
    first, seq = (
        ids[0],
        sorted(set(int(row.split(b",")[3]) for row in data.splitlines())),
    )
    ticks = Counter(int(row.split(b",")[3]) for row in data.splitlines())
    return data, dict(
        name=name, n=n, offset=first, seed=seed, all=seq, ticks=ticks, summary=stat
    )


def triple(n):
    stamp = out / f"{n}.json"
    if stamp.is_file():
        return json.loads(stamp.read_bytes())
    labels = {}
    for seed in [None, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]:
        raw, item = trial(n, seed)
        off = item["offset"]
        if off in labels:
            continue
        labels[off] = item
        if seed is not None:
            (out / (item["name"] + ".gz")).write_bytes(
                gzip.compress(raw, compresslevel=1)
            )
        if len(labels) == 3:
            break
    assert len(labels) == 3, (n, labels.keys())
    result = list(labels.values())
    save(stamp, result)
    return result


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(exist_ok=True)
    jobs = list(map(int, sys.argv[2:])) or [
        n
        for n in sorted(map(int, plan))
        if not any(a == 2 for a, *_ in groups(n, script(n)))
    ]
    t = time.time()
    G = Counter()
    for i, rows in enumerate(serial(triple, jobs)):
        G[tuple(q["seed"] for q in rows)] += 1
        if i % 20 == 0 or len(jobs) < 12:
            print(
                i,
                rows[0]["n"],
                round(time.time() - t, 1),
                [
                    (
                        q["seed"],
                        q["offset"],
                        q["summary"]["calls"],
                        q["summary"]["drew"],
                    )
                    for q in rows
                ],
                flush=True,
            )
    print(len(jobs), round(time.time() - t, 1), G)
