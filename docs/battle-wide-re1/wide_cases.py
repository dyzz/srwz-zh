"""What bake_wide_pieces.py cannot tell from the scripts themselves, looked at
one by one, by file: pictures that go on another way than the rules say, units
that need a push, and where a cut-in stands."""

import csv
from collections import defaultdict
from dataclasses import dataclass, field

from script_assets import DOC
from wide_player import HALF169

# How one picture goes on.
LEAVE = "leave"      # not at all: it ends in the frame
SURE = "sure"        # it is cut in a few frames and whole in most: in those few
OVER = "over"        # from its left edge too, which 4:3 shows once it slides in
STRETCH = "stretch"  # by being drawn as wide as 16:9
VEIL = "veil"        # as far as the drawn sides that its alpha shows

MASKED = "masked"    # drawn by the alpha already there, which it sets, and cut by a mask: what goes on may not lie
#                      over its last lines


@dataclass(frozen=True)
class Case:
    tracks: dict = field(default_factory=dict)  # {(bank, sequence, track): how}
    low: bool = False     # slanted light whose lower edge 4:3 has behind the message window; in 16:9 it comes
    #                       out above it in the lower right corner
    split: tuple = ()     # one sequence in several scenes, cut in some and whole in others: the scene and the
    #                       sequence that gets a copy of its own
    longer: bool = False  # no room for rays in pieces: they are drawn longer
    whole: bool = False   # measured as in need of an enlargement, but no frame shows a cut


def each(how, bank, sequence, *tracks):
    return {(bank, sequence, track): how for track in tracks}


COUNTER = Case(each(OVER, 7, 0, 10, 110, 127, 132, 135), longer=True)
CASES = {
    ("TWP", 160): Case(each(LEAVE, 3, 0, 44)),  # the arm of the black machine
    ("TWP", 161): Case(each(SURE, 2, 3, 67, 68)),
    ("TWP", 194): Case(each(LEAVE, 3, 0, 44)),
    ("TWP", 201): Case(each(MASKED, 2, 1, 6) | each(MASKED, 2, 7, 6)),
    ("TWP", 232): Case(split=(((2, 9), (3, 3)),)),
    ("TWP", 277): Case(split=(((3, 1), (4, 3)),)),
    ("TWP", 278): Case(each(VEIL, 3, 10, *(k + i for k in (15, 37, 58, 89, 110, 131) for i in range(3)))),
    ("TWP", 347): Case(low=True),
    ("TWP", 449): Case(each(MASKED, 2, 10, 42, 58, 66)),
    ("TWP", 632): Case(low=True),
    ("TWP", 713): Case(each(SURE, 2, 4, 67) | each(SURE, 2, 8, 69)),
    ("TWP", 717): Case(each(SURE, 2, 4, 67) | each(SURE, 2, 8, 69)),
    ("TWP", 986): Case(each(SURE, 2, 0, 42)),
    ("TWP", 1118): Case(split=(((2, 0), (3, 2)),)),
    ("TCI", 26): Case(each(STRETCH, 7, 0, 71)),  # a dark rim about the screen, round
    ("TCI", 27): COUNTER,
    ("TCI", 74): Case(whole=True),
    ("TCI", 149): Case(each(LEAVE, 7, 0, 19, 20, 21, 22, 24, 30, 31, 33, 34, 35, 36, 37)),  # a counter on a panel
    ("TCI", 151): COUNTER,
}

# (enlargement, right, down) of a cut-in. At a side it moves out as far as the
# 16:9 border is from the 4:3 one; enlarged it is about row -56.
STEP = HALF169 - 320
VIEWS = {"centre": (1, 0, 0), "right": (1, STEP, 0), "left": (1, -STEP, 0), "zoom": (4 / 3, 0, 56 / 3)}


def cutin_views():
    """{(archive, member): view}: the pilots' close-ups by cutin-sides.csv. The
    split scenes' (TICI) all lean on the right border; the game itself moves
    them there (submit_wide.c), so their files need no note."""
    with (DOC / "cutin-sides.csv").open() as f:
        views = {("TCI", int(r["member"])): VIEWS[r["side"]] for r in csv.DictReader(f)}
    views.update((name, VIEWS["centre"]) for name, case in CASES.items() if case.whole)
    return views


def unit_pushes():
    """{(archive, member): {(bank, sequence): {track: [(first, last, how, push)]}}},
    what scan_wide_units.py found."""
    out = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    with (DOC / "unit-pushes.csv").open() as f:
        for r in csv.DictReader(f):
            n, bank, sequence, track, first, last, push = (
                int(r[k]) for k in ("file", "bank", "sequence", "track", "first", "last", "push"))
            out[r["archive"], n][bank, sequence][track].append((first, last, r["how"], push))
    return out


def push_at(rows, t):
    """How far 16:9 has the unit further out at clock t."""
    out = [0]
    for first, last, how, far in rows:
        if first <= t <= last:  # 9999: to the end
            n = last - first + 1
            out.append(far * {"out": t - first + 1, "in": last - t + 1, "all": n}[how] / n)
    return max(out, key=abs)
