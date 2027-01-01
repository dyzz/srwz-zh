"""A limb, a chain or a hull that leaves the 4:3 picture and, in 16:9, just ends
a little further on. Its last piece can be drawn whole, as the plates of an arm
are: no end of a texture tells it, and no upright cut. What tells it is that
4:3 does not show that end of that picture, or for a blink where 16:9 has it again and
again, and that nothing goes on from there to the border of the screen.

let_go: the disc has something at that end, a hand that holds the chain, and the
16:9 picture has not: that was pushed out of it, and what it held stayed.
"""
from collections import defaultdict
import ctypes as ct

import numpy as np

from wide_player import instances, tops

PLACE = np.dtype([(k, "<i4") for k in "handle track covered paint".split()] + [(k, "<u8") for k in ("inside", "outside")]
                 + [(k, "<f4") for k in "x0 x1 y0 y1".split()] + [("art", "<i4"), ("thick", "<f4"), ("top", "<f4", 2), ("long", "<f4"), ("goes", "<i4", 2), ("tip", "<f4", 2), ("pad", "<i4")])
EDGE, LINE, TOP, LOW = 1280 / 3, 320, -112, 72  # GS units from the middle: the borders of 16:9 and 4:3, the top, the message window
SHORT = 8       # of the border that it stops, or more
NEAR = 10       # units between two that belong together
LONG = 300      # a limb's length, to be looked at by itself
FULL, LIMB = 560, 60  # as wide: a background, if it is no thinner than that
CLOCKS = 2      # that the end shows at least
PART = 0.1      # of its paint, that 4:3 never shows, unless it is a feeler: a chain right across the picture ends with less
SIZE = 90       # square units of that
BLINK = 4       # times as often in the margins as inside 4:3: nobody has seen it there


def bits(mask):
    return np.unpackbits(np.array([mask], "<u8").view("u1"), bitorder="little").astype(int)


def joined(rows, k, small):
    """Those that a picture is one drawing with: touching it, and touching these."""
    got, todo = {k}, [k]
    while todo:
        a = rows[todo.pop()]
        near = np.flatnonzero(small & (rows["x0"] - NEAR < a["x1"]) & (a["x0"] - NEAR < rows["x1"])
                              & (rows["y0"] - NEAR < a["y1"]) & (a["y0"] - NEAR < rows["y1"]))
        todo += (new := set(near.tolist()) - got)
        got |= new
    return sorted(got)


def stumps(b, lib, number=lambda seq, track: track):
    """(bank, sequence, track, top bank, top, clock, clocks, side, units it goes past 4:3, x, y of its end) of each.
    number(seq, track): the disc's track it is from."""
    c, p, i = b.sc.c, ct.c_void_p, ct.c_int
    c.firm_places.argtypes = [p, i, p, i]
    buf, known, ends = np.zeros(4096, PLACE), defaultdict(lambda: np.zeros(64, int)), defaultdict(list)
    for key in tops(lib, b.place):
        for clock, frame, _ in b.play(lib, key):
            if clock % 2:
                continue
            rows = buf[:c.firm_places(*instances(frame), buf.ctypes.data, len(buf))]
            if not len(rows):
                continue
            seqs = {q[0]: q[5] for q in frame}
            small = (rows["x1"] - rows["x0"] < FULL) | (rows["thick"] < LIMB)
            for k, r in enumerate(rows.tolist()):
                handle, track, covered, paint, inside, outside, x0, x1, y0, y1, art, thick, high, length, goes, tip, _ = r
                seq = seqs[handle]
                if seq["data"] is not lib.data or seq["bank"] <= 1:
                    continue
                name = seq["bank"], seq["index"], number(seq, track)
                if inside:
                    known[name, art] += bits(inside)
                if not outside or not small[k] or covered * 2 > outside.bit_count():
                    continue
                for side, far in (("left", -x0), ("right", x1)):
                    if not LINE + 12 < far < EDGE - SHORT or y0 > LOW - 8:
                        continue
                    group = rows[joined(rows, k, small)]
                    # It goes on past the border, the top or the window.
                    sign = 1 if side == "right" else -1
                    reach = group["x1"].max() if sign > 0 else -group["x0"].min()
                    beyond = group[(group["x1"] if sign > 0 else -group["x0"]) > LINE]
                    if thick < LIMB and length > LONG:  # a feeler among others: what matters is what its own end meets
                        if not goes[int(side == "right")] and TOP + 2 < tip[int(side == "right")] and high[int(side == "right")] < LOW - 8:
                            ends[name, side].append((clock, key[:2], art, outside, 0, length * thick, far, (y0 + y1) / 2))
                        continue
                    if reach >= EDGE - SHORT or beyond["top"][:, int(side == "right")].min() < TOP + 8 or reach > far + 4:
                        continue
                    if (-group["x1"].max() if side == "left" else group["x0"].min()) > LINE - 12:
                        continue  # all of it out there: scan_wide_waits.py
                    ends[name, side].append((clock, key[:2], art, outside, paint, (x1 - x0) * (y1 - y0), far, (y0 + y1) / 2))
    for (name, side), seen in ends.items():
        bad, often = [], defaultdict(lambda: np.zeros(64, int))
        for _, _, art, outside, *_ in seen:
            often[art] += bits(outside)
        for clock, top, art, outside, paint, area, far, y in seen:
            new = int((bits(outside) & (known[name, art] * BLINK <= often[art])).sum())
            if new >= PART * paint and area * new / 64 >= SIZE:
                bad.append((area * new / 64, clock, top, far, y))
        if len(bad) * 2 >= CLOCKS:
            size, clock, top, far, y = max(bad)
            yield (*name, *top, clock, len(bad) * 2, side, round(size), round(far if side == "right" else -far), round(y))


HELD = 6        # clocks that it hangs loose at least
SAME = 12       # units that its end may be from where the disc has it


def margin_ends(b, lib, number, only):
    """{(sequence, track, side): {(top, clock): (whether another takes it up, x, y)}} of the outermost end of each in `only`."""
    c, p, i = b.sc.c, ct.c_void_p, ct.c_int
    c.firm_places.argtypes = [p, i, p, i]
    buf = np.zeros(4096, PLACE)
    out = defaultdict(dict)
    for key in tops(lib, b.place):
        for clock, frame, _ in b.play(lib, key):
            if clock % 2:
                continue
            rows = buf[:c.firm_places(*instances(frame), buf.ctypes.data, len(buf))]
            seqs = {q[0]: q[5] for q in frame}
            for r in rows.tolist():
                seq = seqs[r[0]]
                name = seq["bank"], seq["index"]
                if seq["data"] is not lib.data or name not in only or r[13] < LIMB or r[11] > LIMB or r[2] * 2 > r[5].bit_count() > 0:
                    continue
                for side, far in enumerate((-r[6], r[7])):
                    if LINE < far:
                        at = out[name, number(seq, r[1]), side]
                        if (key[:2], clock) not in at or at[key[:2], clock][1] < far:
                            at[key[:2], clock] = bool(r[14][side]), far, (r[8] + r[9]) / 2
    return out


def let_go(b, lib, disc, only, number):
    """The same of each, from what the finished file and the disc's own have at the same clocks.
    disc(): the disc's library, which takes the place of the other."""
    ours = margin_ends(b, lib, number, only)
    ends = {k: {at: q for at, q in seen.items() if not q[0] and LINE + 12 < q[1] < EDGE - SHORT and TOP + 8 < q[2] < LOW - 8} for k, seen in ours.items()}
    if not any(ends.values()):
        return
    theirs = margin_ends(b, disc(), lambda seq, track: track, only)
    for (name, track, side), seen in ends.items():
        was = theirs.get((name, track, side), {})
        bad = [(q[1], *at, q[2]) for at, q in seen.items() if at in was and was[at][0] and abs(was[at][1] - q[1]) < SAME]
        if len(bad) * 2 >= HELD:
            far, top, clock, y = bad[len(bad) // 2]
            yield *name, track, *top, clock, len(bad) * 2, "right" if side else "left", round(EDGE - far), round(far if side else -far), round(y)
