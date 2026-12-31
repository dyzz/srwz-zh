"""Find interrupted edge visits, including one-field flashes at the end of a wait.

This is complementary to baked_entry_plan. Movement at the start of a shot
is reported for review. It has no observed departure, so must never be
automatically held. A planned hold needs a real disappearance before the
whole episode, a jump across the aperture and a very small old silhouette
relative to the next shot. Changes still require coupled re-render tests.
"""
from itertools import groupby

from baked_entry_plan import Window, beats
from baked_interrupted_entry import describe, location, segments
from baked_review import check


def transfers(points, clocks, *, threshold=300, jump=120, gap=6, minimum=4):
    """Extend the earlier search to birth, short gaps and very brief visits.

    The 'known' category should match turns() with the same thresholds.
    Keep an unmeasured predecessor separate from a measured absence.
    """
    check(min(threshold, jump, gap, minimum) > 0, "invalid edge search limits")
    for track in segments(points, clocks):
        blocks = [(kind, list(block)) for kind, block in
                  groupby(track, lambda p: location(p, threshold))]
        for i, ((side, wing), (after, returned)) in enumerate(zip(blocks, blocks[1:])):
            if side not in ("left", "right") or after != "inside":
                continue
            prev, before = blocks[i-1] if i else ("new", ())
            if prev == "inside":
                continue
            entry = returned[0]
            step = abs(entry.x-wing[-1].x)
            if step < jump or not any(p.mode == 2 or p.pixels.edges for p in wing):
                continue
            if prev == "empty":
                if len(wing) < minimum:
                    reason = "brief"
                else:
                    reason = "known" if len(before) >= gap else "gap"
            elif prev == "new":
                reason = "start"
            elif prev == "unknown":
                reason = "preceding_unmeasured"
            else:
                reason = "opposite"
            yield dict(describe(wing, clocks), before=prev, side=side,
                       empty_before=len(before) if prev == "empty" else 0,
                       step=step, center_unmeasured=entry.mode == 1,
                       returned=entry.field, return_clock=clocks[entry.field][2],
                       dx=max(p.x for p in wing)-min(p.x for p in wing), reason=reason)


def abrupt(samples, first, last, *, minimum=10, bridge=3, pause=6, jump=300, ratio=24):
    """Propose the *whole* early region when a flash broke the blank interval.

    first and last bound the final visit only. Rewind through short gaps,
    then require the longer quiet interval before the earliest fragment.
    Both the area jump and the positional jump must be present. The original
    view can show a sliver of a large opponent during its camera transition.
    Never treat a new actor or a unit already in the picture as a hidden one.
    """
    check(0 <= first <= last and min(minimum, bridge, pause, jump, ratio) > 0,
          "invalid flash limits")
    all_beats = beats(samples)
    view = {beat.t: beat for beat in all_beats}
    check(first in view and last in view and last+1 in view, "incomplete transfer")
    anchor = view[last+1]
    side = -1 if view[first].x < 0 else 1
    if (abs(anchor.x) >= 300 or abs(anchor.x-view[last].x) < jump
            or not anchor.original() or not anchor.present()):
        return None
    if not all(view[t].present() for t in range(first, last+1)):
        return None
    if sum(p.strong() for t in range(first, last+1) for p in view[t].fields) < minimum:
        return None
    # A transfer without a previous blank belongs to another test.
    if first-1 not in view or view[first-1].present():
        return None
    start = first
    silent = 0
    for t in range(first-1, all_beats[0].t-1, -1):
        b = view[t]
        if not b.present():
            silent += len(b.fields)
            if silent >= pause:
                break
            continue
        if start-t > bridge+1:
            return None
        silent = 0
        start = t
    if silent < pause or start == first:
        return None
    # Fail closed on a glint from a different side or a real original silhouette.
    area = max(p.plain for p in anchor.fields)
    for t in range(start, last+1):
        if view[t].x * side < 300:
            return None
        for p in view[t].fields:
            if ((p.right if side < 0 else p.left) or ratio*p.plain > area
                    or p.wide < p.plain*3):
                return None
    intervals = []
    for present, q in groupby(range(start, last+1), key=lambda t: view[t].present()):
        if present:
            block = list(q)
            intervals.append((block[0], block[-1]))
    previous = [p for t in range(start, last+1) for p in view[t].fields]
    return Window(side, start, last, last+1, last+1, sum(bool(p.wide) for p in previous),
                  sum(p.strong() for p in previous), tuple(intervals))
