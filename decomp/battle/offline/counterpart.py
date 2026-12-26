"""Recompute the exact same ticks in 4:3 with the same actor family removed. Distinguish an already visible tip from a new stranded actor."""

import json
import os
import subprocess

from common import guard, save
from screen import actor, secondary
from sweep import actors


def get_actors(p):
    raw = p.with_suffix(".actors.gz")
    if not raw.is_file():
        return []
    return actors(p)


def counterpart(task, src, d, ver=0):
    k, entry = task
    first = entry["summary"]["first"]
    n = entry["n"]
    dest = d / k
    if dest.with_suffix(".json").is_file():
        return json.loads(dest.with_suffix(".json").read_bytes())
    if not (src / f"{k}.json").is_file():
        return None
    a = get_actors(src / k)
    suspect = [r for r in a if secondary(r)]
    times = sorted(set(row["t"] for row in suspect))
    stamp = dest.with_suffix(".json")
    if not times:
        stamp.write_text("[]")
        return []
    marks = dest.with_suffix(".list")
    marks.write_text("".join(f"{v}\n" for v in times))
    env = dict(
        os.environ,
        MEASURE=str(dest),
        MARKS=str(marks),
        ACTORS_ONLY="1",
        FIRST=str(first),
    )
    if entry.get("seed") is not None:
        env["RNG"] = str(entry["seed"])
    cmd = [
        os.getenv("SIM", "./sim"),
        "start2/init.mem",
        str(max(times)),
        str(ver),
        "a",
        entry["path"],
        str(n),
    ]
    if "expected" in entry:
        cmd.append(entry["expected"])
    guard()
    p = subprocess.run(cmd, env=env, capture_output=True, timeout=600)
    if p.returncode:
        raise ValueError((k, ver, p.returncode, p.stderr[-190:]))

    def key(r):
        return r["t"], r["tag"], r["slot"], r["node"]

    other = {key(r): r for r in actors(dest)}
    result = []
    for q in suspect:
        r = other.get(key(q))
        old = -1
        if r and (r["seq"], r["clock"]) == (q["seq"], q["clock"]):
            old = r["left"] + r["mid"] + r["right"]
        new = q["left"] + q["mid"] + q["right"]
        result.append(
            [
                q["t"],
                q["tag"],
                q["slot"],
                q["node"],
                old,
                new,
                q["left"] + q["right"],
                q["mid"],
                int(q["x"] - 2048),
                q["lx"],
                int(actor(q)),
                int(r is not None and r.get("tested", 0)),
                int(q.get("tested", 0)),
            ]
        )
    for suffix in (".actors", ".frames", ".list"):
        dest.with_suffix(suffix).unlink()
    save(stamp, result)
    return result
