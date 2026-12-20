"""Read only 26 pinned historical SP SW images. No new capture, no timeline search."""

import argparse
from hashlib import sha256
from pathlib import Path

from check_wide_static import CROP, DOC, record, require, rows


def inspect(sample, root):
    from PIL import Image

    anchor = sample["anchor"]
    # Choose by the checksum already recorded by fresh_photo.py, not a filename
    # inferred from the VM advance. Display lags the update by a field.
    (path,) = [
        p
        for p in root.glob(f"fresh*/{anchor}_21-*.png")
        if sha256(p.read_bytes()).hexdigest() == sample["ref21"]
    ]
    with Image.open(path) as src:
        require(src.size == (640, 448), "raw 640x448 required")
        img = src.convert("RGB")
    pixels = img.load()
    black = [next((x for x in range(81) if max(pixels[x, y]) > 1), 81) for y in CROP]

    def peak(direction):
        def edge(i):
            return sum(
                max(abs(a - b) for a, b in zip(pixels[i - 1, y], pixels[i, y])) > 14
                for y in range(357)
            )

        counts = [edge(i if direction == 1 else 640 - i) for i in range(1, 81)]
        return counts.index(max(counts)) + 1, max(counts)

    left, lrows = peak(1)
    right, rrows = peak(-1)
    return dict(
        anchor=anchor,
        clock=sample["clock"],
        black=" ".join(map(str, black)),
        left=left,
        lrows=lrows,
        right=right,
        rrows=rrows,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "root", type=Path, nargs="?", help="optional work/widesim with saved SW PNGs"
    )
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    samples = rows(DOC / "wide-samples.csv")
    observations = DOC / "wide-pixels.csv"
    if args.root:
        record([inspect(r, args.root) for r in samples], observations, args.write)
    elif args.write:
        p.error("--write requires original PNGs")
    measured = rows(observations)
    geometry = rows(DOC / "wide-geometry.csv")
    require(len(measured) == len(samples) == len(geometry) == 26, "sample count")
    for q, r, sample in zip(geometry, measured, samples):
        for k in ("anchor", "clock"):
            require(q[k] == r[k] == sample[k], "misaligned receipt")
        if q["left_deficit"] or q["anchor"] == "199-999":
            predicted = list(map(float, q["left_deficit"].split())) or [0] * len(CROP)
            seen = list(map(int, r["black"].split()))
            require(len(predicted) == len(seen) == len(CROP), "row count")
            same = sum(abs(a - b) <= 1 for a, b in zip(predicted, seen))
            print(
                q["anchor"],
                q["clock"],
                "first nonblack within one column",
                same,
                "/",
                len(CROP),
            )
    print(
        len(measured), "image files checked" if args.root else "saved measurements only"
    )


if __name__ == "__main__":
    main()
