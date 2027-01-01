"""A drawing that 4:3 never shows and 16:9 does because it lies within the
frame of a picture that 4:3 does show: an emblem beside a figure on the sheet,
say. What is a picture of its own is for scan_wide_waits.py. Firm paint
only; what hangs together with paint that 4:3 shows is the same drawing and
goes on, as it should.
"""
from collections import defaultdict
import ctypes as ct

import numpy as np

from wide_player import instances, tops

ISLE = np.dtype([(k, "<i4") for k in "handle track art piece inside outside".split()] + [(k, "<f4") for k in "x y area".split()])
CLOCKS = 8    # that it shows at least
SIZE = 150    # square units of the screen


def strays(b, lib, number=lambda seq, track: track):
    """(bank, sequence, track, top bank, top, clock, clocks, side, square units, x, y) of each."""
    c, p, i = b.sc.c, ct.c_void_p, ct.c_int
    c.isles.argtypes = [p, i, p, i]
    buf, known, seen = np.zeros(8192, ISLE), set(), defaultdict(list)
    for key in tops(lib, b.place):
        for clock, frame, _ in b.play(lib, key):
            if clock % 2:
                continue
            seqs = {q[0]: q[5] for q in frame}
            for handle, track, art, piece, inside, outside, x, y, area in buf[:c.isles(*instances(frame), buf.ctypes.data, len(buf))].tolist():
                seq = seqs[handle]
                if seq["data"] is not lib.data or seq["bank"] <= 1:
                    continue
                name = (seq["bank"], seq["index"], number(seq, track)), key[:2]
                if inside:
                    known.add((name, art, piece))
                elif area >= SIZE:
                    seen[name, art, piece].append((area, clock, x, y))
    worst = {}
    for (name, art, piece), rows in seen.items():
        if (name, art, piece) not in known and len(rows) * 2 >= CLOCKS:
            area, clock, x, y = max(rows)
            worst[name] = max(worst.get(name, (0,)), (area, clock, len(rows) * 2, x, y))
    for (own, top), (area, clock, clocks, x, y) in worst.items():
        yield (*own, *top, clock, clocks, "right" if x > 0 else "left", round(area), round(x), round(y))
