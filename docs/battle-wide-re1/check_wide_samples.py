"""Check predicted joints in unblended ARMSX2 captures, even on unchanged frames.

    python check_wide_samples.py joints.csv pairs.csv --image candidate --csv samples.csv

Use the disc and numbering that produced joints.csv. The second input uses
the labels of check_wide_fields.py and only needs the selected image column.
Include a pose column to distinguish repeated clocks. Without it, ambiguous
matches stay unverified. Each output row retains the original prediction.
An isolated sample in the predicted direction is a review candidate. A
different background, filtering or a mask can change the observed colour.
"""
import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from check_wide_fields import LABELS, contrast, field, residual


def measure(rgb, rows, minimum):
    luma = rgb.astype(np.int16).sum(axis=2, dtype=np.int16) // 3
    x, y = (np.array([int(row[k]) for row in rows]) for k in ("x", "y"))
    height, width = luma.shape
    if ((x < 0) | (x >= width) | (y < 0) | (y >= height)).any():
        raise ValueError("sample outside field")
    dark, light = contrast(luma, x, y)
    for i, row in enumerate(rows):
        # under_* is the simulated colour with an omitted or extra draw.
        delta = sum(int(row["under_" + c]) - int(row[c]) for c in "rgb")
        value = residual(luma, x[i], y[i])
        sign = int(delta > 0) - int(delta < 0)
        strength = min(sign * value, light[i] if sign > 0 else dark[i])
        status = "point" if strength >= minimum else "sampled"
        yield [status, luma[y[i], x[i]], value, dark[i], light[i]]


def compare(joints, captures, image, output, minimum):
    rows, images = defaultdict(list), defaultdict(set)
    with captures.open() as f:
        index = csv.DictReader(f)
        keys = LABELS + (["pose"] if "pose" in (index.fieldnames or []) else [])
        if not set(keys + [image]) <= set(index.fieldnames or []):
            raise ValueError("missing capture label or image column")
        for row in index:
            if row["phase"] not in ("0", "1") or not all(row[k] for k in keys + [image]):
                raise ValueError(f"invalid capture on row {index.line_num}")
            images[tuple(row[k] for k in keys)].add(row[image])
    with joints.open() as f:
        reader = csv.DictReader(f)
        columns = reader.fieldnames or []
        if not set(keys + "pose x y r g b under_r under_g under_b".split()) <= set(columns):
            raise ValueError("missing joint labels, coordinates or colours")
        for row in reader:
            if row["phase"] not in ("0", "1") or not all(row[k] for k in keys + ["pose"]):
                raise ValueError(f"invalid joint on row {reader.line_num}")
            rows[tuple(row[k] for k in keys)].append(row)
    counts = Counter()
    with output.open("w") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow([*columns, "image", "status", "luma", "residual", "dark", "light"])
        for key, group in rows.items():
            paths = images.get(key)
            ambiguous = len({q["pose"] for q in group}) > 1
            if not paths or ambiguous:
                status = "ambiguous" if ambiguous else "missing"
                for row in group:
                    writer.writerow([*row.values(), "", status, "", "", "", ""])
                    counts[status] += 1
                continue
            for path in sorted(paths):
                rgb = field(captures.parent / path)
                for row, result in zip(group, measure(rgb, group, minimum)):
                    writer.writerow([*row.values(), path, *result])
                    counts[result[0]] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("joints", type=Path)
    parser.add_argument("captures", type=Path)
    parser.add_argument("--image", choices=("reference", "candidate"), default="candidate")
    parser.add_argument("--minimum", type=int, default=16, help="minimum local contrast and residual")
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--require-all", action="store_true", help="fail on missing or ambiguous captures")
    args = parser.parse_args()
    if not 1 <= args.minimum <= 255 or args.csv.resolve() in {args.joints.resolve(), args.captures.resolve()}:
        parser.error("expected a minimum of 1..255 and a separate output")
    counts = compare(args.joints, args.captures, args.image, args.csv, args.minimum)
    print(", ".join(f"{counts[k]} {k}" for k in ("point", "sampled", "missing", "ambiguous")))
    if args.require_all and (counts["missing"] or counts["ambiguous"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
