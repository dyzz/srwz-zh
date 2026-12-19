"""Return exact sequence starts in SP TWP, in EE addresses."""

import struct

from replay import BASE


def sequences(b):
    start = struct.unpack_from("<I", b, 4)[0]
    for j in range(start, 256, 4):
        base = (j + 16) & ~15
        if struct.unpack_from("<I", b, j)[0] + base == len(b):
            break
    else:
        raise ValueError("no TWP end")
    p = base + struct.unpack_from("<I", b, start + 4)[0]
    _, m, c, s = b[p : p + 4]
    q = p + 4 + 4 * m + 4 + ((2 * s + 3) & ~3)
    seq = q + (c + 1) * 4
    offsets = struct.unpack_from(f"<{c + 1}I", b, q)
    if offsets[0] or sorted(offsets) != list(offsets) or seq + offsets[-1] * 4 > len(b):
        raise ValueError("bad sequence table")
    return {BASE + seq + 4 * a: i for i, a in enumerate(offsets[:-1])}
