"""Check the colours and original area of each drawn side against the source disc.

    SRWZ_DISC=finished.iso python check_wide_art.py --base source.iso --csv colours.csv

The PNG may include a painted seam over the original, but the baker must leave
the readable source intact. Compare the actual palette bank of each use, even
when the drawing is shared. This does not judge the shape or the lighting.
Use --strict to also reject differences in the drawing's unused overlap.

A side also has to cover what is behind it where the picture itself does: with
colours that are nearly solid it is a shade off all along the seam, and the
colours alone do not tell (the sleeve of TCI 110, the hair of TWP 486).

Where both sides of a seam are solid and plain, they have to be the same
colour ("step"), and no clear slit may lie between them ("slit"). A line of
the drawing that crosses the seam aslant is looked for some lines up and down.
What was looked at in the composed picture and does not show is in SEEN.
--pictures saves the frame where each told seam is longest, with the edition,
member, sequence, clock and place in its name, the seam between two red ticks.
"""
import argparse
import csv
import ctypes as ct
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from script_assets import Archive, DISC, EDITION, JP, sp_numbers
import wide_strips as strips
from wide_textures import Textures


FIELDS = ("archive", "member", "drawing", "painted", "outside_palette", "changed_colours",
          "overlap_outside_seam", "changed_source", "thin", "step", "slit")
SOLID, THIN = 250, 6  # of 255: a texel that covers, and how much less the drawn one may
PLAIN, STEP, LINE = 6, 5, 48  # of 255: the most within a plain colour, the least of a step, the least of a drawn line
ASLANT = 6                    # lines up and down that a slanted outline may be off
STEPS, SLITS, RUN = 8, 8, 4  # lines along a seam from which a side is told
SEEN = {  # (drawing, side): why what is told of it does not show
    ("tci0027-19615557", "right"): "an outline goes from brown to black, and a few lines of a dark corner",
    ("twp0494-2e184c25", "left"): "grey in a glow, 12 of 255 on eight lines",
    ("twp0469-d25f4ec8", "right"): "four short pieces of three lines; every band goes on",
    ("tci0155-0000-336-136", "right"): "a dark fold that begins at the seam, on dark cloth",
    ("twp0658-020c-440-0", "top"): "a dark shape that ends at the seam on eight lines",
    ("twp0491-0208-0-0", "left"): "hair a shade off behind the face; not seen in the frame",
    ("tci0155-0004-0-0", "right"): "dark cloth, 6 of 255; never inside the frame",
    ("tci0155-0004-0-248", "right"): "dithered cloth, 6 of 255; one clock",
    ("tci0155-0001-0-0", "right"): "the slit is the outline of the sleeve, drawn past the seam",
    ("twp0582-e111b39f", "right"): "black on black, 6 of 255",
    ("twp0494-5ed3123c", "right"): "dark brown, 7 of 255; not seen in the frame",
    ("twp0278-7b079ab4", "right"): "under a flash",
    ("twp0347-e92936d4", "right"): "dark blue, 6 of 255; gone under motion lines",
    ("twp0483-3dd90e28", "right"): "behind another part",
    ("twp0876-d6282914", "right"): "under the lines and colours of the cut",
    ("twp0581-737ac27c", "right"): "in the dark, then under a flash",
    ("tci0002-0000-0-0", "right"): "an outline that crosses the seam",
    ("twp0943-0718-216-0", "right"): "torn edge of a flame",
}


def regions(row, shape):
    """Drawn area and the part of the original that is not a seam."""
    ox, oy = row["origin"]
    _, _, w, h = row["rect"]
    paint, centre = np.zeros(shape, bool), np.ones((h, w), bool)
    for side in strips.SIDES:
        if not row[side]:
            continue
        x, y, a, b = strips.box(row, side)
        paint[oy + y:oy + y + b, ox + x:ox + x + a] = True
        n = row["pads"].get(side, 0) + 1
        if side == "left":
            centre[:, :n] = False
        elif side == "right":
            centre[:, -n:] = False
        elif side == "top":
            centre[:n] = False
        else:
            centre[-n:] = False
    return paint, centre


def compare(row, drawing, original, packed, source_palette, packed_palette):
    idx, _, clear = drawing
    paint, centre = regions(row, idx.shape)
    ox, oy = row["origin"]
    h, w = original.shape
    cut = np.s_[oy:oy + h, ox:ox + w]
    palette, final = np.asarray(source_palette), np.asarray(packed_palette)
    if row["free"]:
        x, y, a, b = strips.box(row, "free")
        mask = np.zeros_like(centre)
        mask[y:y + b, x:x + a] = palette[original[y:y + b, x:x + a], 3] == 0
        centre[mask] = False
        paint[cut] |= mask
    extension = idx[paint & ~clear]
    available = {tuple(c) for c in palette[np.unique(original)]}
    outside = sum(tuple(palette[i]) not in available for i in np.unique(extension))
    changed = (palette[extension] != final[extension]).any(axis=1)
    overlap = (palette[idx[cut]] != palette[original]).any(axis=2) & ~clear[cut] & centre
    overwritten = (palette[original] != final[packed]).any(axis=2)
    return len(extension), outside, int(changed.sum()), int(overlap.sum()), int(overwritten.sum())


def thin(row, index, colours):
    """Lines along the seams where the picture is solid and the drawn side lets
    what is behind it show. An outline that crosses the seam has a few such
    lines; a side is told when they are the most of it."""
    ox, oy = row["origin"]
    alpha, out = np.where(index < 0, 0, np.asarray(colours)[index, 3]), 0
    for side in strips.SIDES:
        if not row[side]:
            continue
        x, y, w, h = strips.box(row, side)
        x, y, pad = x + ox, y + oy, row["pads"].get(side, 0)
        if side in ("left", "right"):
            part, other = alpha[y:y + h], x + w if side == "left" else x
            lines, step = part.T, 1 if side == "left" else -1
        else:
            part, other = alpha[:, x:x + w], y + h if side == "top" else y
            lines, step = part, 1 if side == "top" else -1
        seam = other if step > 0 else other - 1
        ours = np.median(lines[sorted(seam + step * (pad + k) for k in range(1, 6))], 0)
        drawn = np.median(lines[sorted(seam - step * k for k in range(1, 6))], 0)
        solid = (ours >= SOLID) & (drawn > 0)
        less = solid & (drawn < ours - THIN)
        if less.sum() >= 12 and 2 * less.sum() > solid.sum():
            out += int(less.sum())
    return out


def seams(row, index, colours):
    """{side: (step, slit)}: lines along each seam where plain colours do not
    meet, and where a clear slit parts what is solid on both sides."""
    ox, oy = row["origin"]
    texels, out = np.asarray(colours, float)[index], {}
    texels[index < 0] = 0
    for side in strips.SIDES:
        if not row[side]:
            continue
        x, y, w, h = strips.box(row, side)
        x, y, pad = x + ox, y + oy, row["pads"].get(side, 0)
        if side in ("left", "right"):
            part, seam = texels[y:y + h], x + w if side == "left" else x
        else:
            part, seam = texels[:, x:x + w].swapaxes(0, 1), y + h if side == "top" else y
        inward = 1 if side in ("left", "top") else -1
        seam += inward * pad  # the drawing starts within the picture
        near, last = seam if inward > 0 else seam - 1, part.shape[1] - 1
        ours, drawn = (part[:, np.clip([near + k for k in ks], 0, last)] for ks in
                       ([inward * k for k in range(1, 5)], [-inward * k for k in range(2, 6)]))  # after a line of blend
        a, b = np.median(ours, 1), np.median(drawn, 1)
        solid = (ours[..., 3].min(1) >= 200) & (drawn[..., 3].min(1) >= 200)
        plain = solid & (np.ptp(ours, 1)[:, :3].max(1) <= PLAIN) & (np.ptp(drawn, 1)[:, :3].max(1) <= PLAIN)

        def off(one, other):
            """How far each line's colour is from the nearest solid one of the lines around it."""
            best = np.full(len(one), 999.0)
            for k in range(-ASLANT, ASLANT + 1):
                to = np.arange(len(one)) + k
                ok = (to >= 0) & (to < len(one))
                to = to.clip(0, len(one) - 1)
                best = np.where(ok & (other[to, 3] >= 128), np.minimum(best, np.abs(one - other[to])[:, :3].max(1)), best)
            return best

        far = np.maximum(off(a, b), off(b, a))
        step = plain & (far >= STEP) & (np.abs(a - b)[:, :3].max(1) <= LINE)
        gap = part[:, max(0, seam - 4):seam + 4, 3].min(1) < 100
        slit = gap & (ours[:, 2:, 3].min(1) >= 200) & (drawn[:, 2:, 3].min(1) >= 200)
        # An outline's own soft edge that crosses the seam is clear for a line or three.
        edge = np.flatnonzero(np.diff(np.pad(slit, 1).astype(int)))
        out[side] = int(step.sum()), int(sum(n for n in edge[1::2] - edge[::2] if n >= RUN))
    return out


def told(row, found):
    """The sides whose seam would show and that nobody looked at."""
    return [side for side, (step, slit) in found.items()
            if (step >= STEPS or slit >= SLITS) and (row["name"], side) not in SEEN]


def picture(archive, n, row, side, out):
    """Save the frame where a seam is longest within 16:9; the path, or None where it never is."""
    from check_wide_picture import Checker, archive as of
    from wide_player import Sequence, instances, media, shot, tops
    ends = {"left": (0, 2), "right": (1, 3), "top": (0, 1), "bottom": (2, 3)}[side]
    corners, best = np.empty((4096, 11), "<f4"), (0, None)
    with TemporaryDirectory() as tmp:
        player = Checker(tmp)
        c = player.sc.c
        data, _ = media(archive, n)
        player.start(archive)
        player.member, player.numbers, player.places = n, {}, {}
        player.c.check_start()
        lib = player.library(data, list(of(archive).resources(n, data)))
        for key in tops(lib, player.cutin or player.place):
            for clock, frame, _ in player.play(lib, key):
                count = c.shot_corners(*instances(frame), ct.c_float(1.0), ct.c_void_p(corners.ctypes.data), len(corners))
                for q in corners[:count].tolist():
                    at = frame[int(q[8])]
                    if at[5]["data"] is not lib.data:
                        continue
                    sprite = Sequence(c, at[5]).sample(int(q[9]))[at[1]].copy()
                    sprite["b"] = int(sprite["b"]) & 0x7fffffff
                    if not strips.holds(row, sprite):
                        continue
                    p = np.array(q[:8]).reshape(4, 2)
                    u, v, w, h = strips.source(sprite)
                    across, down = (p[1] - p[0]) / w, (p[2] - p[0]) / h
                    x, y, a, b = strips.box(row, side)
                    edge = {"left": ((a, 0), (a, b)), "right": ((x, 0), (x, b)), "top": ((0, b), (a, b)), "bottom": ((0, y), (a, y))}[side]
                    x0, y0, _, _ = row["rect"]
                    first, last = (p[0] + across * (s + x0 - u) + down * (t + y0 - v) for s, t in edge)
                    line = np.linspace(first, last, 60)
                    inside = (np.abs(line[:, 0]) < 420) & (np.abs(line[:, 1] + 40) < 180)
                    size = inside.mean() * np.hypot(*(last - first)) * min(int(sprite["color"][3]), 128) / 128
                    if size > best[0]:
                        best = size, (key, clock, line[inside], list(frame))
        if best[1] is None:
            return None
        key, clock, line, frame = best[1]
        image = np.clip(shot(player.sc, frame, 1, width=853, height=480), 0, 255).astype("u1")
        for x, y in (line[0], line[-1]):
            x, y = round(x + 426.5), round(y * 480 / 448 + 240)
            image[max(0, y - 1):y + 2, [k for k in (*range(x - 14, x - 5), *range(x + 6, x + 15)) if 0 <= k < 853]] = 255, 0, 0
        x, y = line.mean(0).round().astype(int)
        path = out / f"{EDITION}-{archive}{n}-{row['name']}-{side}-{key[0]}.{key[1]}-{clock}-x{x}y{y}.png"
        Image.fromarray(image).save(path)
        return path


def audit(row, before, after):
    tag = int(row["texture"], 16)
    kind, picture, bank = 4 if tag & 3 else 5, tag >> 2 & 15, tag >> 8
    original, packed = (strips.texels(t, None, kind, picture, *row["rect"]) for t in (before, after))
    drawing = strips.drawing(row)
    index = np.where(drawing[2], -1, drawing[0])
    return (*compare(row, drawing, original, packed, before.colours(kind, bank), after.colours(kind, bank)),
            thin(row, index, drawing[1])), seams(row, index, drawing[1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=JP)
    parser.add_argument("--only", nargs="+", metavar="ARCHIVE:N")
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--pictures", type=Path, help="folder for a frame of each told seam")
    args = parser.parse_args()
    drawings = strips.listed()
    members = {(ar, n): drawings[ar, sp] for (ar, n), (sp, _) in sorted(sp_numbers().items())
               if (ar, sp) in drawings and (not args.only or f"{ar}:{n}" in args.only)}
    if not members:
        parser.error("no drawings selected")
    if args.pictures:
        args.pictures.mkdir(parents=True, exist_ok=True)
    checked = failed = overlaps = 0
    with args.csv.open("w") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(FIELDS)
        for (ar, n), rows in members.items():
            before, after = (Textures(Archive(ar, disc).read(n, True)) for disc in (args.base, DISC))
            for row in rows:
                values, found = audit(row, before, after)
                each = [" ".join(f"{side}:{v[i]}" for side, v in found.items() if v[i]) for i in (0, 1)]
                writer.writerow((ar, n, row["name"], *values, *each))
                checked += 1
                pixels, outside, changed, overlap, overwritten, less = values
                if overlap:
                    overlaps += 1
                    print(ar, n, row["name"], overlap, "overlapping texels differ in the drawing,",
                          overwritten, "in the packed source", flush=True)
                if not pixels or outside or changed or overwritten or less or args.strict and overlap:
                    failed += 1
                    print(ar, n, row["name"], *values, flush=True)
                for side in told(row, found):
                    failed += 1
                    print(ar, n, row["name"], side, "seam: step on {} lines, slit on {}".format(*found[side]), flush=True)
                    if args.pictures:
                        print("  ", picture(ar, n, row, side, args.pictures) or "never in the frame", flush=True)
    print(len(members), "files,", checked, "uses,", overlaps, "drawing overlaps,", failed, "failures")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
