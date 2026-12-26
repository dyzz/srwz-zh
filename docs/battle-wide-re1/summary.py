import csv
import json
import sys
from pathlib import Path

from replay import F
from twptrace import sequences

with open("results.csv") as fp:
    rows = list(csv.DictReader(fp))
with open("boundaries.csv", "w", newline="") as fp:
    w = csv.writer(fp, lineterminator="\n")
    w.writerow(
        "TWP first last secondFirst secondLast shift sequenceCalls distinctTicks activeRanges".split()
    )
    for row in rows:
        n = int(row["twp"])
        d = Path(sys.argv[1] + str(n)) / "boundary"
        a, b, count, sha = json.loads((d / "verified.json").read_text())
        x = int(row["firstSequence"])
        y = int(row["lastSequence"])
        assert (
            sha == row["sha256"]
            and a - x == b - y
            and count == int(row["sequenceCalls"])
        )
        seq = sequences((F / "raw" / f"TWP{n:04}").read_bytes())
        with (d / "trace").open() as f:
            times = [
                r["frame"]
                for r in map(json.loads, f)
                if int(r["pc"], 16) == 0x2FF5B0 and int(r["v0"], 16) in seq
            ]
        assert len(times) == count
        ranges = []
        for t in sorted(set(times)):
            t = t - times[0] + x
            if ranges and ranges[-1][1] + 1 == t:
                ranges[-1][1] = t
            else:
                ranges.append([t, t])
        w.writerow(
            [
                n,
                x,
                y,
                a,
                b,
                a - x,
                count,
                len(set(times)),
                " ".join(f"{left}-{right}" for left, right in ranges),
            ]
        )
