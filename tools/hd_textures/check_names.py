"""Compare the names in the table with textures PCSX2 / ARMSX2 dumped.

    python3 check_names.py TABLE.tsv.gz DUMPS [DUMPS ...]

A dump whose palette the table knows should be there under its exact name;
those that are not are printed.
"""

from collections import Counter
import csv
import gzip
from pathlib import Path
import sys


def compare(names, palettes, dumps):
    count, left = Counter(), []
    for name in dumps:
        parts = name.removesuffix(".png").split("-")
        if len(parts) not in (3, 4):
            continue
        kind = "in the table" if name in names else "known palette, not in the table" if parts[1] in palettes \
            else "other palette"
        count[kind] += 1
        if kind.startswith("known"):
            left.append(name)
    return count, sorted(left)


def main():
    table, *folders = map(Path, sys.argv[1:])
    with gzip.open(table, "rt", newline="") as f:
        names = {r["name"] for r in csv.DictReader(f, delimiter="\t")}
    palettes = {n.split("-")[1] for n in names}
    for folder in folders:
        count, left = compare(names, palettes, (p.name for p in folder.glob("*.png")))
        print(folder, dict(count))
        print(*left, sep="\n")


if __name__ == "__main__":
    main()
