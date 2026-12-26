"""Measure sensitivity to narrow signals. Predefine symmetric offline windows
for both positive and negative reference ticks so widening is penalized equally."""

import gzip
from collections import Counter, defaultdict
from pathlib import Path

from common import csv_rows, table
from judge import signal, summary
from screen import trigger
from sweep import cols_frame


def group(rows):
    bins = defaultdict(list)
    for row in rows:
        bins[row["n"]].append(row)
    for n, items in bins.items():
        at = {t for q in items for t in range(int(q["t"]) - 4, int(q["t"]) + 5)}
        observed = {}
        for line in gzip.open(Path("primary", f"{n}.frames.gz")):
            t = int(line.split(b",", 1)[0])
            if t not in at:
                continue
            r = dict(zip(cols_frame, map(int, line.split(b",")), strict=True))
            observed[t] = (r["seq"], signal(r), trigger(r))
        for q in items:
            t = int(q["t"])
            assert observed[t] == (
                int(q["seq"]),
                bool(int(q["raw"])),
                bool(int(q["edge"])),
            )
            for radius in [0, 1, 2, 4]:
                # Stop at the nearest change in the primary cursor.
                lower = upper = t
                for _ in range(radius):
                    if (
                        lower - 1 not in observed
                        or observed[lower - 1][0] != observed[t][0]
                    ):
                        break
                    lower -= 1
                for _ in range(radius):
                    if (
                        upper + 1 not in observed
                        or observed[upper + 1][0] != observed[t][0]
                    ):
                        break
                    upper += 1
                q["r" + str(radius)] = int(
                    any(observed[i][1] for i in range(lower, upper + 1))
                )
                q["e" + str(radius)] = int(
                    any(observed[i][2] for i in range(lower, upper + 1))
                )
            yield q


def main():
    data = list(group(csv_rows("receipts/production.csv")))
    rows = []
    for subset in ["history", "held", "fresh"]:
        items = [r for r in data if r["source"] == subset or r["part"] == subset]
        for style in ["r", "e"]:
            for radius in [0, 1, 2, 4]:
                counts = Counter((int(r["ref"]), r[style + str(radius)]) for r in items)
                z = summary(counts)
                rows.append(
                    dict(
                        source=subset,
                        sensor="edge" if style == "e" else "raw",
                        radius=radius,
                    )
                    | z
                )
                if style == "r":
                    print(subset, radius, z["tp"], z["fn"], z["fp"], z["tn"])
    table("receipts/tolerance.csv", rows)


if __name__ == "__main__":
    main()
