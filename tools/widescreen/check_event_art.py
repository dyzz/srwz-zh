"""Independent checks on the pictures and moving masks of VEFF2DX.

Read the *decoded output* for the actual texels and quad positions. The
placement plan supplies the addresses of the extra pictures, which may
have been split into rows, transposed or sampled at half resolution.
"""
from hashlib import sha256

import numpy as np

from widescreen import gallery_data as gallery


def mask_edges(effect):
    """Find a mask parked just outside 4:3, or returning there for one clock.

    An exit can take several clocks to reach the 16:9 edge. Movement through
    the margin is normal. A mask has its own shape, unlike a frame or bar.
    """
    previous, older = {}, {}
    for clock, quads in enumerate(effect.scene):
        now = {}
        for q in quads:
            if (q.kind != "mask" or q.y1 <= -112 or q.y0 >= 112 or q.x0 >= q.x1
                    or not any(q.rgb[3::4])):
                continue
            key = q.seg, q.key
            now[key] = q.x0 if q.x0 >= gallery.HALF else q.x1 if q.x1 <= -gallery.HALF else 0
        for key, x in previous.items():
            if not gallery.HALF <= abs(x) < 427:
                continue
            if now.get(key) == x:
                yield "hold", clock - 1, x
            elif abs(older.get(key, 427)) >= 427 and abs(now.get(key, 427)) >= 427:
                yield "flash", clock - 1, x
        older, previous = previous, now
    # An absent entry is also off screen. Flush an isolated last clock.
    for key, x in previous.items():
        if gallery.HALF <= abs(x) < 427 and abs(older.get(key, 427)) >= 427:
            yield "flash", len(effect.scene) - 1, x


def strip(effect, end, places, side, rows, need):
    """Read one side in drawing order. The outermost texel can be partial."""
    top, bottom = rows
    result = np.zeros((bottom - top, need, 4), np.uint8)
    covered = np.zeros(bottom - top, bool)
    for number, x, y, width, a, b, turned, shrink in places:
        if not top <= a < b <= bottom or covered[a - top:b - top].any():
            raise ValueError("overlapping or out-of-bounds event drawing rows")
        size = (b - a, width) if turned else (width, b - a)
        pixels = effect.image(end[:3] + bytes([number]), (x, y, *size))
        if turned:
            pixels = pixels.transpose(1, 0, 2)
        if pixels.shape != (b - a, width, 4) or not (width - 1) * shrink < need <= width * shrink:
            raise ValueError("wrong width or truncated event drawing")
        expanded = np.repeat(pixels, shrink, axis=1)
        result[a - top:b - top] = expanded[:, :need] if side else expanded[:, -need:]
        covered[a - top:b - top] = True
    if not covered.all():
        raise ValueError("unfilled rows in event drawing")
    return result


# The 4:3 texels stop here in the reviewed 16:9 drawing. Confirm the
# exact native rows and the three RGBA texels on *both* sides of each join.
# Coordinates refer to the picture before any transposition or splitting.
JOINS = {
    ("264-gravion", 1): ((206, 207, 208, 209, 210, 211), "04ff70842c6edb37afe3"),  # underside of the fist
    ("265-pilot-left", 0): ((97, 98, 99), "f753b12b9e2d48ab4ba0"),  # hair tips above the collar
    ("268-pilot-left", 0): ((201,), "f8808c3671e712e41590"),  # green shoulder
    ("298-gun-tail", 0): ((104,), "b7994cba6fac4bb0ee1d"),  # triangular highlight
    ("298-gun-body", 1): ((1,), "ab23dbaa6ca7d63c2e3d"),  # curved top of the housing
}


def seam(inner, outer, *, name=None, side=0, first=0):
    """Count exposed rows. With a drawing name, reject unreviewed ones.

    Columns are ordered from the join outwards on both sides.
    """
    edge = (inner[:, :3, 3] > 64).all(1)
    gap = edge & ~(outer[:, :3, 3] > 64).any(1)
    if name is not None and gap.any():
        rows = tuple(int(i) + first for i in np.flatnonzero(gap))
        pixels = inner[gap, :3].tobytes() + outer[gap, :3].tobytes()
        digest = sha256(pixels).hexdigest()[:20]
        if JOINS.get((name, side)) != (rows, digest):
            raise ValueError(f"{name}: unreviewed seam on side {side}, rows {rows}, pixels {digest}")
    return int(gap.sum())


FIELDS = ("effect", "drawing", "left", "right", "first_row", "end_row", "max_shrink",
          "changed_source", "max_colour_delta", "possible_gap_left", "possible_gap_right")


def cleared_colour(original, packed, end, uv, changed):
    """Only texels using the palette entry freed for transparency may move."""
    before, after = original.palette(end), packed.palette(end)
    freed = np.flatnonzero((before[:, 3] >= 32) & (after == 0).all(1))
    if len(freed) != 1 or (before != after).any(1).sum() != 1:
        return False
    u, v, w, h = uv
    indices = original.picture(end).index[v:v + h, u:u + w]
    return np.array_equal(indices == freed[0], changed)


def drawings(original, plan, packed):
    """Inspect the native picture and all the sides used in 16:9."""
    for n, title, picture, palette, uv in gallery.ART:
        if n != plan.number:
            continue
        key = picture, palette, uv
        name = f"{n}-{title}"
        widths, rows = plan.sides_needed(key)
        if not any(widths):
            continue
        if key not in plan.drawn:
            raise ValueError(f"{name}: missing event drawing")
        end = bytes((0x44, 0x80, palette, picture))
        a, b = original.image(end, uv), packed.image(end, uv)
        delta = np.abs(a.astype(np.int16) - b)
        changes = int(delta.any(2).sum())
        # make_clear may make a palette slot transparent by replacing its
        # rare colour with an almost identical one. Never lose an outline.
        if (delta[:, :, 3].any() or delta.max() > 1
                or (changes and not cleared_colour(original, packed, end, uv, delta.any(2)))):
            raise ValueError(f"{name}: original event picture changed ({changes} texels)")
        gaps, scale = [0, 0], 1
        for side, need in enumerate(widths):
            if not need:
                continue
            pieces = plan.drawn[key][side]
            pixels = strip(packed, end, pieces, side, rows, need)
            if not pixels[:, :, 3].any():
                raise ValueError(f"{name}: blank event drawing on side {side}")
            scale = max(scale, max(place[-1] for place in pieces))
            inner = b[slice(*rows)]
            inside, outside = (inner[:, ::-1], pixels) if side else (inner, pixels[:, ::-1])
            gaps[side] = seam(inside, outside, name=name, side=side, first=rows[0])
        yield (n, name, *widths, *rows, scale, changes, int(delta.max()), *gaps)
