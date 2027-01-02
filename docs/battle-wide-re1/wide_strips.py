"""Drawn borders: pictures that 4:3 cuts at its border, painted further by hand.

wide-strips.csv names each picture (file, texture, source rectangle) and how
many texels were drawn on which side; the drawings themselves are game art and
stay in work/. For bake_wide_pieces.py:

  paint   lays the drawn texels that 16:9 ever shows into parts of the file's
          own pictures that no key reads. The file keeps its size.
  sprite  the child of the picture's node that shows one such part.

Column `half`: from that row on a side is stored at half its size and drawn
twice as large, for smooth shading in a file with little room. `four`,
side:row:palette: from that row on the side goes into the 4-bit picture
instead, in the 16 colours it has most, laid in a palette row nothing reads.
Sides of the same drawing may share an unused row if the whole drawing fits. `up`,
`down`: how many rows above and below the picture its left and right sides
reach. `clean`: 16:9 leaves out the picture's `pads` and the line before them,
which show specks of the art next to it. `free`: a part of
the picture itself that is clear and gets drawn too. `inside`: the sides go
while 4:3 shows where the picture ends. `slit`: keys show some rows of the
picture only, and its left and right the same. `short`: for
check_wide_strips.py, how many texels a side may lack; looked at, and either on
the last lines of the screen or in the few clocks of a cross fade.

A key that shows less than the whole picture, as in a zoom, first goes on with
the rest of it, unless 4:3 shows that end.

A shot whose pictures all go on by themselves needs no enlargement, so those
that show a picture listed here have none (Baker.drawn_in).
"""
from collections import Counter, defaultdict, namedtuple
import csv
import json

import numpy as np
from PIL import Image, ImageDraw

from script_assets import DOC, ROOT, require, resource, tracks
from srwz.psmt4 import _stored_location
from srwz.tim2_writeback import _csm1_palette_offset, _psmt8_stored_offset
from wide_textures import Textures
from wide_tracks import ALONGX, EXPLICIT, FLIP, HIDDEN, LINEAR, MODE, REVERSE, SKIP_TEX2, SOLID, TINT, read_track

LIST, ART = DOC / "wide-strips.csv", ROOT / "work/codex-handoff/strips"
SIDES = "left", "right", "top", "bottom"
PLAIN = 0x44  # ALPHA_1 of a plain blend
Part = namedtuple("Part", "x y w h m2 m3 u v size")  # x, y from the picture's corner; m2 None: the picture's


class Turned(Part):
    """Stored a quarter turn counter-clockwise. u,v are storage coordinates."""

    __slots__ = ()


SHADE, RUN = 2, 5  # how far off, and for how many rows, a seam has to be
LEAST = 0.5  # of the picture a key has to show to be taken for it
CROP = 80  # and what it may leave out on a side


def listed():
    """{(archive, file): its rows}"""
    out = defaultdict(list)
    with LIST.open() as f:
        for r in csv.DictReader(f):
            r["rect"], r["origin"] = (tuple(map(int, r[k].split(","))) for k in ("rect", "origin"))
            r["pads"], r["short"] = ({k: int(v) for k, v in (q.split(":") for q in r[c].split())} for c in ("pads", "short"))
            r.update((k, int(r[k])) for k in SIDES)
            r["half"] = int(r["half"] or 9999)
            r["up"], r["down"] = int(r["up"] or 0), int(r["down"] or 0)
            r["clean"] = r["clean"] == "on"
            r["free"] = tuple(map(int, r["free"].split(","))) if r["free"] else None
            r["inside"] = r["inside"] == "off"
            r["slit"] = r["slit"] == "on"
            r["four"] = [(q[0], int(q[1]), int(q[2])) for q in (v.split(":") for v in r["four"].split())]
            for n in [r["file"], *r["also"].split()]:
                out[r["archive"], int(n)].append(r)
    return dict(out)


def holds(row, s):
    """Does a key show this picture, or most of it?"""
    b, m3 = int(s["b"]), int(s["m"][3])
    if b & (HIDDEN | SOLID | EXPLICIT) or (m3 ^ int(row["texture"][2:], 16)) & 63:
        return False
    x0, y0, w0, h0 = row["rect"]
    x, y, w, h = source(s)
    return x >= x0 and y >= y0 and x + w <= x0 + w0 + 3 and y + h <= y0 + h0 + 3 and w >= LEAST * w0 and \
        (h >= LEAST * h0 or row.get("slit", False))


def shows(row, s, m=None):
    """The drawn sides that a key goes on with, if it shows this picture. m:
    where it hangs; a side it leaves out in part counts if 4:3 cuts it."""
    if not holds(row, s):
        return ()
    x0, y0, w0, h0 = row["rect"]
    x, y, w, h = source(s)
    near = [CROP if m is not None and not ends_inside(s, m, k) else 0 for k in ("left", "right")]
    ends = x - x0 <= near[0], x0 + w0 - x - w <= near[1], y == y0, y + h >= y0 + h0
    return tuple(k for k, on in zip(SIDES, ends) if on and row[k])


def source(s):
    return int(s["du"]) & 511, int(s["dv"]) & 511, int(s["u"]), int(s["v"])


def rest(row, s):
    """What key s leaves out of the picture at its left and right: [(side, part of the picture)]."""
    x0, y0, w0, h0 = row["rect"]
    x, y, w, h = source(s)
    h, m3, pads = min(h, y0 + h0 - y), int(s["m"][3]) & 63, row["pads"]
    left, right = x - x0 - pads.get("left", 0), x0 + w0 - x - w - pads.get("right", 0)
    out = []
    if left > 0:
        out.append(("left", Part(x - x0 - left, y - y0, left, h, None, m3, x - left, y, 1)))
    if right > 0:
        out.append(("right", Part(x - x0 + w, y - y0, right, h, None, m3, x + w, y, 1)))
    return out


def box(row, side):
    """x, y, width, height of a drawn side, from the picture's corner."""
    if side == "free":
        return row["free"]
    _, _, w, h = row["rect"]
    n, up, tall = row[side], row["up"], row["up"] + h + row["down"]
    return {"left": (-n, -up, n, tall), "right": (w, -up, n, tall), "top": (0, -n, w, n), "bottom": (0, h, w, n)}[side]


def ends_inside(s, m, side):
    """Does 4:3 show where key s at m ends on its left or right?"""
    u = int(s["u"]) * ((side == "right") != bool(int(s["b"]) & FLIP[0])) + int(s["cx"])
    ends = [m[0] * u + m[2] * y + m[4] for y in (int(s["cy"]), int(s["cy"]) + int(s["v"]))]
    return max(map(abs, ends)) < 320 - RUN


def sight(row, s, m, seen, bottom=112):
    """The 16:9 window as a polygon on the picture, for a key at m."""
    det = m[0] * m[3] - m[1] * m[2]
    if abs(det) < 1e-6:
        return None
    x0, y0, _, _ = row["rect"]
    du, dv, w, h = source(s)
    out = []
    for x, y in ((seen[0], -112), (seen[1], -112), (seen[1], bottom), (seen[0], bottom)):
        dx, dy = x - m[4], y - m[5]
        a = (dx * m[3] - dy * m[2]) / det - s["cx"]
        b = (m[0] * dy - m[1] * dx) / det - s["cy"]
        out.append(((w - a if s["b"] >> 21 & 1 else a) + du - x0, (h - b if s["b"] >> 20 & 1 else b) + dv - y0))
    return out


def reads(d, blocks):
    """{(5: 8-bit or 4: 4-bit, picture): which texels some key reads}, with one
    around for the filter; and the 4-bit palettes read, as m[2]. Hidden keys
    count: a script may show them by other means."""
    t, palettes = Textures(d), set()
    out = {(k, i): np.zeros((p.height, p.width), bool) for k, q in t.packs.items() for i, p in enumerate(q[1])}
    for bank, lo, hi in blocks:
        r = resource(d, lo, hi)
        for a, b in zip(r.table, r.table[1:]):
            for i, p, e in tracks(d, a, b):
                if i <= 0 or d[p + 1] not in (0, 2, 3):
                    continue
                for s in read_track(d, i, p, e)["s"]:
                    m3, flags = int(s["m"][3]), int(s["b"])
                    if flags & SOLID:
                        continue
                    which = 4 if m3 & 3 else 5, m3 >> 2 & 15
                    if m3 & 3:
                        palettes.add(int(s["m"][2]))
                    if which not in out or m3 & 3 > 1:
                        require(flags & HIDDEN, "a picture that is not there")
                        continue
                    require(not flags & EXPLICIT, "a source rectangle of its own")
                    x, y, w, h = source(s)
                    out[which][max(y - 1, 0):y + h + 1, max(x - 1, 0):x + w + 1] = True
    return t, out, palettes


def drawing(row):
    """The drawing as indices of the picture's palette, from the picture's
    corner minus `origin`; the clear index is -1."""
    a = np.asarray(Image.open(ART / f"{row['name']}.png").convert("RGBA"))
    p = json.loads((ART / "palettes.json").read_text())[row["name"]]
    look = {}
    for i in p["used"]:
        look.setdefault(tuple(p["colours"][i]), i)
    out = np.array([[look[tuple(v)] for v in line] for line in a.tolist()])
    return out, np.array(p["colours"], int), a[..., 3] == 0


def seam(row, index, colours, side):
    """The picture's own last line at the cut is often a blend with nothing.
    Where it is neither like the line before nor the first drawn one, it takes
    the nearer of the two; returned as that one line of indices."""
    ox, oy = row["origin"]
    x, y, w, h = box(row, side)
    pad = row["pads"].get(side, 0)
    across = side in ("left", "right")
    at = {"left": ox + pad, "right": ox + x - 1 - pad, "top": oy + pad, "bottom": oy + y - 1 - pad}[side]
    out = -1 if side in ("left", "top") else 1
    cut = slice(oy + y, oy + y + h) if across else slice(ox + x, ox + x + w)
    line = [index[cut, at + k * out] if across else index[at + k * out, cut] for k in (-1, 0, 1)]
    a, b, c = (colours[q] for q in line)
    odd = ((b < np.minimum(a, c) - 6) | (b > np.maximum(a, c) + 6)).any(1)
    nearer = np.abs(b - a).sum(1) <= np.abs(b - c).sum(1)
    return np.where(odd, np.where(nearer, line[0], line[2]), line[1]), at


def even(index, colours, side, at, cut):
    """The line after the seam and the seam's own are often a shade off both
    sides, one or two lines wide. Down a run of rows that is the cut showing,
    not an outline that crosses it; each line takes the side it is next to."""
    out, across = -1 if side in ("left", "top") else 1, side in ("left", "right")
    view = index[cut] if across else index[:, cut].T
    for first, wide in ((0, 2), (0, 1), (1, 1)):
        lines = [view[:, at + (first + k) * out] for k in range(-1, wide + 1)]
        a, *mid, b = (colours[q][:, :3].mean(1) for q in lines)
        solid = np.all([colours[q][:, 3] == 255 for q in lines], 0)
        low, high = np.minimum(a, b) - SHADE, np.maximum(a, b) + SHADE
        for odd in (np.max(mid, 0) < low, np.min(mid, 0) > high):
            edge = np.flatnonzero(np.diff(np.pad(odd & solid, 1).astype(int)))
            for lo, hi in zip(edge[::2], edge[1::2]):
                if hi - lo < RUN:
                    continue
                r = slice(lo, hi)
                near = np.abs(mid[0][r] - a[r]) <= np.abs(mid[0][r] - b[r])
                new = [lines[0][r], lines[-1][r]] if wide == 2 else [np.where(near, lines[0][r], lines[-1][r])]
                for k, v in enumerate(new):
                    view[r, at + (first + k) * out] = v


def free_rects(used):
    """All largest free rectangles of a picture: [(x, y, w, h)]."""
    h, w = used.shape
    run, out = np.zeros(w + 1, int), set()
    for y in range(h):
        run[:w] = np.where(used[y], 0, run[:w] + 1)
        below = y + 1 < h and ~used[y + 1]
        stack = []
        for x in range(w + 1):
            start = x
            while stack and stack[-1][1] > run[x]:
                start, tall = stack.pop()
                if y + 1 == h or not below[start:x].all():
                    out.add((start, y - tall + 1, x - start, tall))
            if run[x] and (not stack or stack[-1][1] < run[x]):
                stack.append((start, int(run[x])))
    return [q for q in out if q[2] >= 8 and q[3] >= 8]


class Shelf:
    """Free room in the 8-bit (5) or 4-bit (4) pictures of a file."""

    def __init__(self, used, kind):
        self.used = {i: u.copy() for (k, i), u in used.items() if k == kind}

    def rooms(self):
        return [(k, *q) for k, u in self.used.items() for q in free_rects(u)]

    def take(self, k, x, y, w, h):
        require(not self.used[k][y:y + h, x:x + w].any(), "room")
        self.used[k][y:y + h, x:x + w] = True

    def lay(self, need, whole=False, *, cuts=None):
        """[(x, y, w, h of the drawing, picture, u, v)] covering `need`.

        For a rotating piece, rows or columns keep the two ends of each
        seam identical after GS vertex truncation. Trim the outside only.
        Trimming again after the first cut can create a T junction.
        """
        require(cuts in (None, "rows", "columns", "height", "width"), "unknown strip cuts")
        out, todo = [], [(0, 0, need.shape[1], need.shape[0])]
        while todo:
            x, y, w, h = todo.pop()
            part = need[y:y + h, x:x + w]
            if not part.any():
                continue
            if not whole and (not cuts or not out):
                ys, xs = np.flatnonzero(part.any(1)), np.flatnonzero(part.any(0))
                x, y, w, h = x + int(xs[0]), y + int(ys[0]), int(xs[-1] - xs[0]) + 1, int(ys[-1] - ys[0]) + 1
                if cuts == "height":
                    # Share both ends of the vertical edge with its parent.
                    y, h = 0, need.shape[0]
                elif cuts == "width":
                    x, w = 0, need.shape[1]
            best = None
            for k, fx, fy, fw, fh in self.rooms():
                a, b = min(w, fw), min(h, fh)
                if a < w and b < h or whole and (a, b) != (w, h):
                    continue
                if (cuts in ("rows", "width") and a < w) or (cuts in ("columns", "height") and b < h):
                    continue
                score = (a * b, -min(fw - a, fh - b))
                if best is None or score > best[0]:
                    best = score, (k, fx, fy, a, b)
            require(best, f"no room left for {w} x {h}")
            k, fx, fy, a, b = best[1]
            self.take(k, fx, fy, a, b)
            out.append((x, y, a, b, k, fx, fy))
            if a < w:
                todo.append((x + a, y, w - a, h))
            if b < h:
                todo.append((x, y + b, w, h - b))
        return out


def paint(d, blocks, rows, seen, ramps=(), *, cuts=None):
    """(file with the drawn texels, {(name, side): [Part]}). seen: {(name,
    side): which of its texels 16:9 shows}. ramps: names whose keys shade them from
    end to end, which only a whole side can follow."""
    cuts = cuts or {}
    require(cuts.keys() <= {name for name, _ in seen}, "strip cuts for an unused drawing")
    t, used, palettes = reads(d, blocks)
    shelf, out, jobs, parts = {k: Shelf(used, k) for k in t.packs}, bytearray(d), [], {}
    for row in rows:
        index, colours, clear = drawing(row)
        uses = Counter(palette for side, _, palette in row["four"] if (row["name"], side) in seen)
        shared = {}
        for palette, count in uses.items():
            require(palette << 3 not in palettes, "a palette in use")
            palettes.add(palette << 3)
            if count > 1:
                # One CLUT for both sides, including their common corner.
                # Remapping each side separately changes the first one's colours.
                used_here = np.zeros(len(colours), bool)
                used_here[np.unique(index)] = True
                require((used_here & (colours[:, 3] > 0)).sum() <= 15, "too many colours for one shared palette")
                shared[palette] = sixteen(t, out, palette, used_here, np.arange(len(colours)), colours)
        ox, oy = row["origin"]
        own = 4 if int(row["texture"][2:], 16) & 3 else 5
        if row["free"] and any(q[0] == row["name"] for q in seen):
            x, y, w, h = box(row, "free")
            x0, y0 = row["rect"][:2]
            was = texels(t, d, own, int(row["texture"][2:], 16) >> 2 & 15, x0 + x, y0 + y, w, h)
            cut = slice(oy + y, oy + y + h), slice(ox + x, ox + x + w)
            jobs.append(((colours[was][..., 3] == 0) & ~clear[cut], index[cut], False, row, "free", x, y, 1, None, own))
        for side in SIDES:
            if (row["name"], side) not in seen:
                continue
            x, y, w, h = box(row, side)
            pad = row["pads"].get(side, 0) + 1  # and the picture's last own line
            line, at = seam(row, index, colours, side)
            index = index.copy()
            if side in ("left", "right"):
                index[oy + y:oy + y + h, at] = line
            else:
                index[at, ox + x:ox + x + w] = line
            even(index, colours, side, at, slice(oy + y, oy + y + h) if side in ("left", "right") else slice(ox + x, ox + x + w))
            show = np.pad(seen[row["name"], side], 1, mode="edge")  # one around, for rounding
            show = sum(np.roll(show, q, (0, 1)) for q in ((0, 0), (0, 1), (0, -1), (1, 0), (-1, 0)))[1:-1, 1:-1] > 0
            grow = {"left": (0, 0, 0, pad), "right": (0, 0, pad, 0), "top": (0, pad, 0, 0), "bottom": (pad, 0, 0, 0)}
            up, down, near, far = grow[side]
            show = np.pad(show, ((up, down), (near, far)), mode="edge")
            x, y, w, h = x - near, y - up, w + near + far, h + up + down
            cut = slice(oy + y, oy + y + h), slice(ox + x, ox + x + w)
            whole = row["name"] in ramps
            need, index_ = show & ~clear[cut] if not whole else np.ones((h, w), bool), index[cut]
            stop = h
            for _, first, palette in sorted((q for q in row["four"] if q[0] == side), key=lambda q: -q[1]):
                first -= y
                if palette in shared:
                    few = shared[palette][index_[first:stop]]
                else:
                    few = sixteen(t, out, palette, need[first:stop], index_[first:stop], colours)
                jobs.append((need[first:stop], few, whole, row, side, x, y + first, 1, palette << 3, 4))
                stop = max(first, 0)
            half = min(row["half"] - y, stop)
            if half > 0:
                jobs.append((need[:half], index_[:half], whole, row, side, x, y, 1, None, own))
            if half < stop:
                jobs.append((*halve(need[half:], index_[half:], colours), whole, row, side, x, y + half, 2, None, own))
    for need, index, whole, row, side, x, y, size, m2, kind in sorted(jobs, key=lambda q: (-q[2], -int(q[3]["name"] in cuts), -q[0].sum())):
        how = cuts.get(row["name"])
        turned = how == "turn"
        if turned:
            require(side in ("left", "right") and not row.get("slit") and size == 1, "turned strip")
            width = need.shape[1]
            # A horizontal slot can hold the full height. Restore the
            # drawing's coordinates below and undo this turn on its node.
            need, index, how = np.rot90(need), np.rot90(index), "width"
        for a, b, w, h, k, u, v in shelf[kind].lay(need, whole, cuts=how):
            p = t.packs[kind][1][k]
            base = p.offset + p.header_size
            for j in range(h):
                for i in range(w):
                    if kind == 5:
                        out[base + _psmt8_stored_offset(u + i, v + j, p.width)] = index[b + j, a + i]
                    else:
                        at, high = _stored_location(u + i, v + j, p.width, p.height, row_major_pages=True)
                        was = out[base + at]
                        out[base + at] = was & 15 | index[b + j, a + i] << 4 if high else was & 240 | index[b + j, a + i]
            if turned:
                a, b, w, h = width - b - h, a, h, w
            parts.setdefault((row["name"], side), []).append(
                (Turned if turned else Part)(x + size * a, y + size * b, w, h, m2, k << 2 | (kind == 4), u, v, size))
    out = bytes(out)
    require_unread(d, blocks, out)
    return out, parts


def texels(t, d, kind, k, x, y, w, h):
    """The indices a file has at a place of one of its pictures."""
    return np.array([[t.index(kind, k, x + i, y + j) for i in range(w)] for j in range(h)])


def halve(need, index, colours):
    """Both at half size: the mean of each four texels, in the nearest colour of those near."""
    h, w = (q + q % 2 for q in need.shape)
    pad = (0, h - need.shape[0]), (0, w - need.shape[1])
    need, index = np.pad(need, pad), np.pad(index, pad, mode="edge")
    four = colours[index].reshape(h // 2, 2, w // 2, 2, 4).mean((1, 3))
    known = np.unique(index)
    near = ((four[:, :, None] - colours[known]) ** 2).sum(3).argmin(2)
    return need.reshape(h // 2, 2, w // 2, 2).any((1, 3)), known[near]


def sixteen(t, out, palette, need, index, colours):
    """The indices in a new 4-bit palette: clear, then the 15 colours most in use."""
    solid = Counter(q for q in index[need].tolist() if colours[q][3] == 255)
    few = [int(q) for q, _ in solid.most_common(15)]
    clear = np.flatnonzero(colours[:, 3] == 0)
    new = [colours[clear[0]] if len(clear) else np.zeros(4, int)] + [colours[q] for q in few]
    new += [np.zeros(4, int)] * (16 - len(new))
    p = t.packs[4][1][0]
    clut = p.offset + p.header_size + p.image_size
    for i, c in enumerate(new):
        at = clut + 4 * _csm1_palette_offset(palette * 16 + i)
        require(palette >= 0 and clut <= at and at + 4 <= clut + p.clut_size, "palette outside CLUT")
        out[at:at + 4] = bytes([*(int(v) for v in c[:3]), (int(c[3]) + 1) // 2])
    look = np.zeros(len(colours), int)
    for i, c in enumerate(colours):
        if c[3] > 127:
            look[i] = 1 + int(((np.array(new[1:len(few) + 1])[:, :3] - c[:3]) ** 2).sum(1).argmin())
    return look[index]


def require_unread(d, blocks, new):
    """The two files differ only in texels and palette rows that no key of the first reads."""
    t, used, palettes = reads(d, blocks)
    require(len(d) == len(new), "size")
    left = np.frombuffer(d, np.uint8) ^ np.frombuffer(new, np.uint8)
    for (kind, i), u in used.items():
        p = t.packs[kind][1][i]
        base = p.offset + p.header_size
        for y, x in np.argwhere(~u).tolist():
            if kind == 5:
                left[base + _psmt8_stored_offset(x, y, p.width)] = 0
            else:
                at, high = _stored_location(x, y, p.width, p.height, row_major_pages=True)
                left[base + at] &= 15 if high else 240
        if kind == 4 and not i:
            for row in range(len(t.packs[4][2]) // 64):
                if (row & 15) << 3 | row >> 4 not in palettes:
                    at = [base + p.image_size + 4 * _csm1_palette_offset(row * 16 + k) for k in range(16)]
                    for q in at:
                        left[q:q + 4] = 0
    require(not left.any(), "a texel or colour that 4:3 reads")


def soft(s):
    """Is what lies twice on one place seen there?"""
    return int(s["color"][3]) < 128 or int(s["m"][0]) != PLAIN


def joint(row, s, side):
    """Lines of the picture that its drawn left or right has too, all at the
    end of key s: a copy of the key without them joins it exactly. 0: the key
    ends elsewhere."""
    if side not in ("left", "right"):
        return 0
    x, _, w, _ = source(s)
    x0, _, w0, _ = row["rect"]
    return 0 if (x != x0 if side == "left" else x + w != x0 + w0) else row["pads"].get(side, 0) + 1


def trim(row, side, part):
    """The part without its line over the picture's last one; None: that was all."""
    x, y, w, h, m2, m3, u, v, size = part
    bx, by, bw, bh = box(row, side)
    pad = -(-row["pads"].get(side, 0) // size) * size
    if side in ("left", "right"):
        lo, hi = (bx, bx + bw + pad) if side == "left" else (bx - pad, bx + bw)
        a, b = max(0, lo - x + size - 1) // size, max(0, x + size * w - hi + size - 1) // size
        if isinstance(part, Turned):
            return part._replace(x=x + size * a, v=v + b, w=w - a - b) if w > a + b else None
        return part._replace(x=x + size * a, u=u + a, w=w - a - b) if w > a + b else None
    lo, hi = (by, by + bh + pad) if side == "top" else (by - pad, by + bh)
    a, b = max(0, lo - y + size - 1) // size, max(0, y + size * h - hi + size - 1) // size
    return part._replace(y=y + size * a, v=v + a, h=h - a - b) if h > a + b else None


def between(part, top, tall):
    """The part's rows from `top` of the picture on; None: it has none of them."""
    require(part.size == 1, "a slit in a side of half the size")
    skip = max(0, top - part.y)
    h = min(part.y + part.h, top + tall) - part.y - skip
    return part._replace(y=part.y + skip, v=part.v + skip, h=h) if h > 0 else None


def held(q, side):
    """Key q, shaded from end to end, in the colour of the end that `side` is on."""
    axis = 0 if side in ("left", "right") else 1
    flags = int(q["b"])
    if flags & MODE != 0x200 or (flags & ALONGX == 0) != bool(axis):
        return q
    q, far = q.copy(), (side in ("right", "bottom")) != bool(flags & FLIP[axis])
    if far == bool(flags & REVERSE):  # this end has the second colour
        q["color"], flags = q["m"][4:8], flags | TINT
    q["b"] = flags & ~(MODE | ALONGX | REVERSE)
    return q


def cover(q, sides, *, units=12):
    """Cover a rounding crack on selected sides of a child rectangle.

    Keep the far edge fixed. Move the other by 1/units local unit (1/12
    horizontally at 3/4 scale, 1/16 vertically), rounding outwards. Only
    use on reviewed opaque joins. An additive overlap can flash instead.
    """
    require(units > 0, "invalid subpixel step")
    for side in sides:
        k = SIDES.index(side)
        axis, end = divmod(k, 2)
        pos, extent = "xy"[axis], "uv"[axis]
        origin, scale = "c" + pos, "s" + pos
        length = int(q[extent])
        require(length > 0, "cannot cover a zero-length edge")
        anchor = int(q[origin]) + (0 if end else length)
        q[pos] = int(q[pos]) + round(float(q[scale]) * anchor / 4096)
        q[origin] = 0 if end else -length
        q[scale] += (4096 + units * length - 1) // (units * length)


def sprite(row, s, part, child, side, faint=False, joined=False, guard=False):
    """Key s, that shows the picture, as one drawn part beside it, or None.
    child: bake_copy, which hangs a sprite on its own node. faint: a parent
    makes the picture half clear. joined: the picture ends where the part begins."""
    if side in SIDES and not joined and (faint or soft(s)):
        part = trim(row, side, part)
        if not part:
            return None
    if row.get("slit") and side in ("left", "right"):
        part = between(part, int(s["dv"] & 511) - row["rect"][1], int(s["v"]))
        if not part:
            return None
    q = held(s, side) if side in SIDES else s.copy()
    q = q.copy()
    x, y, w, h, m2, m3, u, v, size = part
    x0, y0, _, _ = row["rect"]
    du, dv, w0, h0 = source(s)
    x, y, flags = x + x0 - du, y + y0 - dv, int(q["b"])
    q["cx"] = int(s["cx"]) + (w0 - x - size * w if flags >> 21 & 1 else x)
    q["cy"] = int(s["cy"]) + (h0 - y - size * h if flags >> 20 & 1 else y)
    q["u"], q["v"] = w, h
    q["du"], q["dv"] = int(s["du"]) & ~511 | u, int(s["dv"]) & ~511 | v
    q["m"][3] = int(s["m"][3]) & ~0x3F | m3
    if m2 is not None:
        q["m"][2] = m2
        q["b"] &= ~np.uint32(SKIP_TEX2)  # emit_sprite sets 4 bits and the palette row by TEX2 only
    one = np.array([q])
    require(child(one.ctypes.data), "a strip's tint")
    q = one[0]
    if isinstance(part, Turned):
        require(not guard and size == 1 and side in ("left", "right") and
                bool(flags & FLIP[0]) == bool(flags & FLIP[1]), "unexpected turned strip orientation")
        q["cx"], q["cy"] = int(q["cy"]), -int(q["cx"]) - w
        q["u"], q["v"], q["rot"] = h, w, 90 * 4096
    if size > 1:
        q["x"], q["y"], q["cx"], q["cy"] = q["cx"], q["cy"], 0, 0
        q["sx"] = q["sy"] = 4096 * size
        q["b"] |= np.uint32(LINEAR)
    if guard and side in ("left", "right"):
        require(size == 1 and int(q["m"][0]) == PLAIN, "a guarded side must be plain")
        near = (side == "right") != bool(flags & FLIP[0])
        cover(q, ("left" if near else "right",))
    if guard and side == "bottom":
        require(size == 1 and int(q["m"][0]) == PLAIN and not flags & FLIP[1], "expected a plain lower strip")
        cover(q, ("top",), units=16)
    return q


def beside(s, side, wide, child):
    """Flat layer s, that is one shade across, once more at its left or right."""
    q = s.copy()
    b = int(s["b"])
    require(b & SOLID and (b & MODE == 0 or b & (MODE | ALONGX) == 0x200), "a layer that changes across")
    q["cx"] = int(s["cx"]) + (int(s["u"]) if (side == "right") != bool(b & FLIP[0]) else -wide)
    q["u"] = wide
    one = np.array([q])
    require(child(one.ctypes.data), "a veil's tint")
    return one[0]


def window(row, side, poly):
    """Which texels of a drawn side lie in the polygon `sight` gave."""
    x, y, w, h = box(row, side)
    im = Image.new("1", (w, h))
    ImageDraw.Draw(im).polygon([(a - x, b - y) for a, b in poly], fill=1)
    return np.asarray(im)
