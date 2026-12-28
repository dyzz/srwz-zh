"""What waits past the 4:3 border, where only 16:9 sees it: a picture that stays
put there and never comes into the 4:3 picture meanwhile. See
scan_wide_parked.py, which lists them, and check_wide_picture.py, which asks for
a look at each that is still there on a finished disc.
"""

from collections import defaultdict
import ctypes as ct

import numpy as np

from wide_player import instances, tops

LONE = np.dtype([(k, "<i4") for k in "inst track bank inside left right x0 x1 y0 y1 wide".split()])
HOLDS, FULL, NEAR = 4, 500, 12  # cells of a drawing that lie in the 4:3 picture; GS units: what is a background, how near its parts are
LEAST, SEEN, STEP, LEAPS = 8, 6, 0.6, 2  # clocks; cells it shows; cells a clock a unit may move; a picture has to, to go


def runs(rows, step=STEP, shortest=LEAST):
    """[(first index, last, its box)] of {index: (left, right, x0, x1, y0, y1)}
    where it moves no faster than that on the whole."""
    keys, out = sorted(rows), []
    for part in np.split(keys, np.flatnonzero(np.diff(keys) > 1) + 1) if keys else ():
        a = 0
        box = np.array([rows[k] for k in part])
        mid = (box[:, 2:4].sum(1) + box[:, 4:6].sum(1) * 1j) / 2
        still = np.append(np.abs(np.diff(mid)) <= 3, False)
        while a < len(part):  # as long as it goes no faster on the whole
            b = a
            while b + 1 < len(part) and still[b] and abs(mid[b + 1] - mid[a]) <= max(4 if step else 3, step * (b + 1 - a)):
                b += 1
            if b - a + 1 >= shortest:
                out.append((int(part[a]), int(part[b]), box[(a + b) // 2]))
            a = b + 1
    return out


def beside(rows, frames, own, at, step):
    """What a picture does past the end `at` of its run."""
    k = at + step
    if not 0 <= k < len(frames):
        return "cut"
    here, there = ({(q[4], q[3], q[5]["bank"], q[5]["index"]) for q in frames[i][1]} for i in (at, k))
    if len(here & there) * 2 < len(here | there) or abs(frames[k][0] - frames[at][0]) > 4:
        return "cut"
    if k in rows:  # its box: did it go on at its own slow pace?
        a, b = (np.array(rows[i][2:6], float).reshape(2, 2).mean(1) for i in (at, k))
        return "goes" if np.abs(a - b).max() >= LEAPS else "drifts"
    if k in own:
        return "goes"
    sizes = [sum(rows[i][:2]) for i in range(at, at - 6 * step, -step) if i in rows]
    return "pops" if sizes[0] * 2 > max(sizes) else "fades"


def loose(c, frame, bank, index, track):
    """Does all of the drawing that this picture is of lie past the 4:3 border?
    Its drawing is what touches it, and what touches that; no background."""
    rows = np.zeros((2048, 8), "<f4")
    rows = rows[:c.all_apart(*instances(frame), rows.ctypes.data, len(rows))]
    x0, x1, y0, y1 = rows[:, 4:8].T
    small = x1 - x0 < FULL
    todo = [k for k, q in enumerate(rows) if int(q[1]) == track and (s := frame[int(q[0])][5])["bank"] == bank and s["index"] == index]
    got = np.zeros(len(rows), bool)
    got[todo] = True
    while todo:
        k = todo.pop()
        new = small & ~got & (x0 - NEAR < x1[k]) & (x0[k] - NEAR < x1) & (y0 - NEAR < y1[k]) & (y0[k] - NEAR < y1)
        got |= new
        todo += np.flatnonzero(new).tolist()
    return not (rows[got, 2] >= HOLDS).any()


def waits(b, lib, own=False, every_end=False, least=SEEN, alone=None, shortest=LEAST):
    """(kind, bank, sequence, track, top bank, top, first clock, last, side, cells, seen, box, before, after) of
    each. own(bank, sequence, track): of those that only 16:9 shows, none but these; True: none. least: cells it shows, shortest: clocks, those under LEAST only of what stands quite still. alone(clocks, cells): only if its whole drawing is out there."""
    c, buf, showing = b.sc.c, np.zeros(256, LONE), np.zeros((2048, 2), "<i4")
    if alone and not c.all_apart.argtypes:
        c.all_apart.argtypes = [ct.c_void_p, ct.c_int, ct.c_void_p, ct.c_int]
    if not c.lone_pictures.argtypes:
        p, i = ct.c_void_p, ct.c_int
        c.lone_pictures.argtypes, c.all_shown.argtypes, c.lone_seen.argtypes = [p, i, i, p, i], [p, i, p, i], [p, i, i, i]
    for key in tops(lib, b.place):
        found, frames, every = defaultdict(dict), [], defaultdict(set)
        for k, (clock, frame, _) in enumerate(b.play(lib, key)):
            frames.append((clock, frame))
            at = instances(frame)
            for h, t in showing[:c.all_shown(*at, showing.ctypes.data, len(showing))].tolist():
                every[tuple(frame[h][4]), frame[h][5]["bank"], frame[h][5]["index"], t].add(k)
            for q in buf[:c.lone_pictures(*at, least, buf.ctypes.data, len(buf))].tolist():
                s = frame[q[0]][5]
                if s["bank"] > 1 and not (own and q[10] and (own is True or not own(s["bank"], s["index"], q[1]))):
                    found[tuple(frame[q[0]][4]), s["bank"], s["index"], q[1], s["data"] is lib.data][k] = (*q[4:10], q[0])
        for (path, bank, index, track, ours), rows in found.items():
            for lo, hi, box in runs({k: v[:6] for k, v in rows.items()}, 0, shortest):
                if hi - lo + 1 < LEAST and np.ptp([rows[k][2:6] for k in range(lo, hi + 1)], 0).any():
                    continue
                mid = (lo + hi) // 2
                ends = [beside(rows, frames, every[path, bank, index, track], at, step) for at, step in ((lo, -1), (hi, 1))]
                if not every_end and not {"pops", "goes"} & set(ends):
                    continue
                seen = c.lone_seen(*instances(frames[mid][1]), rows[mid][6], track)
                clocks = frames[hi][0] - frames[lo][0] + 1
                if seen >= least and not (alone and alone(clocks, seen) and sum(
                        loose(c, frames[k][1], bank, index, track) for k in (lo + 1, mid, hi - 1)) < 2):
                    yield ("picture" if ours else "common", bank, index, track, *key[:2], frames[lo][0], frames[hi][0],
                           "right" if box[1] > box[0] else "left", int(box[:2].sum()), seen, *map(int, box[2:]), *ends)
