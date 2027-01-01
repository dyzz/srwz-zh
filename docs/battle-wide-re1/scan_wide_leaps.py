"""What 16:9 sees beside the 4:3 picture for a clock or more just before it
leaps in, or just after it has leapt out: a thing put down where 4:3 does not
look. scan_wide_waits.py asks how long a thing stays; this asks how it goes, so
that one clock is enough. A thing that flies past has steps of about one
length; one that waited has a step far longer than those next to it.
"""
from collections import defaultdict
import ctypes as ct
import math

import numpy as np

from scan_wide_stumps import PLACE
from scan_wide_waits import LONE, apart, loose
from wide_player import instances, tops

FAR, MORE, LARGER = 160, 2.5, 1.4  # units of 853 across that a leap has at least; times the steps beside it; or it changes size by so much
BLINK = 3    # clocks that it may be gone between two places
CELLS = 3    # it shows at least
CALM = 12    # units a clock beside the leap: faster is a flight that starts over
HOPS = 4     # leaps of one picture in a shot, and it is a spark that does nothing else
RUN = 24     # clocks, longer ones are for scan_wide_waits


def leaps(b, lib, own=False, number=lambda seq, track: track):
    """(bank, sequence, track, top bank, top, clock next to the leap, clocks it shows, side, cells, x, units of the
    leap, of the step beside it) of each. own(bank, sequence, track): as waits(). number(seq, track): the disc's
    track that one is made from: a thing moved aside for some clocks goes over to a copy and back."""
    c, p, i = b.sc.c, ct.c_void_p, ct.c_int
    c.shot_corners.argtypes = [p, i, ct.c_float, p, i]
    c.lone_pictures.argtypes, c.lone_seen.argtypes = [p, i, i, p, i], [p, i, i, i]
    c.apart_boxes.argtypes, c.apart_inside.argtypes = [p, i, p, i], [p, i, p, p, i, i]
    c.firm_places.argtypes = [p, i, p, i]
    firm = np.zeros(4096, PLACE)
    corners, lone = np.empty((4096, 11), "<f4"), np.zeros(1024, LONE)
    for key in tops(lib, b.place):
        frames, where, shows = [], defaultdict(lambda: defaultdict(list)), defaultdict(dict)
        for k, (clock, frame, _) in enumerate(b.play(lib, key)):
            frames.append((clock, frame))
            at = instances(frame)
            found = {(q[0], q[1]): q for q in lone[:c.lone_pictures(*at, CELLS, lone.ctypes.data, len(lone))].tolist()}
            n = c.shot_corners(*at, 1., corners.ctypes.data, len(corners))
            if max(n, len(found)) >= len(lone) and (n >= len(corners) or len(found) >= len(lone)):
                raise ValueError("more pictures than asked for")
            for q in corners[:n].tolist():
                i, track = int(q[8]), int(q[9])
                s = frame[i][5]
                if s["bank"] <= 1 or s["data"] is not lib.data:
                    continue
                name = tuple(frame[i][4]), s["bank"], s["index"], number(s, track)
                x, y = q[0:8:2], q[1:8:2]
                box = sum(x) / 4, sum(y) / 4, max(math.dist(q[0:2], q[6:8]), math.dist(q[2:4], q[4:6]), 1)
                where[name][k].append(box)
                q = found.get((i, track))
                if q and not (own and q[10] and (own is True or not own(s["bank"], s["index"], track))):
                    if k not in shows[name] or sum(q[4:6]) > sum(shows[name][k][0][4:6]):
                        shows[name][k] = q, box
        layers = {}
        for name, seen in shows.items():
            _, bank, index, track = name
            at, found = where[name], []

            def step(box, k):
                """To the nearest of what is made from it there."""
                near = min(at[k], key=lambda o: math.dist(box[:2], o[:2]), default=None) if k in at else None
                return (None, None) if near is None else (math.dist(box[:2], near[:2]), near)

            for k, (q, box) in seen.items():
                best = None
                for way in (1, -1):
                    after = next((k + way * d for d in range(1, BLINK + 2) if k + way * d in at), None)
                    if after is None:
                        continue
                    far, there = step(box, after)
                    beside = step(box, k - way)[0]
                    if beside is None:
                        beside = step(there, after + way)[0]
                    size = max(there[2] / box[2], box[2] / there[2])
                    if far >= FAR and (beside is None or far >= MORE * beside) or size >= LARGER and far >= 20 and (beside is None or beside < 2):
                        if best is None or far > best[0]:
                            best = far, beside, way
                if best is None:
                    continue
                far, beside, way = best
                if beside is not None and beside > CALM:
                    continue
                run = 1
                while k - way * run in seen and run <= RUN:
                    run += 1
                frame = frames[k][1]
                if run > RUN or (cells := c.lone_seen(*instances(frame), q[0], q[1])) < CELLS:
                    continue
                rows = firm[:c.firm_places(*instances(frame), firm.ctypes.data, len(firm))]
                if not ((rows["handle"] == frame[q[0]][0]) & (rows["track"] == q[1])).any():
                    continue  # smoke, or light
                if k not in layers:
                    layers[k] = apart(c, frame)
                if loose(layers[k], frame, bank, index, q[1]):
                    found.append((bank, index, track, *key[:2], frames[k][0], run, "right" if q[5] > q[4] else "left", cells,
                           round(((q[6] + q[7]) / 160 - 1) * 1280 / 3), round(far), -1 if beside is None else round(beside)))
            if len(found) < HOPS:
                yield from found
