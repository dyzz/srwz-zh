"""At a camera cut, the next shadow header can inherit the last pose.

A matching unit slot alone does not establish ownership on this field.
Use adjacent ground submissions to request both apertures at the cut.
No target IDs or displacement tables are inputs.
"""
from collections import defaultdict

from baked_detached import capture, record
from baked_mounts import verify
from baked_projection import spans
from baked_review import check


def transfers(rows, cameras):
    """Report a new tag at the old pose or on a repeated clock at a cut."""
    previous = []
    current = []
    frame = -1
    for line in rows:
        cols = line.split(b",")
        check(len(cols) == 12, "ground columns")
        f, tag = int(cols[0]), int(cols[1])
        check(frame <= f and f in cameras, "ground submission order")
        if f != frame:
            previous = current if f == frame + 1 else []
            current = []
            frame = f
        current.append((tag, cols))
        if not previous or any(z == tag for z, _ in previous):
            continue
        before, now, after = cameras.get(f-1), cameras[f], cameras.get(f+1)
        cut = after is not None and (now[:2] != after[:2] or after[2] < now[2])
        for z, old in previous:
            same = cols[8:] == old[8:]
            renamed = cols[6:8] != old[6:8]
            # A new header can submit the same role with the next
            # camera's transform while the outgoing clock still draws.
            # The printed centre is insufficient to rule out this case.
            if (same and (renamed or cut)) or (cut and now == before):
                yield f, tag, z, same, renamed, cut


def inspect(cmd, env, folder, files, row, candidates):
    wanted = defaultdict(list)
    for f, tag, prev, same, change, cut in candidates:
        wanted[f, tag].append((prev, same, change, cut))
    if not wanted:
        return []
    before = {(f-1, t) for (f, _), group in wanted.items() for t, *_ in group}
    selected = set(wanted) | before
    result, marks, _ = capture(cmd, env, folder, requested=selected)
    verify(files, row, result)
    clocks = spans(files[1])
    wide = {k: marks[k] for k in wanted if marks[k].pixels.edges}
    if not wide:
        return []
    plain = list(cmd)
    plain[3] = "0"
    control, controls, _ = capture(plain, env, folder, requested=set(wide))
    check(control[0]["size"] == row["size"] and control[1] == files[0]
          and spans(control[2]) == clocks, "handoff control")
    found = []
    for (f, tag), m in sorted(wide.items()):
        item = record(m, controls[f, tag], clocks[f])
        for prev, same, change, cut in wanted[f, tag]:
            earlier = marks[f-1, prev]
            check(not same or (earlier.x, earlier.y) == (m.x, m.y), "different handoff pose")
            found.append(dict(**item, previous=prev, prior_pixels=earlier.pixels.edges,
                              prior_slot=earlier.slot, same=same, change=change, cut=cut, nearby=m.status() == "owner"))
    return found
