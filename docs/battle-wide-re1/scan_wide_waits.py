"""What waits past the 4:3 border, where only 16:9 sees it: a picture that stays
put there and never comes into the 4:3 picture meanwhile. See
scan_wide_parked.py, which lists them, and check_wide_picture.py, which asks for
a look at each that is still there on a finished disc.
"""

from collections import defaultdict
from functools import lru_cache
import ctypes as ct

import numpy as np

from wide_player import instances, tops

LONE = np.dtype([(k, "<i4") for k in "inst track bank inside left right x0 x1 y0 y1 wide".split()])
HOLDS, FULL, NEAR = 4, 500, 12  # cells of a drawing that lie in the 4:3 picture; GS units: what is a background, how near its parts are
LEAST, SEEN, STEP, LEAPS = 8, 6, 0.6, 2  # clocks; cells it shows; cells a clock a unit may move; a picture has to, to go


def streak_starts(rows, shift=0):
    """A thin layer sits at one side and then grows or moves towards
    the middle. Use its projected corners, so a moving highlight or a
    fade in the layer cannot reset the stationary interval."""
    first = 0
    for j in range(1, len(rows)):
        t, box = rows[j]
        prev, held = rows[j - 1]
        start, initial = rows[first]
        # The tip can slide down the rim before it shoots horizontally.
        # Do not accept vertical travel at speed or a spot changing size.
        if (t == prev + 1 and abs(box[0] - initial[0]) <= 5 and abs(box[1] - initial[1]) <= 5
                and abs(box[2] - held[2]) <= 3 and abs(box[2] - initial[2]) <= 36
                and abs((box[3] - box[2]) - (initial[3] - initial[2])) <= 5):
            continue
        if j - first >= 7 and t == prev + 1:
            x0, x1, y0, y1 = held
            # Some streaks have a transparent tip a few units within 4:3.
            if -426 < x1 and x0 < 426 and y0 < 112 and y1 > -112 and 0 < y1 - y0 < 85:
                if x1 <= shift - 304 and box[1] - x1 >= 32:
                    yield start, prev, "left", x0, x1
                elif x0 >= shift + 304 and x0 - box[0] >= 32:
                    yield start, prev, "right", x0, x1
        first = j


def streaks(b, lib):
    """A cut-in can show a waiting speed line even below the dialogue.
    At least two poses must change appreciably when it is removed."""
    c = b.c
    c.streak_seen.argtypes = [ct.c_void_p, ct.c_int, ct.c_int, ct.c_int]
    buf = np.empty((2048, 11), "<f4")
    for top in tops(lib, True):
        rows, frames = defaultdict(list), {}
        for t, frame, _ in b.play(lib, top):
            if not frames:
                view, _ = b.cells(frame)
                if view[0] != 1:
                    break
            frames[t] = frame
            size = c.shot_corners(*instances(frame), 1., buf.ctypes.data, len(buf))
            for r in buf[:size].tolist():
                inst, track = int(r[8]), int(r[9])
                x, y = r[0:8:2], r[1:8:2]
                rows[inst, frame[inst][5]["handle"], track].append((t, (min(x), max(x), min(y), max(y))))
        for (inst, _, track), series in rows.items():
            for first, last, side, left, right in streak_starts(series, float(view[1])):
                mid = (first + last) // 2
                visible = sorted(c.streak_seen(*instances(frames[t]), inst, track) for t in (first, mid, last))
                if visible[1] >= 6:
                    seq = frames[mid][inst][5]
                    x = round((max(-426, left) + min(426, right)) / 2)
                    yield ("streak", seq["bank"], seq["index"], b.script_track(seq, track), "", side,
                           *top[:2], mid, last - first + 1, visible[1], 0, x)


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


def apart(c, frame):
    rows = np.empty((2048, 8), "<f4")
    return c, rows[:c.apart_boxes(*instances(frame), rows.ctypes.data, len(rows))].copy()


def loose(layers, frame, bank, index, track):
    """Does all of the drawing that this picture is of lie past the 4:3 border?
    Its drawing is what touches it, and what touches that; no background."""
    c, rows = layers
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
    known = rows[got, 2]
    if (known >= HOLDS).any():
        return False
    if not (known < 0).any():
        return True
    inside = c.apart_inside(*instances(frame), rows.ctypes.data, got.ctypes.data, len(rows), HOLDS)
    if inside < 0:
        raise ValueError("wait probe used with a different pose")
    return not inside


def separate(layers, frames, bank, index, track, first, mid, last):
    """At least two out of three. Do not repaint the last if the first two agree."""
    def probe(k):
        return loose(layers(k), frames[k][1], bank, index, track)
    a, b = probe(first), probe(mid)
    return a if a == b else probe(last)


def repeats(frames, rows, lo, hi):
    """Two restarts of a short effect in place. A single held pose or a
    change of camera does not count. rows[k][6] is the part at that tick."""
    if hi - lo + 1 < 12:
        return False
    times = [frames[k][1][rows[k][6]][1] for k in range(lo, hi + 1)]
    return sum(t == 0 and prev > 0 for prev, t in zip(times, times[1:])) >= 2


def opening(c, frames, rows, path, track, buf):
    """An entry can wait in x while a scroll moves it in y, or blink
    at the same position on successive turns of an attached effect.
    Require a subsequent horizontal advance of the *unclipped* sprite.
    A repeated flash elsewhere in a shot is not an entry.
    """
    if not rows or len(rows) < 2 or min(rows) > 2:
        return
    first = min(rows)
    ref = frames[first][1][rows[first][6]][5]
    sign = 1 if rows[first][1] else -1
    side = "right" if sign == 1 else "left"

    def bounds(k):
        if k >= len(frames):
            return
        frame = frames[k][1]
        inst = next((i for i, q in enumerate(frame) if q[4] == path and q[5] is ref), None)
        if inst is None:
            return
        n = c.shot_corners(*instances(frame), 1., buf.ctypes.data, len(buf))
        for a in buf[:n]:
            if a[8] == inst and a[9] == track:
                x = a[:8:2] * sign
                return float(x.min()), float(x.max())

    def seen(k):
        return c.lone_seen(*instances(frames[k][1]), rows[k][6], track)

    def enters(held, steps):
        for k in steps:
            if (p := bounds(k)) and p[0] <= 310 and sum(held) - sum(p) >= 160:
                return True
        return False

    # The visible part may get smaller as it passes the top of the
    # screen. Follow the same horizontal edge, not the moving centroid.
    last = first
    a = rows[first]
    while last + 1 in rows and last - first < 30:
        b = rows[last + 1]
        if max(abs(a[i] - b[i]) for i in (2, 3)) > 2:
            break
        last += 1
    if last - first >= 7 and max(abs(a[i] - rows[last][i]) for i in (4, 5)) >= 6:
        mid = (first + last) // 2
        if (size := seen(mid)) >= 8:
            p, q = bounds(first), bounds(last)
            if (p and q and min(p[0], q[0]) >= 320 and max(abs(x - y) for x, y in zip(p, q)) <= 8
                    and enters(q, (last + dt for dt in (4, 8, 2)))):
                return first, last, side, size

    # Two separated exposures of the same phase, close to the edge,
    # before its mount moves into view. Check actual composited cells.
    period = ref["length"]
    if path and 2 <= period <= 12 and first + period in rows and last - first < period - 1:
        again = first + period
        if (a[2] > 3 and a[3] < 157 or a[2:6] != rows[again][2:6]
                or frames[first][1][a[6]][1] != frames[again][1][rows[again][6]][1]):
            return
        size = min(seen(first), seen(again))
        if size >= 6:
            p, q = bounds(first), bounds(again)
            if (p and q and p[0] >= 320 and max(abs(x - y) for x, y in zip(p, q)) <= 3
                    and enters(q, range(again + period, min(36, len(frames)), period))):
                return first, again, side, size


def travelling_tip(c, frames, rows, path, track, lo, hi, ends, seen, buf, stopped):
    """Distinguish a stopped projectile from smoke that merely overlaps it.

    The small clipped footprint of a turning missile can barely change as
    the missile moves. Check its unclipped corners in this instance. A tip
    left behind after a fast exit may overlap a much larger passing streak.
    """
    duration = frames[hi][0] - frames[lo][0] + 1
    mid = (lo + hi) // 2
    left, right, x0, x1, y0, y1, _ = rows[mid]
    if not (2 <= seen <= 60 and x1 - x0 <= 15 and y1 - y0 <= 14 and (x0 <= 3 or x1 >= 157)):
        return
    away = duration >= 36 and ends[0] == "goes" and ends[1] in ("cut", "pops", "goes")
    early = duration >= 10 and frames[lo][0] <= 2 and ends[1] in ("goes", "drifts")
    if not (away or early):
        return
    end = hi if away else lo
    sign = 1 if right > left else -1
    ref = frames[mid][1][rows[mid][6]][5]

    def extent(i):
        if 0 <= i < len(frames):
            frame = frames[i][1]
            inst = next((h for h, q in enumerate(frame)
                         if tuple(q[4]) == path and q[5]["handle"] == ref["handle"]), None)
            if inst is not None:
                n = c.shot_corners(*instances(frame), 1., buf.ctypes.data, len(buf))
                for row in buf[:n].tolist():
                    if row[8] == inst and row[9] == track:
                        x, y = row[:8:2], row[1:8:2]
                        return np.array([min(x), max(x), min(y), max(y)])

    here, held = extent(mid), extent(end)
    if here is None or held is None or np.abs(here - held).max() > (6 if away else 10):
        return
    if away:
        if ends[1] == "goes":
            # Occlusion or one dimmer cel can interrupt a long hold.
            # Do not include things that actually continue their flight.
            later = extent(hi + 8)
            if later is None or np.abs(later - held).max() > 8:
                return
        # Keep the two measurements separate. Carry the classification
        # across a short obscuration only if even the unseen corners
        # stayed in the same place throughout it.
        if stopped and 1 <= lo - stopped[-1] <= 24:
            for i in range(stopped[-1], lo + 1):
                corners = extent(i)
                if corners is None or np.abs(corners - here).max() > 8:
                    break
            else:
                stopped.append(hi)
                return "remnant"
        start, earlier = extent(lo), extent(lo - 1)
        if start is None or earlier is None or sign * (start[:2] - earlier[:2]).mean() < 8:
            return
    # A long wait against the ceiling of the frame can end by leaving
    # through the same side. The entry never gets as far as the centre.
    if early and duration >= 80 and y1 <= 4 and x1 - x0 <= 8:
        return "arrival"
    for dt in (4, 8, 2, 1):
        then = extent(lo - dt if away else hi + dt)
        if then is not None and sign * (here[:2] - then[:2]).mean() >= 80:
            if away:
                stopped.append(hi)
                return "remnant"
            return "arrival"


def after_cut(c, frames, key, found, buf):
    """Several pieces of one pose jump from the centre to a margin at
    once and stay visible there. Camera motion can interrupt a wait or
    slide it up and down. Check the jump on unclipped corners and test
    exposure again in the composite, not just a box near the border.
    """
    # Require three parts for a cut and twelve frames in the margin.
    # Allow one repeated camera clock in those twelve frames.
    span = 12
    starts = defaultdict(list)
    for (path, bank, index, track, ours), rows in found.items():
        if path or not ours or (bank, index) != key or len(rows) < span:
            continue
        for k, row in rows.items():
            last = k + span - 1
            if not k or k - 1 in rows or last not in rows:
                continue
            if frames[k][0] != frames[k - 1][0] + 1 or frames[last][0] < frames[k][0] + span - 2:
                continue
            sign = 1 if row[1] else -1
            if all(j in rows and (1 if rows[j][1] else -1) == sign for j in range(k, last + 1)):
                starts[k, sign].append((track, rows))

    def boxes(k):
        n = c.shot_corners(*instances(frames[k][1]), 1., buf.ctypes.data, len(buf))
        # Full-height backdrop strips exchange sides when the camera
        # turns. Their indices can stay the same across that change.
        return {int(r[9]): (min(r[:8:2]), max(r[:8:2])) for r in buf[:n]
                if int(r[8]) == 0 and np.ptp(r[1:8:2]) < 224}

    for (k, sign), pieces in starts.items():
        if len(pieces) < 3:
            continue
        last = k + span - 1
        old, new = boxes(k - 1), boxes(k)
        visible = []
        for track, rows in pieces:
            if track not in old or track not in new:
                continue
            a, b = old[track], new[track]
            # A centre in the middle 480 GS units moves at least
            # half the width of the original picture in one step.
            if abs(sum(a) / 2) > 240 or min(sign * x for x in b) < 300 or (sum(b) - sum(a)) * sign / 2 < 320:
                continue
            size = min(c.lone_seen(*instances(frames[j][1]), rows[j][6], track) for j in (k, last))
            if size >= 3:
                visible.append((size, track, rows[k]))
        if len(visible) >= 3:
            size, track, box = max(visible)
            yield ("carry", *key, track, *key, frames[k][0], frames[last][0],
                   "right" if sign > 0 else "left", sum(box[:2]), size, *box[2:6], "cut", "cut")


def waits(b, lib, own=False, every_end=False, least=SEEN, alone=None, shortest=LEAST, cycles=False, keep=None, tips=False, inspect=None):
    """(kind, bank, sequence, track, top bank, top, first clock, last, side, cells, seen, box, before, after) of
    each. own(bank, sequence, track): of those that only 16:9 shows, none but these; True: none. least: cells it shows, shortest: clocks, those under LEAST only of what stands quite still. alone(clocks, cells): only if its whole drawing is out there.
    keep((clocks, seen), box, before, after) exempts a wait from this last test. tips: check
    the motion of small objects in the margin. inspect(key, frames) gets
    each complete camera before per-track tests, including repeated clocks."""
    corners = np.empty((2048, 11), "<f4") if tips else None
    c, buf, showing = b.sc.c, np.zeros(256, LONE), np.zeros((2048, 2), "<i4")
    if alone and not c.apart_boxes.argtypes:
        p, i = ct.c_void_p, ct.c_int
        c.apart_boxes.argtypes = [p, i, p, i]
        c.apart_inside.argtypes = [p, i, p, p, i, i]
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
        if inspect:
            inspect(key, frames)
        if tips and key[0] == 2:
            yield from after_cut(c, frames, key, found, corners)

        # Several pieces of one projectile can share all three probes.
        # Only this camera owns the frames. Repeated clocks need not have
        # the same pose, so the key is the ordinal in the playback.
        @lru_cache(maxsize=128)
        def layers(k):
            return apart(c, frames[k][1])

        for (path, bank, index, track, ours), rows in found.items():
            stopped = []
            if tips and ours and key[0] == 2 and (entry := opening(c, frames, rows, path, track, corners)):
                lo, hi, side, size = entry
                box = rows[lo]
                yield ("arrival", bank, index, track, *key[:2], frames[lo][0], frames[hi][0],
                       side, sum(box[:2]), size, *box[2:6], "cut", "goes")
            for lo, hi, box in runs({k: v[:6] for k, v in rows.items()}, 0, shortest):
                if hi - lo + 1 < LEAST and np.ptp([rows[k][2:6] for k in range(lo, hi + 1)], 0).any():
                    continue
                mid = (lo + hi) // 2
                ends = [beside(rows, frames, every[path, bank, index, track], at, step) for at, step in ((lo, -1), (hi, 1))]
                loop = cycles and ours and path and repeats(frames, rows, lo, hi)
                if not loop and not every_end and not {"pops", "goes"} & set(ends):
                    continue
                seen = c.lone_seen(*instances(frames[mid][1]), rows[mid][6], track)
                clocks = frames[hi][0] - frames[lo][0] + 1
                motion = (tips and ours and seen >= least and
                          travelling_tip(c, frames, rows, path, track, lo, hi, ends, seen, corners, stopped))
                if seen >= least and not (not motion and alone and alone(clocks, seen) and
                        not (keep and keep((clocks, seen), box[2:], *ends)) and
                        not separate(layers, frames, bank, index, track, lo + 1, mid, hi - 1)):
                    yield (motion or ("loop" if loop else "picture" if ours else "common"), bank, index, track, *key[:2], frames[lo][0], frames[hi][0],
                           "right" if box[1] > box[0] else "left", int(box[:2].sum()), seen, *map(int, box[2:]), *ends)
