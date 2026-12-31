"""Preserve the integer coordinates of a mounted actor or its ground mark.

The host sampler is suitable for geometry, but rounding to nearest at
each step can move a new absolute key by one scene unit. The EE divides
the two clock differences in binary32, then chops the product and sum
separately toward zero before converting the result to an integer.
"""

from struct import Struct

_FLOAT = Struct("<f")
_BITS = Struct("<I")
POSITION_SLIDES = 1 << 2


def _chop(value):
    """Binary32 toward zero, for finite sums and products of script values."""
    raw = _FLOAT.pack(value)
    nearest, = _FLOAT.unpack(raw)
    if abs(nearest) <= abs(value):
        return nearest
    bits, = _BITS.unpack(raw)
    return _FLOAT.unpack(_BITS.pack(bits - 1))[0]


def interpolate(start, end, elapsed, duration):
    fraction, = _FLOAT.unpack(_FLOAT.pack(elapsed / duration))
    return int(_chop(start + _chop(fraction * (end - start))))


def mounted_xy(samples, times, marks=None):
    """Correct XY between original keys, optionally only at inserted keys.

    Use the original endpoints even when a long ramp has many new keys.
    Leave the interval after the last key and every other channel alone.
    """
    for a, b in zip(times, times[1:]):
        if b <= a + 1 or not int(samples["b"][a]) & POSITION_SLIDES:
            continue
        if marks is not None and marks.isdisjoint(range(a + 1, b)):
            continue
        for name in ("x", "y"):
            values = samples[name]
            start, end = int(values[a]), int(values[b])
            if start == end:
                continue
            for t in range(a + 1, b):
                if marks is None or t in marks:
                    values[t] = interpolate(start, end, t - a, b - a)
