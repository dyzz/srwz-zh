"""Render specific full-game ticks selected by script cursors only."""

import csv
import json
import os
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from bench import cases, vw
from common import serial
from sweep import frames, pack


def shots(task):
    (n, v, phase), labels = task
    p = out / f"{n}-{phase}_{v}"
    marks = sorted(set(int(r["t"]) for r in labels))
    marks_path = p.with_suffix(".list")
    marks_path.write_text("".join(f"{t}\n" for t in marks))
    entry = plan[str(n)]
    cmd = [sim, "start2/init.mem", str(max(marks)), str(v), "a", entry["path"], str(n)]
    if "expected" in entry:
        cmd.append(entry["expected"])
    start = json.loads(
        (Path(os.getenv("ROUTES_DIR", "routes")) / f"{n}.json").read_bytes()
    )["first"]
    env = dict(
        os.environ,
        MEASURE=str(p),
        FIRST=str(start),
        PARITY=str(phase),
        FORCE_FULL="1",
        MARKS=str(marks_path),
    )
    size = 640 * 448 * 4
    b = p.with_suffix(".bin")
    if not p.with_suffix(".frames.gz").exists() or not b.exists():
        with b.open("w+b") as f:
            r = subprocess.run(
                cmd, env=env, stdout=f, stderr=subprocess.PIPE, timeout=500
            )
            if r.returncode:
                raise ValueError((cmd, r.returncode, r.stderr[-260:]))
            offset = size * len(marks)
            f.seek(offset)
            values = list(map(int, f.read().decode("ascii").strip().split(",")))
            assert len(values) == 15 and values[0] == n and values[-1] == max(marks), (
                n,
                v,
                len(marks),
            )
            f.truncate(offset)
        pack(p)
    observed = frames(p)
    assert [r["t"] for r in observed] == marks
    assert len(marks) * size == b.stat().st_size
    index = []
    for v1 in labels:
        i = marks.index(int(v1["t"]))
        q = observed[i]
        assert (
            int(v1["field"]) == q["field"]
            and int(v1["seq"]) == q["seq"]
            and int(v1["clock"]) == q["clock"]
        ), (n, v, q["field"], q["seq"], q["clock"])
        index.append(
            dict(
                k=f"{n}-{phase}",
                n=n,
                ver=v,
                sample=v1["sample"],
                t=v1["t"],
                i=i,
                seed=v1["k"],
                seq=v1["seq"],
                clock=v1["clock"],
            )
        )
    return index


if __name__ == "__main__":
    plan = json.load(open(os.environ.get("INPUTS", "inputs.json")))
    sim = os.getenv("SIM", "./sim")
    out = Path(sys.argv[2])
    out.mkdir(exist_ok=True)
    tasks = defaultdict(list)
    for r in csv.DictReader((Path(sys.argv[1]) / "index.csv").open()):
        if not r["t"]:
            continue
        n = int(r["n"])
        k = r["k"]
        modes = [20, 21] + ([19] if k in cases else []) + ([0] if k in vw else [4])
        if os.getenv("FOCUS"):
            modes = [0, 19, 20]
        if os.getenv("ONLY"):
            modes = [v for v in modes if str(v) == os.environ["ONLY"]]
        for ver in modes:
            tasks[n, ver, int(r["phase"])].append(r)
    start = time.time()
    rows = []
    for i, result in enumerate(serial(shots, tasks.items())):
        rows += result
        if i % 20 == 0:
            print(i, len(rows), round(time.time() - start, 1), flush=True)
    with (out / "index.csv").open("w") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(len(rows), Counter(r["ver"] for r in rows), round(time.time() - start, 1))
