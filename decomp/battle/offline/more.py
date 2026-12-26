import csv
import gzip
import json
import os
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from common import guard, save, serial
from variants import cols, groups, plan, script, seen, variation


# Try additional scene mode and result combinations when the previous
# greedy cover of bank 2 has not reached some grouped sub-animation.
def run(n):
    rec = plan[str(n)]
    required = set(goals[n])
    triple = Path("tris", str(n) + ".json").is_file()
    main = next((g for b, g, t in groups(n, script(n)) if b == 2), None)
    assert triple == (main is None)
    tried = set()
    if not triple:
        for p in Path("paths0").glob(f"{n}-*.json"):
            k = json.loads(p.read_bytes())
            tried.add((k["mode"], k["branch"]))
    tasks = (
        [(m, k, s) for k in (1, 2, 3) for s in (1, 0, None) for m in (0, 2, 3, 1)]
        if triple
        else [
            (m, k, None)
            for k in (1, 2, 3, 4)
            for m in (0, 2, 3, 1)
            if (m, k) not in tried and main[5 * m + k]
        ]
    )
    added = []
    errors = []
    count = 0
    stamp = out / f"{n}.summary"
    if stamp.exists():
        return json.loads(stamp.read_bytes())
    for mode, branch, seed in tasks:
        if not required:
            break
        if triple and mode == 1 and branch == 1:
            continue
        label = f"{n}-x{mode}b{branch}s{seed if seed is not None else 'a'}"
        guard()
        p = out / label
        ctx = p.with_suffix(".ctx")
        ctx.write_bytes(variation(rec, mode, branch))
        trace = p.with_suffix(".txt")
        cmd = [
            os.environ["SIM"],
            "start2/init.mem",
            "30000",
            "21",
            "a",
            str(ctx),
            str(n),
        ]
        env = dict(os.environ, ROUTES=str(trace))
        if seed is not None:
            env["RNG"] = str(seed)
        r = subprocess.run(cmd, env=env, capture_output=True, timeout=75)
        count += 1
        if r.returncode:
            errors.append(
                [label, r.returncode, r.stderr[-128:].decode("utf8", "replace")]
            )
        else:
            stats = dict(zip(cols, map(int, r.stdout.strip().split(b","))))
            if stats["end"] != 1:
                errors.append([label, "incomplete"])
            else:
                played = set(o for b, k, o in seen(trace))
                if played & required:
                    result = dict(
                        key=label,
                        n=n,
                        mode=mode,
                        branch=branch,
                        seed=seed,
                        path=str(ctx),
                        summary=stats,
                        all=sorted(played),
                        new=sorted(required & played),
                    )
                    required -= played
                    added.append(label)
                    p.with_suffix(".gz").write_bytes(
                        gzip.compress(trace.read_bytes(), compresslevel=1)
                    )
                    p.with_suffix(".json").write_text(json.dumps(result))
        trace.unlink(missing_ok=True)
        if label not in added:
            ctx.unlink()
    report = dict(
        n=n,
        attempts=count,
        errors=errors,
        runs=added,
        active=len(goals[n]) - len(required),
        remaining=sorted(required),
    )
    save(stamp, report)
    return report


if __name__ == "__main__":
    goals = defaultdict(list)
    for row in csv.DictReader(open("coverage0.csv")):
        if row["covered"] == "remaining" and int(row["bank"]) != 2:
            goals[int(row["n"])].append(int(row["offset"]))
    out = Path(sys.argv[1])
    out.mkdir(exist_ok=True)
    jobs = list(map(int, sys.argv[2:])) or sorted(
        goals, key=lambda k: (not Path(f"tris/{k}.json").exists(), k)
    )
    t = time.time()
    counter = Counter()
    for i, r in enumerate(serial(run, jobs)):
        counter.update(
            attempts=r["attempts"],
            added=r["active"],
            runs=len(r["runs"]),
            errors=len(r["errors"]),
            unseen=len(r["remaining"]),
        )
        if i % 20 == 0 or (r["errors"] and counter["errors"] < 10):
            print(
                i,
                r["n"],
                round(time.time() - t, 1),
                counter,
                r["errors"][:1],
                flush=True,
            )
    print(len(jobs), round(time.time() - t, 1), counter)
