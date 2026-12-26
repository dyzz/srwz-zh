import collections
import gzip
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from common import save, serial

cols = "n,end,turn,loads,first,last,frames,drew,calls,times,sequences,submits,peak,size,total".split(
    ","
)


def row(entry):
    n = entry["n"]
    path = out / f"{n}.json"
    if path.exists() and "error" not in json.loads(path.read_bytes()):
        return json.loads(path.read_bytes())
    outtrace = out / f"{n}.txt"
    cmd = [
        os.getenv("SIM", "./sim"),
        "start2/init.mem",
        "30000",
        os.getenv("V", "21"),
        "a",
        entry["path"],
        str(n),
    ]
    if "expected" in entry:
        cmd += [entry["expected"]]
    try:
        p = subprocess.run(
            cmd,
            env=dict(os.environ, ROUTES=str(outtrace)),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=50,
        )
        if p.returncode or not p.stdout.strip():
            r = dict(n=n, error=p.returncode, info=p.stderr[-220:])
        else:
            r = dict(zip(cols, map(int, p.stdout.strip().split(","))))
            if r["end"] != 1 or not r["drew"]:
                r["error"] = "incomplete"
    except subprocess.TimeoutExpired:
        r = dict(n=n, error="timeout")
    if outtrace.is_file():
        with gzip.open(out / f"{n}.gz", "wb", compresslevel=1) as f:
            f.write(outtrace.read_bytes())
        outtrace.unlink()
    save(path, r)
    return r


if __name__ == "__main__":
    plan = json.load(open(sys.argv[1]))
    out = Path(sys.argv[2])
    out.mkdir(exist_ok=True)
    start = time.time()
    jobs = sorted(plan.values(), key=lambda r: r["n"])
    results = []
    for i, r in enumerate(serial(row, jobs)):
        results.append(r)
        if i % 50 == 0 or "error" in r:
            print(i, round(time.time() - start, 1), r, flush=True)
    if any("error" in r for r in results):
        raise ValueError("Incomplete route")
    print(len(results), collections.Counter(v.get("error") for v in results))
    print(
        {
            k: sum(v.get(k, 0) for v in results)
            for k in [
                "frames",
                "calls",
                "drew",
                "times",
                "sequences",
                "submits",
                "total",
            ]
        }
    )
