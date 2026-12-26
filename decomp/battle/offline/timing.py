"""Estimate ADPCM wait length from the existing SP index only. A diagnostic, not a new baseline."""

import csv
import gzip
import json
import os
import statistics
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from bench import hold, ram, windows
from common import fmt, get, serial
from flight import cols


def render(n):
    row = plan[str(n)]
    trace = d / f"{n}.txt"
    log = d / f"{n}.time"
    cmd = [
        os.environ["SIM"],
        "start2/init.mem",
        "30000",
        "21",
        "a",
        row["path"],
        str(n),
        row["expected"],
    ]
    r = subprocess.run(
        cmd,
        env=dict(os.environ, ROUTES=str(trace), TIME_LOG=str(log)),
        capture_output=True,
        timeout=100,
    )
    assert not r.returncode, (n, r.stderr[-145:])
    stat = dict(zip(cols, map(int, r.stdout.strip().split(b","))))
    assert stat["end"] == 1 and stat["drew"]
    (d / f"{n}.json").write_text(json.dumps(stat))
    (d / f"{n}.gz").write_bytes(gzip.compress(trace.read_bytes(), compresslevel=1))
    trace.unlink()
    return n


def seeds():
    rows = []
    for k, *_ in windows().items():
        b = ram(k)
        p = 0x75D140
        assert get(b, 0x6892F0 + 1044) == p - 1600
        rows.append(
            dict(
                k=k,
                n=int(k.split("-")[0]),
                elapsed=get(b, p + 512),
                layers=[get(b, p + 8 * i, "f") for i in range(12)],
                hot=get(b, p + 548),
                sid=fmt(b, 0x62061E, "2B"),
            )
        )
    return rows


def test(n, base):
    raw = list(csv.reader((d / f"{n}.time").open()))
    frames = {int(r[1]): r[2:] for r in raw if r[0] == "map"}
    sound = [tuple(map(int, r[1:])) for r in raw if r[0] == "sound"]
    rows = []
    for r in base:
        if r["n"] != n:
            continue
        w = idx.get(r["k"])
        if not w:
            continue
        t = int(w["t"]) - int(w["step"])
        pt = frames.get(t)
        if not pt:
            continue
        z = list(map(float, pt[5:13]))
        original = r["layers"][:8]
        p = round(max(abs(a - b) for a, b in zip(z, original)), 3)
        if p > 20000:
            continue
        spoken = [q for q in sound if q[0] < t]
        rows.append(
            dict(
                n=n,
                k=r["k"],
                hold=hold(n),
                t=t,
                elapsed=r["elapsed"],
                modeled=int(pt[2]),
                delta=r["elapsed"] - int(pt[2]),
                shifterr=p,
                voices=len(spoken),
                voice_t=spoken[0][3] if spoken else 0,
                cue=spoken[0][1] if spoken else -1,
            )
        )
    return rows


if __name__ == "__main__":
    d = Path(sys.argv[1])
    d.mkdir(exist_ok=True)
    start = time.time()
    plan = json.load(open("inputs.json"))
    ids = sorted({int(k.split("-")[0]) for k in windows()})
    if sys.argv[2] == "render":
        for i, n in enumerate(serial(render, ids)):
            if i % 20 == 0:
                print(i, n, round(time.time() - start, 1), flush=True)
    elif sys.argv[2] == "prepare":
        from capture_menu import V4, member_map, scan_iso9660

        member = member_map(scan_iso9660(V4))["SOUND/CCC.MSH"]
        with V4.open("rb") as f:
            f.seek(member.extent_lba * 2048)
            Path("voice.msh").write_bytes(f.read(member.size))
    elif sys.argv[2] == "seeds":
        Path("shifts.json").write_text(json.dumps(seeds()))
    else:
        idx = {}
        for r in csv.DictReader((Path(sys.argv[2]) / "index.csv").open()):
            if r["t"]:
                idx.setdefault(r["k"], r)
        A = json.loads(Path("shifts.json").read_bytes())
        rows = [q for n in ids for q in test(n, A)]
        with (d / "errors.csv").open("w") as f:
            w = csv.DictWriter(f, list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        for held in [False, True]:
            q = [r for r in rows if r["hold"] == held]
            print(
                held,
                len(q),
                [
                    round(statistics.median([abs(r[k]) for r in q]), 2)
                    for k in ("delta", "shifterr")
                ],
            )
            print(Counter(r["delta"] for r in q).most_common(7))
            print(
                [
                    (
                        n,
                        [
                            x
                            for x in ["shifterr", "voices", "delta", "voice_t"]
                            and (r["shifterr"], r["voices"], r["delta"], r["voice_t"])
                        ],
                    )
                    for n in [631, 172, 361, 367, 1008]
                    for r in q
                    if r["n"] == n
                ][:5]
            )
