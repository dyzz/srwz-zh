"""A whole machine that stands by past the 4:3 border while the picture is about
something else: 4:3 shows at most a corner of it for a good while, 16:9 much
more, and at another clock of the shot it is in the middle of the picture.
scan_wide_waits.py asks for pictures of which 4:3 shows nothing at all.
"""
from collections import defaultdict
import ctypes as ct

import numpy as np

from scan_wide_stumps import PLACE
from wide_player import instances, tops

CLOCKS = 30      # that it stands by at least
CORNER = 0.12    # of what 16:9 shows of it, in 4:3 meanwhile
SIZE = 1500      # square units of the screen
PARTS = 8        # pictures it is made of
SLOW = 2.5       # units a clock that it moves at most


def idles(b, lib):
    """(bank, sequence, top bank, top, clock, clocks, side, square units, x) of each."""
    c, p, i = b.sc.c, ct.c_void_p, ct.c_int
    c.firm_places.argtypes = [p, i, p, i]
    buf, worst = np.zeros(4096, PLACE), {}
    for key in tops(lib, b.place):
        shows, names = defaultdict(list), {}
        for clock, frame, _ in b.play(lib, key):
            if clock % 2:
                continue
            seqs = {q[0]: q[5] for q in frame}
            rows = buf[:c.firm_places(*instances(frame), buf.ctypes.data, len(buf))].copy()
            size = (rows["x1"] - rows["x0"]) * (rows["y1"] - rows["y0"]) / np.maximum(rows["paint"], 1)
            for handle in np.unique(rows["handle"]).tolist():
                seq, of = seqs[handle], rows["handle"] == handle
                if seq["data"] is not lib.data or seq["bank"] not in (3, 4) or of.sum() < PARTS:
                    continue
                names[handle] = seq["bank"], seq["index"]
                count = [np.array([int(v).bit_count() for v in rows[name][of]]) @ size[of] for name in ("inside", "outside")]
                shows[handle].append((clock, *count, float(np.median((rows["x0"] + rows["x1"])[of]) / 2)))
        for handle, seen in shows.items():
            if max(q[1] for q in seen) < 4 * SIZE or not any(q[1] > 3 * q[2] for q in seen):
                continue
            run = []
            for q in [*seen, (1 << 30, 1, 0, 0)]:
                idle = q[2] >= SIZE and q[1] <= CORNER * (q[1] + q[2])
                if run and (not idle or q[0] - run[-1][0] > 4 or abs(q[3] - run[-1][3]) > SLOW * (q[0] - run[-1][0])):
                    held = run[-1][0] - run[0][0] + 2
                    clock, _, area, x = max(run, key=lambda r: r[2])
                    name = names[handle], "right" if x > 0 else "left"
                    if held >= CLOCKS and (name not in worst or held > worst[name][3]):
                        worst[name] = (*key[:2], clock, held, round(area), round(x))
                    run = []
                if idle:
                    run.append(q)
    for (own, side), (bank, top, clock, held, area, x) in worst.items():
        yield (*own, bank, top, clock, held, side, area, x)

