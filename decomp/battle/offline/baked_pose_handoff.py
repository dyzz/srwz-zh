"""Separate queued picture draws from a recycled actor node at a camera cut.

draw_node queues pointers. tick_part can free and rebuild the children of
the next shot before the renderer consumes those pointers. Compare the
poses recorded after child_pose with the node found at sprite emission.
An unmatched original-aperture sample stays unresolved unless all checks
below hold. This classification never removes anything from the display.
"""
from collections import defaultdict


def _require(test, message):
    if not test:
        raise ValueError(message)


def _read(lines):
    sizes = {"pose": 10, "draw": 8, "child": 8, "parent": 10}
    records = {k: [] for k in sizes}
    for raw in lines:
        key, *values = raw.split(",")
        _require(key in sizes and len(values) == sizes[key], "unexpected packet")
        records[key].append(tuple(map(int, values)))
    return records


def _unique(rows):
    _require(len(rows) == 1, "missing or ambiguous owner")
    return rows[0]


def picture_handoff(wide, plain, *, clock, following, before, after, actor):
    """Identify an edge picture queued by the earlier camera.

    wide and plain are the captured packet logs on the same field.
    before and after map track indices to (file offset, kind, parent).
    actor describes the one-sided, measured actor. Return both identities,
    including the old ancestry, so the observation remains auditable.
    """
    group, scene, beat = clock
    _require(group == following[0] and following[1] != scene and following[2] == 0,
             "not a consecutive camera change")
    a, b = _read(wide), _read(plain)
    _require(a["pose"] == b["pose"] and a["child"] == b["child"],
             "apertures observed different poses")
    _require(not b["draw"] and not b["parent"], "original drew this owner")
    _require(actor.kind in (128, 129) and actor.mode == 3 and actor.parts == 1
             and actor.pixels.edges > 0 and not actor.pixels.middle,
             "not one measured margin primitive")
    packet, sprite, bank, transform, start, stop, root, tag = _unique(a["draw"])
    _require(packet > 0 and start < stop and bank == 8 and root == actor.node
             and tag == actor.tag and sprite == root + 400 and transform == root + 32,
             "not a direct scene-picture draw")
    _require(a["parent"] and a["parent"][0][0] == root
             and a["parent"][0][2:4] == (tag, actor.kind), "unverified recycled header")
    _require(not any(t[0] == root or t[1] == tag for t in a["child"]),
             "an actor actually ticked here")
    incoming = _unique([i for i, t in after.items() if t[:2] == (tag, actor.kind)])
    _require(all(t[0] != tag for t in before.values()), "shared actor header")

    poses = defaultdict(list)
    for p in a["pose"]:
        poses[p[0]].append(p)
    chain = []
    node, expected = root, None
    while True:
        _require(len(chain) < 48 and node not in {t[0] for t in chain}, "invalid parent chain")
        pose = _unique(poses[node])
        addr, offset, kind, parent, image_bank = pose[:5]
        _require(pose[8:] == (scene, beat) and kind < 128 and image_bank == bank,
                 "not a camera picture pose")
        track = _unique([i for i, t in before.items() if i > 0 and t[:2] == (offset, kind)])
        _require(expected in (None, track) and not any(t[0] == node for t in a["child"]),
                 "actor or inconsistent parent")
        chain.append((addr, offset, kind, track))
        expected = before[track][2]
        _require(0 <= expected < track, "invalid camera hierarchy")
        if not expected:
            _require(parent != node and parent not in poses, "unexpected root owner")
            break
        node = parent
    return {"scene": scene, "beat": beat, "path": chain, "packet": packet, "bank": bank,
            "incoming_scene": following[1], "incoming_track": incoming, "incoming_tag": tag}
