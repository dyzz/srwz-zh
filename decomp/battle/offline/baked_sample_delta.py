"""Resolve a regional sample alarm on independently replayed fields.

The sampling index includes the GS state byte. A change in that byte alone is
not visible in the final RGB image, but may affect later blending. Preserve
the alarm and both hashes, and classify only the field actually reproduced.
"""
from hashlib import sha256

import numpy as np


def regions(frame):
    if frame.shape not in ((112, 320, 4), (448, 640, 4)) or frame.dtype != np.uint8:
        raise ValueError("expected a gallery field or full-size RGBA frame")
    margin = frame.shape[1] // 8
    return frame[:, :margin], frame[:, margin:-margin], frame[:, -margin:]


def hashes(frame):
    return [sha256(band.tobytes()).hexdigest() for band in regions(frame)]


def compare(before, after):
    """Count display and internal changes separately in each band."""
    if before.shape != after.shape:
        raise ValueError("different resolutions")
    result = {}
    for name, a, b in zip(("left", "middle", "right"), regions(before), regions(after), strict=True):
        diff = a != b
        visible = diff[:, :, :3].any(axis=2)
        state = diff[:, :, 3]
        result[name] = dict(rgb=int(visible.sum()), state_only=int((state & ~visible).sum()),
                            rgba=int((visible | state).sum()))
    return result


def resolve(gallery_pair, full_pair, expected):
    """Require exact indexed samples before interpreting a digest difference.

    Check full resolution separately, including pixels skipped by gallery
    sampling. Context, dispatch, camera and clock matching belong to the caller.
    """
    if len(expected) != 2 or len(gallery_pair) != 2 or len(full_pair) != 2:
        raise ValueError("need a baseline and a candidate")
    for frame, large, saved in zip(gallery_pair, full_pair, expected, strict=True):
        if frame.shape != (112, 320, 4) or large.shape != (448, 640, 4):
            raise ValueError("need both gallery and full-size frames")
        if hashes(frame) != list(saved):
            raise ValueError("replayed gallery hashes differ from the index")
    sampled, full = compare(*gallery_pair), compare(*full_pair)
    verdict = {}
    for name, part in sampled.items():
        if part["rgb"] or full[name]["rgb"]:
            verdict[name] = "visible"
        elif part["state_only"] or full[name]["state_only"]:
            verdict[name] = "state_only"
        else:
            verdict[name] = "identical"
    return dict(sampled=sampled, full=full, verdict=verdict)
