"""Find narrow gaps in moving cut-in masks with light and dark backgrounds.

    SRWZ_DISC=disc.iso python check_wide_masks.py --csv masks.csv
        [--archive TWP] [--only TCI:104] [--images DIR]

Black scenery can hide an opening completely. Render the same pose over
two background colours and look for the background showing through near
the rim of an otherwise dark matte. Screen coordinates are 640 by 224.
This is a survey. A silhouette or a moving transition can also meet the
screen edge, so check the neighbouring poses before extending a mask.
"""
import argparse
import csv
import ctypes as ct
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from check_wide_extensions import Extensions
from script_assets import ARCHIVES, Archive, DISC, require
from wide_player import instances

FIELDS = "archive member camera pose clock side first last width pixels transmission".split()


def gaps(dark, bright):
    """Inside to outside. Count only runs open to the rim and bounded on
    both ends along it. The opening must meet a flat dark area on its
    inner side. A diagonal wipe across the whole screen is not a gap.
    """
    through = np.subtract(bright, dark, dtype=np.int16).min(axis=2)
    open_rows = through[:, -1] >= 140
    bounds = np.flatnonzero(np.diff(np.pad(open_rows, 1).astype(int)))
    for lo, hi in zip(bounds[::2], bounds[1::2]):
        if lo == 0 or hi == len(through) or not 3 <= hi - lo <= 80:
            continue
        # An outline between two exposed areas can be one texel wide.
        if max(bright[lo - 1, -1].max(), bright[hi, -1].max()) > 72:
            continue
        region = through[lo:hi, ::-1]
        width = np.minimum.accumulate(region >= 140, axis=1).sum(1)
        if width.max() > 48 or width.sum() < 8:
            continue
        rows = np.arange(lo, hi)
        inside = bright[rows[:, None], -(width[:, None] + np.arange(2, 12))]
        if (inside.max(axis=(1, 2)) <= 44).sum() < max(3, len(rows) // 2):
            continue
        yield int(lo), int(hi - 1), int(width.max()), int(width.sum()), int(region[:, 0].max())


class Masks(Extensions):
    def __init__(self, tmp, disc):
        super().__init__(tmp, disc)
        self.c.mask_sides.argtypes = [ct.c_void_p, ct.c_int]
        self.dark = (ct.c_float * 3)(0, 0, 0)
        self.light = (ct.c_float * 3)(226, 226, 226)

    def margin(self, at, start, bg):
        require(self.c.edge_columns(*at, -1, -1, start, start + 79, bg, self.front.ctypes.data) >= 0,
                "cannot render mask")
        rgb = self.front[:, start:start + 80].clip(0, 255).astype("u1")
        return rgb if start else rgb[:, ::-1]

    def openings(self, frame, *, all_sides=False):
        at = instances(frame)
        sides = 3 if all_sides else self.c.mask_sides(*at)
        for bit, start in ((1, 0), (2, 560)):
            if not sides & bit:
                continue
            bright = self.margin(at, start, self.light)
            if bright[:, -1].min(1).max() < 140 or bright[:, -1].max(1).min() > 72:
                continue
            dark = self.margin(at, start, self.dark)
            for gap in gaps(dark, bright):
                yield ("right" if start else "left"), *gap


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", choices=("TWP", "TCI"), default="TCI")
    parser.add_argument("--only", nargs="+", metavar="ARCHIVE:N")
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--images", type=Path)
    args = parser.parse_args()
    ar = args.archive
    members = [n for n in range(ARCHIVES[ar]) if not args.only or f"{ar}:{n}" in args.only]
    if args.only and len(members) != len(set(args.only)):
        parser.error("member outside the selected archive")
    if args.images:
        from PIL import Image
        args.images.mkdir(parents=True, exist_ok=True)
    source = Archive(ar, DISC)
    total = hits = 0
    with TemporaryDirectory() as tmp, args.csv.open("w") as f:
        player = Masks(tmp, DISC)
        out = csv.writer(f, lineterminator="\n")
        out.writerow(FIELDS)
        for i, n in enumerate(members, 1):
            for pose, (key, t, frame) in enumerate(player.frames(source, n)):
                total += 1
                records = list(player.openings(frame, all_sides=ar == "TCI"))
                if not records:
                    continue
                for record in records:
                    hits += 1
                    out.writerow((ar, n, "/".join(map(str, key)), pose, t, *record))
                if args.images:
                    for name, bg in (("dark", player.dark), ("light", player.light)):
                        rgb = np.empty_like(player.front)
                        require(player.c.edge_columns(*instances(frame), -1, -1, 0, 639, bg, rgb.ctypes.data) >= 0,
                                "cannot render mask example")
                        Image.fromarray(rgb.clip(0, 255).astype("u1")).save(args.images / f"{ar}{n}-{pose}-{name}.png")
            if i % 25 == 0 or i == len(members):
                print(i, "of", len(members), "files,", total, "poses,", hits, "openings", flush=True)
                f.flush()


if __name__ == "__main__":
    main()
