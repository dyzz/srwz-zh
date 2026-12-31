"""Reachable poses when the dialogue keeps the camera on a single clock.

A wait depends on playback and the player's settings. The background of
a portrait is on a looping child. Cover a complete period at that camera,
without changing the camera itself or guessing the duration of speech.
"""


def held_frames(frame, child):
    """Each other clock of the named drawing at this parent position."""
    positions = [i for i, row in enumerate(frame)
                 if (row[-1]["bank"], row[-1]["index"]) == child]
    if len(positions) != 1:
        raise ValueError(f"expected one live drawing {child}, got {len(positions)}")
    index, = positions
    row = frame[index]
    if row[-1]["live"] or row[2] != 0:
        raise ValueError(f"{child} must be a direct child with no live descendants")
    for tick in range(row[-1]["length"]):
        if tick != row[1]:
            pose = frame.copy()
            pose[index] = (row[0], tick, *row[2:])
            yield pose


# (archive, SP member): {(camera, parent clock): independent child}.
# In both movies the foreground of this wedge changes while line one
# finishes. The normal two clocks before the cut see only poses 0 and 1.
DIALOGUE = {("TWP", n): {((2, 0), 17): (3, 15)} for n in (680, 689)}
