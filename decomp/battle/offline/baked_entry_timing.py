"""Field-accurate entry evidence for a single, bound actor in one camera visit.

The caller selects the waiting period after a previous exit. Supply both
apertures for each field, ending past the first real entrance. Never choose
the start by taking the first *wide* appearance, or the old fault disappears
from the test. Areas are evidence, not a time tolerance.
"""
from itertools import groupby


def _rows(points):
    data = list(points)
    if not data:
        raise ValueError("missing paired entry samples")
    for i, (field, clock, wide, plain) in enumerate(data):
        if (any(type(n) is not int for n in (field, clock, wide, plain))
                or field <= 0 or min(clock, wide, plain) < 0):
            raise ValueError("invalid entry evidence")
        if i and (data[i-1][0]+1 != field or clock-data[i-1][1] not in (0, 1)):
            raise ValueError("non-contiguous field or camera clock")
    return data


def _spans(pairs):
    """Keep disjoint flashes separate even within one animation clock."""
    for _, group in groupby(enumerate(pairs), key=lambda x: x[1][0]-x[0]):
        block = [item for i, item in group]
        yield dict(first=block[0][1], last=block[-1][1], start=block[0][0],
                   end=block[-1][0], fields=len(block), maximum=max(a[2] for a in block))


def timing(samples, first, *, shadows=(), reference_clock=None):
    """Inspect (field, clock, wide area, plain area) on the same actor.

    The optional shadow sequence contains only that actor's observations as
    (field, clock, wide area). It may be sparse when no shadow was submitted.
    Report how many such observations were actually checked. A caller must
    separately verify the submission list or the edge raster if needed.

    If a prior recording identifies a later re-entry after a real gap,
    supply its clock explicitly. Shorter original glints before it are
    still recorded. They cannot suppress an early wide contribution.
    """
    points = _rows(samples)
    if type(first) is not int or not points[0][1] < first < points[-1][1]:
        raise ValueError("missing guard field before the waiting period")
    window = [q for q in points if q[1] >= first]
    if not any(q[3] for q in window):
        raise ValueError("missing original entrance")
    entry = next(q for q in window if q[3])
    if reference_clock is not None:
        if type(reference_clock) is not int or reference_clock < entry[1]:
            raise ValueError("reference predates the original appearance")
        if any(q[3] for q in points if q[1] == reference_clock-1):
            raise ValueError("reference is inside a continuous appearance")
        entry = next((q for q in window if q[1] == reference_clock and q[3]), None)
        if not entry:
            raise ValueError("no original contribution at the recorded entrance")
    glints = [(f, t, p) for f, t, w, p in window if f < entry[0] and p]
    if entry[1] == first or points[-1][1] <= entry[1]:
        raise ValueError("no original waiting interval or no following beat")
    wide = next((q for q in window if q[2]), None)
    early = [q[:3] for q in window if q[0] < entry[0] and q[2]]
    witness = {f: t for f, t, w, p in points}
    ground = {}
    for f, t, area in shadows:
        if (type(f) is not int or type(t) is not int or type(area) is not int
                or f in ground or area < 0 or t != witness.get(f)):
            raise ValueError("duplicate or unmatched actor shadow")
        ground[f] = t, area
    ghost = [(f, t, area) for f, (t, area) in sorted(ground.items())
             if first <= t and f < entry[0] and area]
    return dict(first=first, plain_entry=entry[:2], wide_entry=wide[:2] if wide else None,
                at_entry=dict(wide=entry[2], plain=entry[3]), retained=bool(entry[2]),
                frames=len(window), early=early, spans=list(_spans(early)),
                prior_plain=glints, prior_spans=list(_spans(glints)),
                shadows=len(ground), orphan=ghost, shadow_spans=list(_spans(ghost)))


def compare(before, after, first, *, old_shadows=(), new_shadows=(), reference_clock=None):
    """Find each newly exposed field on a matched call, even if the total fell.

    Use field identity as well as clock. An increased area at a legal entry
    is reported separately and cannot move the boundary. Only compare the
    same edition, scenario, camera visit, role, member and slot.
    """
    old, new = _rows(before), _rows(after)
    if [(f, t, p) for f, t, w, p in old] != [(f, t, p) for f, t, w, p in new]:
        raise ValueError("changed clock, actor input or original raster")
    a = timing(old, first, shadows=old_shadows, reference_clock=reference_clock)
    b = timing(new, first, shadows=new_shadows, reference_clock=reference_clock)
    changes = {}
    for key in ("early", "orphan"):
        x, y = ({(f, t): area for f, t, area in r[key]} for r in (a, b))
        changes[key] = dict(added=sorted(y.keys()-x.keys()), removed=sorted(x.keys()-y.keys()),
                            changed=sorted(k for k in x.keys() & y.keys() if x[k] != y[k]))
    return dict(before=a, after=b, changes=changes)
