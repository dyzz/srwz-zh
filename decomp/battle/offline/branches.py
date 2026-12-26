"""Run one record per actual battle input, with deterministic flags for variant checks."""

import gzip
import json
import os
import subprocess
import time
from pathlib import Path

from common import guard, save


def scan(d, k, row, sim, mode, bottom=False, combined=False):
    stamp = d / f"{k}.json"
    if stamp.exists():
        r = json.loads(stamp.read_bytes())
        if "error" not in r and r.get("mode") == mode and r.get("bottom") == bottom:
            return r
    env = dict(os.environ)
    p = d / k
    n = row["n"]
    ctx = row["path"]
    summary = row["summary"]
    env.update(MEASURE=str(p), FIRST=str(summary["first"]))
    if bottom:
        env["BANDS_ONLY"] = "1"
    if combined:
        env["BANDS"] = "1"
    if row.get("seed") is not None:
        env["RNG"] = str(row["seed"])
    cmd = [sim, "start2/init.mem", "30000", str(mode), "a", ctx, str(n)]
    if "expected" in row:
        cmd.append(row["expected"])
    t0 = time.monotonic()
    try:
        guard()
        p1 = subprocess.run(cmd, env=env, capture_output=True, timeout=1000)
        if p1.returncode:
            raise ValueError((p1.returncode, p1.stderr[-256:]))
        f = list(map(int, p1.stdout.strip().split(b",")))
        assert f[0] == n and f[1] == 1 and f[3] >= 1 and f[7]
        assert [
            summary[i]
            for i in ["first", "last", "frames", "drew", "calls", "times", "sequences"]
        ] == f[4:11], (k, f, summary)
        for suff in [".frames", ".actors"] + ([".bands"] if bottom or combined else []):
            a = p.with_suffix(suff)
            raw = a.read_bytes()
            if suff != ".actors" and (suff == ".bands" or not bottom):
                assert raw.count(b"\n") == f[6]
            if not (bottom and suff != ".bands"):
                assert b"nan" not in raw and b"inf" not in raw
                p.with_suffix(suff + ".gz").write_bytes(
                    gzip.compress(raw, compresslevel=2)
                )
            a.unlink()
        result = dict(
            key=k,
            n=n,
            mode=mode,
            bottom=bottom,
            steps=f[6],
            flight=f,
            seconds=round(time.monotonic() - t0, 2),
        )
        save(stamp, result)
        return result
    except Exception as e:
        return dict(n=n, key=k, error=str(e))


def primary():
    plan = json.load(open(os.environ.get("INPUTS", "inputs.json")))
    folder = Path(os.getenv("ROUTES_DIR", "clocked"))
    for k in sorted(
        plan,
        key=lambda k: (
            plan[k].get("reason") not in ("sampled", "normal-controls"),
            int(k),
        ),
    ):
        yield (
            k,
            plan[k] | dict(summary=json.loads((folder / (k + ".json")).read_bytes())),
        )


def experimental(d="paths0", tri="tris", fix="pathsfix"):
    plan = json.load(open(os.environ.get("INPUTS", "inputs.json")))
    if tri:
        for file in sorted(Path(tri).glob("*.json")):
            for row in json.loads(file.read_bytes()):
                if row["seed"] is None:
                    continue
                key = f"{row['n']}-r{row['seed']}"
                yield key, plan[str(row["n"])] | row
    if d:
        alt = Path(fix) if fix else None
        replacements = (
            set(k.stem.split("-")[0] for k in alt.glob("*.json")) if alt else set()
        )
        files = [
            p
            for p in Path(d).glob("*.json")
            if p.stem.split("-")[0] not in replacements
        ]
        if alt:
            files += list(alt.glob("*.json"))
        for p in sorted(files, key=lambda p: tuple(map(int, p.stem.split("-")))):
            r = json.loads(p.read_bytes())
            assert "error" not in r and r["summary"]["end"] == 1
            if not set(r["required"]) <= set(r["main"]):
                continue
            yield p.stem, r | dict(path=str(p.with_suffix(".ctx")))
