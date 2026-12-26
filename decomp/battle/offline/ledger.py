import csv
import gzip
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

from branches import experimental, primary
from common import load


def paths():
    pp = dict(primary())
    v = list(experimental())
    seen = defaultdict(set)
    folder = Path(os.environ.get("ROUTES_DIR", "clocked"))
    for k, row in pp.items():
        seen[int(k)] = set(int(x.split(b",")[3]) for x in gzip.open(folder / f"{k}.gz"))
    return pp, v, seen


def tally(final=False):
    pp, v, seen = paths()
    if final:
        v.extend((f.stem, load(f)) for f in sorted(Path("further").glob("*.json")))
    print(
        "primary",
        len(pp),
        [
            sum(r["summary"][k] for r in pp.values())
            for k in ("total", "frames", "drew", "sequences", "calls", "submits")
        ],
    )
    print(
        "probe",
        len(v),
        [
            sum(r["summary"][k] for _, r in v)
            for k in ("total", "frames", "drew", "sequences")
        ],
    )
    alt = defaultdict(set)
    for _, r in v:
        alt[r["n"]].update(r["all"])
    cards = list(csv.DictReader(open("authored.csv")))
    flags = Counter()
    times = Counter()
    no = Counter()
    for r in cards:
        n = int(r["n"])
        off = int(r["offset"])
        b = int(r["bank"])
        k = (
            "primary"
            if off in seen[n]
            else "extra"
            if off in alt[n]
            else "unused"
            if not r["groups"]
            else "other"
        )
        flags[k, b] += 1
        times[k] += int(r["duration"])
        if k == "other" and b == 2:
            no[n] += 1
    with open("coverage.csv" if final else "coverage0.csv", "w") as f:
        w = csv.DictWriter(f, list(cards[0]) + ["covered"], lineterminator="\n")
        w.writeheader()
        for r in cards:
            n = int(r["n"])
            o = int(r["offset"])
            r["covered"] = (
                "primary"
                if o in seen[n]
                else "probe"
                if o in alt[n]
                else "unused"
                if not r["groups"]
                else "remaining"
            )
            w.writerow(r)
    print(flags, times)
    print("miss bank2", len(no), no.most_common(14))


if __name__ == "__main__":
    tally("final" in sys.argv)
