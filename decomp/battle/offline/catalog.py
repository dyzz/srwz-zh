"""All TWP sequences including empty groups and subparts. Preserve a distinction between authored keys and observed ticks."""

import csv
import math
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from script_assets import tracks
from test_key_streams import stream

from common import R, fmt, get, serial
from variants import groups, plan, script


def analyze(n):
    data = script(n)
    block = []
    ops = Counter()
    for bank, g, tab in groups(n, data):
        refs = defaultdict(set)
        for gi, row in enumerate(g):
            for j, loops in row:
                refs[j].add(gi)
        for si, (seq, stop) in enumerate(zip(tab, tab[1:])):
            actor = shadow = total = nodes = cam = corner = plate = offstage = speed = 0
            for index, p, last in tracks(data, seq, stop):
                parent, kind, num = fmt(data, p, "BBH")
                body = index > 0 and kind in (128, 129)
                start = (
                    p
                    + 4
                    + (
                        {128: 4, 129: 8, 130: 4, 131: 4}.get(kind, 0)
                        if index > 0
                        else 0
                    )
                )
                out = bytearray()
                stream(data, start, last, out, ops)
                assert len(out) == num * 60
                total += num
                nodes += int(index >= 0)
                cam += int(index < 0)
                actor += body
                shadow += int(index > 0 and kind == 130)
                if index <= 0 or kind >= 128 and not body:
                    continue
                prev = None
                for i in range(0, len(out), 60):
                    time = get(out, i, "H")
                    x, y = fmt(out, i + 8, "hh")
                    if body:
                        if abs(x) >= 240:
                            offstage = 1
                        if prev is not None:
                            dt = time - prev[0]
                            if (
                                0 < dt <= 16
                                and max(abs(x), abs(prev[1])) >= 240
                                and abs(x - prev[1]) >= 120
                            ):
                                speed = 1
                        prev = time, x
                        continue
                    if corner and plate:
                        break
                    sx, sy, angle = fmt(out, i + 16, "3f")
                    w, h = fmt(out, i + 40, "HH")
                    u = abs(w * sx / 4096.0)
                    v = abs(h * sy / 4096.0)
                    if 302 <= u <= 430 and 28 <= v <= 265 and abs(x) < 220:
                        plate = 1
                    if (
                        280 <= u < 700
                        and 136 <= v <= 460
                        and w >= 110
                        and 0.01 < abs(angle / 65536.0) < 0.49
                    ):
                        a = math.tau * angle / 65536.0
                        c, t = abs(math.cos(a)), abs(math.sin(a))
                        if 427 * c + 224 * t > u or 427 * t + 224 * c > v:
                            corner = 1
            block.append(
                dict(
                    n=n,
                    bank=bank,
                    index=si,
                    offset=seq,
                    end=stop,
                    groups=" ".join(map(str, sorted(refs[si]))),
                    duration=get(data, seq + 2, "H"),
                    nodes=nodes,
                    camera=cam,
                    keys=total,
                    actors=actor,
                    shadows=shadow,
                    self_width=plate,
                    self_tilt=corner,
                    outside=offstage,
                    fast=speed,
                )
            )
    return block


if __name__ == "__main__":
    t0 = time.time()
    rows = []
    v = {
        int(r["index"]): r
        for r in csv.DictReader((R / "docs/battle-wide-re1/key-streams.csv").open())
        if r["archive"] == "TWP"
    }
    jobs = sorted(map(int, plan))
    for i, q in enumerate(serial(analyze, jobs)):
        k = jobs[i]
        assert int(v[k]["keys"]) == sum(r["keys"] for r in q)
        assert int(v[k]["sequences"]) == len(q)
        assert int(v[k]["referenced"]) == sum(bool(r["groups"]) for r in q)
        rows.extend(q)
        if i % 150 == 0:
            print(i, len(rows), round(time.time() - t0, 1), flush=True)
    with Path(sys.argv[1]).open("w") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(
        len(rows),
        sum(bool(r["groups"]) for r in rows),
        {
            k: sum(v[k] for v in rows)
            for k in (
                "actors",
                "shadows",
                "keys",
                "camera",
                "nodes",
                "self_width",
                "self_tilt",
                "outside",
                "fast",
            )
        },
        round(time.time() - t0, 1),
    )
