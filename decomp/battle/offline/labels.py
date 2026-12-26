import csv
import os
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from bench import cases, hold, windows
from sweep import actors, frames

E20 = """664-1920 664-1120 664-2120 473-1320 473-1480 171-1640 171-960 172-1640 995-1374 995-2000 633-1480 633-1680 631-1760 631-2080 172-800 236-880 236-1400 236-2000 631-1666 236-1994 236-1526 631-2350""".split()
A21 = """171-1436 633-1932 631-2356 871-560 719-716 724-702 236-1530 633-2160 633-2167 171-1434""".split()
A4 = """19-800 679-1720 688-1900""".split()


def oldcases():
    for s in sorted(cases):
        yield "v20", s, 19, 20
    for s in E20:
        yield "v21", s, 20, 21


def sources(folder, focus=False):
    d = {}
    if (Path(folder) / "index.csv").exists():
        for r in csv.DictReader((Path(folder) / "index.csv").open()):
            d[(r["sample"], int(r["ver"]))] = (
                str(Path(folder) / (r["k"] + "_" + r["ver"])),
                int(r["i"]),
            )
    else:
        old = os.environ.get("FOCUS")
        if focus:
            os.environ["FOCUS"] = "1"
        else:
            os.environ.pop("FOCUS", None)
        catalog = windows()
        if old is None:
            os.environ.pop("FOCUS", None)
        else:
            os.environ["FOCUS"] = old
        for k, (step, num, first, _) in catalog.items():
            n = k.split("-")[0]
            for v in (0, 4, 19, 20, 21):
                p = str(Path(folder) / f"{k}_{v}")
                if not Path(p + ".frames.gz").exists():
                    continue
                for i in range(num):
                    d.setdefault((f"{n}-{first + i}", v), (p, i))
    return d


@lru_cache(32)
def metrics(f):
    by = defaultdict(list)
    for a in actors(f):
        by[a["t"]].append(a)
    return [(r, by[r["t"]]) for r in frames(f)]


def plane(r, t):
    return tuple(
        int(r[t + k]) for k in ["kind", "x", "w", "h", "rows", "strong", "bright"]
    )


def show(r):
    a = max(r[x + "peak"] for x in "lr")
    b = max(r[x + "thin"] for x in "lr")
    c = max(r[x + "diag"] for x in "lr")
    p = max([plane(r, x + "plane_") for x in "lr"], key=lambda x: sum(x[-3:]))
    q = max([plane(r, x + "frag_") for x in "lr"], key=lambda x: sum(x[-3:]))
    w = max(r[x + "hole_rows"] for x in "lr")
    m = max(r[x + "back"] for x in "lr")
    return (
        f"{a:3} {b:3} {c:3} {w:3} {m:3} "
        + (" ".join(map(str, p)) if p[0] else "-")
        + (" : " + " ".join(map(str, q)) if q != p else "")
    )


def getrow(index, s, v):
    if (s, v) not in index:
        return None
    p, j = index[s, v]
    return metrics(p)[j]


if __name__ == "__main__":
    d = sources(sys.argv[1])
    for g, s, v, v2 in oldcases():
        if hold(int(s.split("-")[0])):
            continue
        print(
            s,
            *[
                show(getrow(d, s, i)[0]) if getrow(d, s, i) else "missing"
                for i in (v, v2)
            ],
            sep=" | ",
        )
