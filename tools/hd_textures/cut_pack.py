"""Cut an HD pack of whole textures into the files newer PCSX2 / ARMSX2 look for.

    python3 cut_pack.py TABLE.tsv.gz PACK OUTPUT/replacements

PACK holds PNGs under the names older versions gave whole textures, in any
folders. Needs only Pillow and the table made by build_table.py; no game disc.
The pack is only read. Files already there are kept, so a stopped run can go on:
delete them after repainting a picture.
"""

import argparse
from collections import Counter
import csv
import gzip
from itertools import groupby
from multiprocessing import Pool
import os
from pathlib import Path
import shutil

from PIL import Image


def mend(part, solid, s):
    """Upscaling whole textures blended the border of a part with the clear
    texels beside it, which shows as a thin line where parts meet. Where the
    game's own edge is opaque, a pixel of the outermost texel that is clearer
    than the one behind it becomes a copy of that one."""
    px, (w, h) = part.load(), part.size
    left, top, right, bottom = (int(m, 16) for m in solid.split(","))
    for mask, n, at in (
        (left, h, lambda i, d: (d, i)), (right, h, lambda i, d: (w - 1 - d, i)),
        (top, w, lambda i, d: (i, d)), (bottom, w, lambda i, d: (i, h - 1 - d)),
    ):
        for i in range(n):
            if mask >> i // s & 1:
                behind = px[at(i, s)]
                for d in range(s - 1, -1, -1):
                    p = px[at(i, d)]
                    if p[3] < behind[3] - 8:
                        px[at(i, d)] = behind
                    else:
                        behind = p


def beyond(im, w, h):
    """A picture drawn past its right and bottom edges: go on with the edge pixels."""
    out = Image.new(im.mode, (w, h))
    out.paste(im, (0, 0))
    if w > im.width:
        out.paste(im.crop((im.width - 1, 0, im.width, im.height)).resize((w - im.width, im.height)), (im.width, 0))
    if h > im.height:
        out.paste(out.crop((0, im.height - 1, w, im.height)).resize((w, h - im.height)), (0, im.height))
    return out


def link(have, to):
    """The same picture under a second name."""
    try:
        os.link(have, to)
    except OSError:
        shutil.copyfile(have, to)


def fitted(im, width, bits):
    """The picture at a whole multiple of the game's size. Older versions stretched
    any picture over the whole texture, so one of another size is stretched as well.
    The emulators read RGB and RGBA only: a PNG with a palette would come out clear."""
    im.load()
    if im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGBA")
    height = 1 << (bits >> 10 & 15)
    s = max(1, -(-im.width // width), -(-im.height // height))
    size = width * s, height * s
    if im.size == size:
        return im
    return im.convert("RGBA").resize(size, Image.Resampling.BICUBIC)


def cut(args):
    source, rows, out, edges = args
    todo = [r for r in rows if not (out / f"{r['folder']}-regions" / r["name"]).exists()]
    if not todo:
        return 0
    with Image.open(source) as opened:
        im = fitted(opened, int(todo[0]["width"]), int(todo[0]["source"][-12:-4], 16))
        made = {}
        for r in todo:
            x, y, w, h, width = (int(r[k]) for k in ("x", "y", "w", "h", "width"))
            s = im.width // width
            to = out / f"{r['folder']}-regions" / r["name"]
            part = to.with_suffix(f".{os.getpid()}.part")
            box = (x * s, y * s, (x + w) * s, (y + h) * s)
            solid = r.get("solid") if edges and im.mode == "RGBA" else ""
            if (box, solid) in made:
                link(made[box, solid], part)
                part.replace(to)
                continue
            made[box, solid] = to
            if box == (0, 0, *im.size) and not solid and im is opened:
                shutil.copyfile(source, part)
                part.replace(to)
                continue
            past = box[2] > im.width or box[3] > im.height
            piece = beyond(im, *box[2:]) if past and not (x or y) else im.crop(box)
            if solid:
                mend(piece, solid, s)
            piece.save(part, "PNG")
            part.replace(to)
    return len(todo)


def pictures(pack, skip, prefer=()):
    """The PNGs of a pack by file name, and the names found more than once. Of several
    pictures with one name the largest counts, then one in a preferred folder, then the
    one whose folder comes first."""
    places = {}
    for p in sorted(pack.rglob("*.png")):
        if not set(p.relative_to(pack).parts[:-1]) & set(skip):
            places.setdefault(p.name, []).append(p)

    def rank(path):
        folders = path.relative_to(pack).parts[:-1]
        with Image.open(path) as im:
            return -im.width * im.height, next((i for i, f in enumerate(prefer) if f in folders), len(prefer))

    twice = {name: found for name, found in places.items() if len(found) > 1}
    return {name: min(found, key=rank) if name in twice else found[0] for name, found in places.items()}, twice


def choose(rows, found):
    """One row for each new name, the first whose whole texture the pack has."""
    chosen = {}
    for r in rows:
        if r["source"] in found:
            chosen.setdefault(r["name"], r)
    return sorted(chosen.values(), key=lambda r: r["source"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("table", type=Path)
    ap.add_argument("pack", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--skip", action="append", default=[], metavar="FOLDER", help="leave a folder of the pack out")
    ap.add_argument("--prefer", action="append", default=[], metavar="FOLDER",
                    help="of pictures with one name and size take the one in this folder")
    ap.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    ap.add_argument("--keep-edges", action="store_true", help="cut only, leave every pixel as it is")
    o = ap.parse_args()
    found, twice = pictures(o.pack, o.skip, o.prefer)
    if twice:
        print(len(twice), "names are in the pack more than once; taken from:",
              dict(Counter(found[n].parent.name for n in twice)))
    with gzip.open(o.table, "rt", newline="") as f:
        rows = choose(csv.DictReader(f, delimiter="\t"), found)
    for folder in {r["folder"] for r in rows}:
        (o.out / f"{folder}-regions").mkdir(parents=True, exist_ok=True)
    jobs = [(found[s], list(g), o.out, not o.keep_edges) for s, g in groupby(rows, key=lambda r: r["source"])]
    made = 0
    with Pool(o.workers) as pool:
        for n, done in enumerate(pool.imap_unordered(cut, jobs), 1):
            made += done
            if n % 500 == 0 or n == len(jobs):
                print(f"{n}/{len(jobs)} pictures, {made} files", flush=True)
    unused = sorted(set(found) - {r["source"] for r in rows})
    if unused:
        print(len(unused), "pictures of the pack are not in the table, or others hold the same parts:", *unused[:10])


if __name__ == "__main__":
    main()
