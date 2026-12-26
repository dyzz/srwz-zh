"""Pictures of battle frames, as wide as 16:9: the disc's file beside the baked
one. Offline; the sprites alone, over a plain colour, without units,
background and messages.

    render_wide_frames.py TWP:N:SEQUENCE:CLOCK|TCI:N:SEQUENCE:CLOCK ... [--out DIR]

SEQUENCE: its offset in the disc's file, as in shots.txt.
"""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from bake_wide_pieces import PLAIN, Baker
from script_assets import ROOT, require
from wide_player import archive, media, shot, tops

SIZE = 640, 360


def pictures(b, name, n, seq, clock):
    """The frame as 4:3 has it from the disc, and as 16:9 has it baked."""
    d, blocks = media(name, n)
    new, _ = b.bake(name, n)
    b.start(name, n)
    lib = b.library(d, blocks)
    key = next((k for k in tops(lib, True) if lib.res[k[0]][0].table[k[1]] == seq), None)
    require(key, "no such sequence")
    out = []
    for wide, data, where in ((0, d, blocks), (1, new, list(archive(name).resources(n, new)))):
        lib = b.library(data, where)
        found = next(((f, v) for c, f, v in b.play(lib, key) if c == clock), None)
        require(found, "no such clock")
        b.look(found[1] if wide else PLAIN)
        out.append(shot(b.sc, found[0], wide))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("frames", nargs="+")
    p.add_argument("--out", type=Path, default=ROOT / "work/analysis/wide-frames")
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        b = Baker(tmp)
        for case in args.frames:
            name, *where = case.split(":")
            page = Image.new("RGB", (2 * SIZE[0] + 4, SIZE[1]), "magenta")
            for i, rgb in enumerate(pictures(b, name, *map(int, where))):
                im = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).resize(SIZE, Image.BILINEAR)
                page.paste(im, (i * (SIZE[0] + 4), 0))
            page.save(args.out / (case.replace(":", "-") + ".png"))


if __name__ == "__main__":
    main()
