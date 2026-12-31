"""Read complete lists of scene pictures queued before a camera change.

At draw time more than one former picture can live under the same newly
allocated actor. Check the two hierarchies separately. Any missing packet,
live actor or unproven owner leaves the field unresolved.
"""
from collections import defaultdict

import baked_pose_handoff as single
from baked_pose_handoff import _read, _require, _unique


def _packets(lines):
    result = []
    for line in lines:
        if line.startswith("draw,"):
            result.append([])
        if line.startswith("parent,"):
            _require(result, "parent before first draw")
            result[-1].append(tuple(map(int, line.split(",")[1:])))
    return result


def _path(node, scene, beat, bank, before, poses, children):
    path = []
    expect = None
    while True:
        _require(len(path) < 48 and node not in {r[0] for r in path}, "cyclic pose ancestry")
        pose = _unique(poses[node])
        addr, tag, kind, parent, page = pose[:5]
        _require(pose[8:] == (scene, beat) and page == bank and 0 <= kind < 128,
                 "unproven camera picture")
        # Packed scripts can share a track's bytecode. A child's proven
        # parent index identifies the right allocation. An ambiguous leaf
        # has no such proof and stays unresolved.
        index = _unique([i for i, t in before.items() if i > 0 and t[:2] == (tag, kind)
                         and expect in (None, i)])
        _require(expect in (None, index) and node not in children, "changed hierarchy or live actor")
        path.append((addr, tag, kind, index))
        expect = before[index][2]
        _require(0 <= expect < index, "invalid source parent")
        if not expect:
            _require(parent != node and parent not in poses, "unexpected camera root")
            return path
        node = parent


def picture_handoff(wide, plain, *, clock, following, before, after, actor):
    """Identify the exact queued image path for every measured packet."""
    wide, plain = list(wide), list(plain)
    a, b = _read(wide), _read(plain)
    headers = [t[:2] for k, t in before.items() if k > 0]
    if (actor.parts == 1 and len(a["draw"]) == 1 and a["draw"][0][1] == actor.node + 400
            and len(set(headers)) == len(headers)):
        return single.picture_handoff(wide, plain, clock=clock, following=following,
                                      before=before, after=after, actor=actor)
    group, scene, beat = clock
    _require(group == following[0] and scene != following[1] and following[2] == 0,
             "no camera change on following field")
    _require(a["pose"] == b["pose"] and a["child"] == b["child"] and not b["draw"]
             and not b["parent"], "unmatched pose, child or original draw")
    _require(actor.kind in (128, 129) and actor.mode == 3 and actor.pixels.edges > 0
             and actor.pixels.middle == 0 and len(a["draw"]) == actor.parts and actor.parts > 0,
             "incomplete margin packet list")
    incoming = _unique([i for i, t in after.items() if i > 0 and t[:2] == (actor.tag, actor.kind)])
    _require(not any(t[0] == actor.tag for t in before.values()), "shared actor header")
    _require(not any(p[0] == actor.node or p[1] == actor.tag for p in a["child"]), "actor did tick")
    poses = defaultdict(list)
    for pose in a["pose"]:
        poses[pose[0]].append(pose)
    live = {p[0] for p in a["child"]}
    proof = []
    last_packet, last_limit, header = 0, 0, None
    for draw, parents in zip(a["draw"], _packets(wide), strict=True):
        packet, sprite, bank, transform, start, stop, root, tag = draw
        node = sprite - 400
        _require((root, tag) == (actor.node, actor.tag) and bank == 8 and transform == node + 32
                 and packet > last_packet and last_limit <= start < stop, "packet order, type or transform")
        _require(parents and len(parents) < 48 and parents[0][0] == node
                 and len(set(p[0] for p in parents)) == len(parents), "invalid current hierarchy")
        _require(all(left[1] == right[0] for left, right in zip(parents, parents[1:])),
                 "broken recent parent link")
        pos = _unique([i for i, p in enumerate(parents) if p[0] == root])
        at = parents[pos]
        _require(at[2:4] == (tag, actor.kind) and header in (None, at), "conflicting owner")
        # A new header can be a child, including an unposed ground track.
        # Validate it against the actual incoming script before walking the
        # unrelated, earlier pose hierarchy responsible for this packet.
        expected = incoming
        for p in reversed(parents[:pos]):
            _require(p[0] not in live and (0 <= p[3] < 128 or p[3] == 130),
                     "unexpected child or live participant")
            expected = _unique([i for i, t in after.items()
                                if i > expected and t == (p[2], p[3], expected)])
        path = _path(node, scene, beat, bank, before, poses, live)
        proof.append(dict(packet=packet, bank=bank, path=path, current=parents[:pos + 1]))
        last_packet, last_limit, header = packet, stop, at
    return dict(scene=scene, beat=beat, incoming_scene=following[1], incoming_track=incoming,
                incoming_tag=actor.tag, packets=proof)
