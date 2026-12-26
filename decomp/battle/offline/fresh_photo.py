"""Re-use first-pass CPU timestamps to validate new, previously unpictured weapons. A VM screenshot displays the previous battle tick."""

import csv
import gzip
import hashlib
import json
import os
import subprocess
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

from common import get, serial
from sweep import frames, pack


def entries(dirs):
    out = defaultdict(list)
    for d in dirs:
        folder = Path(d)
        for p in sorted(folder.glob("*_21.json")):
            name = p.stem.split("_")[0]
            meta = json.loads((folder / (name + ".json")).read_bytes())
            n, t = meta["n"], meta["t"]
            seed = folder / meta["seed"]
            if not all((folder / f"{name}_{v}.json").exists() for v in (0, 4, 21)):
                continue
            assert hashlib.sha256(seed.read_bytes()).hexdigest() == meta["state"]
            with zipfile.ZipFile(seed).open("GS.bin") as f:
                field = (get(f.read(132), 128) - 0x7900) // 8
            assert field in (0, 1)
            off = meta["advance"]
            steps = defaultdict(list)
            with gzip.open(route_dir / f"{n}.gz", "rt") as f:
                for z in csv.reader(f):
                    if abs(int(z[0]) - t) <= 9:
                        steps[int(z[0]) - t].append(list(map(int, z[3:5])))
            refs = {
                v: json.loads((folder / f"{name}_{v}.json").read_bytes())
                for v in [0, 4, 21]
            }
            for j in range(-7, 8):
                attrs = {
                    f"v{ver}": str(folder / r["files"][str(j + 1)])
                    for ver, r in refs.items()
                }
                # Do not slide to a nearby frame for a better image match.
                match = int(
                    bool(steps.get(j))
                    and all(
                        r["frames"].get(str(off + j), []) == steps.get(j, [])
                        for r in refs.values()
                    )
                )
                if j == 0:
                    assert match, (name, meta["cursor"])
                out[n, (field + off + t) % 2].append(
                    dict(
                        n=n,
                        t=t + j,
                        anchor=name,
                        delta=j,
                        valid=match,
                        folder=str(folder),
                        source_t=meta["elapsed"] + j,
                        **attrs,
                    )
                )
    return out


def screenshot(task):
    (n, phase), rows = task
    p = out / f"{n}-{phase}"
    times = sorted(set(v["t"] for v in rows))
    m = p.with_suffix(".list")
    r = plan[str(n)]
    args = [
        sim,
        "start2/init.mem",
        str(max(times)),
        "21",
        "a",
        r["path"],
        str(n),
        r["expected"],
    ]
    a = json.load(open(route_dir / f"{n}.json"))
    assert min(times) >= a["first"] and max(times) <= a["last"]
    mark = "".join(f"{t}\n" for t in times)
    if (
        not p.with_suffix(".actors.gz").exists()
        or not m.exists()
        or m.read_text() != mark
    ):
        m.write_text(mark)
        env = dict(
            os.environ,
            MEASURE=str(p),
            FIRST=str(a["first"]),
            MARKS=str(m),
            PARITY=str(phase),
            FORCE_FULL="1",
            BANDS="1",
        )
        with p.with_suffix(".bin").open("w+b") as f:
            subprocess.run(
                args, env=env, check=True, stdout=f, stderr=subprocess.PIPE, timeout=600
            )
            width = len(times) * 640 * 448 * 4
            f.seek(width)
            assert len(f.read().split(b",")) == 15
            f.truncate(width)
        pack(p)
    y = frames(p)
    assert [q["t"] for q in y] == times
    for q in rows:
        q.update(k=p.name, i=times.index(q["t"]))
    return rows


if __name__ == "__main__":
    route_dir = Path(os.getenv("ROUTES_DIR", "clocked"))
    plan = json.load(open(os.getenv("INPUTS", "inputs.json")))
    sim = os.environ.get("SIM", "./sim")
    out = Path(sys.argv[1])
    out.mkdir(exist_ok=True)
    data = entries(sys.argv[2:])
    rows = []
    for group in serial(screenshot, data.items()):
        rows += group
        print(len(rows), group[0]["n"], flush=True)
    with (out / "index.csv").open("w") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(len(rows), sum(q["valid"] for q in rows))
