"""What bake_wide_pieces.py cannot tell from the scripts themselves, by file:
pictures that go on another way than the rules say and where a cut-in stands,
looked at one by one, and the pushes of units, which scan_wide_units.py finds.
Files go by SP's numbers. The
original Z and The Best have the same tracks at the places named here."""

import csv
from collections import defaultdict, namedtuple
from dataclasses import dataclass, field, replace

import numpy as np

from script_assets import DOC, EDITION, sp_numbers
from wide_player import HALF169

HOLD, DRAWN = 0, 1  # what goes on: the last line drawn out, or the whole picture drawn wider

# How one picture goes on.
LEAVE = "leave"      # not at all: it ends in the frame
SURE = "sure"        # it is cut in a few frames and whole in most: in those few
OVER = "over"        # from its left edge too, which 4:3 shows once it slides in
OVER_RIGHT = "over right"  # the same from its right edge
STRETCH = "stretch"  # by being drawn as wide as 16:9
FAN = "fan"          # light that spreads from the middle: outwards, in rays
FAR = "far"          # wide enough in the full screen, where a few clocks do not see it: what 0.8 needs
VEIL = "veil"        # as far as the drawn sides that its alpha shows
Again = namedtuple("Again", "whole parts")  # by parts of itself, where it shows `whole`: [(from, to)], all four
#                      boxes x, y, width, height in its texture
Aside = namedtuple("Aside", "x")  # 16:9 has it this many scene units further right
Longer = namedtuple("Longer", "by")  # a ray that ends in a brush stroke at its left: this much longer from its right end

# {side as drawn (0 left, 1 right, 2 top, 3 bottom): (HOLD, DRAWN or None, lines)}: whatever the rules say it goes on so
# (None: it ends) from this many lines before its end, for the last are darker, half clear or empty. cut: 16:9 does not
# show those lines of the picture itself either.
Ends = namedtuple("Ends", "sides cut", defaults=(True,))
WRAPS = "wraps"      # for a few clocks it is too large for the GS's range and comes in again from the other side, past the
#                      4:3 border: 16:9 has none of it there, like 4:3. Not a rule: at 0.8 those clocks go without it
MASKED = "masked"    # drawn by the alpha already there, which it sets, and cut by a mask: what goes on may not lie
#                      over its last lines


@dataclass(frozen=True)
class Case:
    tracks: dict = field(default_factory=dict)  # {(bank, sequence, track): how}
    trim: bool = False    # half clear pictures whose last lines are darker or brighter: 16:9 shows them without.
    #                       Not a rule: a copy of each such picture is more than some files have room for
    low: bool = False     # slanted light whose lower edge 4:3 has behind the message window; in 16:9 it comes
    #                       out above it in the lower right corner
    split: tuple = ()     # one sequence in several scenes, cut in some and whole in others: the scene and the
    #                       sequence that gets a copy of its own
    longer: bool = False  # no room for rays in pieces: they are drawn longer
    corner: dict = field(default_factory=dict)  # {(bank, sequence): (enlargement, from after this clock, whole at
    #                       this one)}, to the end, about 16:9's upper left corner, not as shots.txt has it: what
    #                       ends inside 4:3 is at the right. Its pictures are cut to what a GS coordinate holds
    held: bool = False    # no nodes for pictures in slices: their last line is held, however uneven
    whole: bool = False   # measured as in need of an enlargement, but no frame shows a cut


def each(how, bank, sequence, *tracks):
    return {(bank, sequence, track): how for track in tracks}


COUNTER = Case(each(OVER, 7, 0, 10, 110, 127, 132, 135), longer=True)
CASES = {
    ("TWP", 76): Case(trim=True),
    ("TWP", 87): Case(each(Ends({0: (DRAWN, 1)}), 2, 3, 2) | each(Ends({0: (DRAWN, 1)}), 2, 4, 2)
                       | each(Ends({1: (DRAWN, 3)}), 3, 0, 173)),
    ("TWP", 110): Case(trim=True),
    ("TWP", 68): Case(each(WRAPS, 3, 10, 26) | each(WRAPS, 3, 12, 26)),
    ("TWP", 116): Case(each(Ends({2: (DRAWN, 4)}, False), 2, 3, 3)),
    ("TWP", 158): Case({(2, sq, track): Ends({1: (HOLD, 14)})
                        for sq in range(1, 13) for track in ((58, 65, 66) if sq < 5 else (12, 19, 20))}),
    ("TWP", 229): Case(each(Ends({0: (DRAWN, 0)}), 3, 2, 13)),
    ("TWP", 226): Case(each(Ends({0: (DRAWN, 9), 1: (DRAWN, 9)}), 2, 8, 75), trim=True),
    ("TWP", 408): Case(trim=True),
    ("TWP", 464): Case(each(Ends({1: (DRAWN, 0)}), 2, 0, 55)),
    ("TWP", 475): Case(each(Ends({0: (DRAWN, 0)}), 2, 2, 45)),
    ("TWP", 489): Case({(2, sq, track): LEAVE for sq, track in ((15, 38), (16, 37), (17, 38), (18, 37))}),  # the small gun
    ("TWP", 492): Case(each(Ends({0: (DRAWN, 0)}), 2, 2, 47)),
    ("TWP", 485): Case(each(Ends({0: (DRAWN, 0)}), 2, 1, 6), trim=True),
    ("TWP", 494): Case(each(LEAVE, 2, 4, 27)),  # its mask has another blade past the 4:3 border
    ("TWP", 506): Case(each(Ends({0: (DRAWN, 0)}), 2, 7, 10)),
    ("TWP", 481): Case(each(Ends({0: (HOLD, 3), 1: (HOLD, 3)}), 2, 5, 7)),
    ("TWP", 89): Case(held=True),  # no room for the slices of the scenes at 0.8; the held line leaves no gap
    ("TWP", 107): Case(held=True),
    ("TWP", 123): Case(held=True),
    ("TWP", 514): Case(held=True),
    ("TWP", 524): Case(each(Ends({1: (DRAWN, 3)}), 2, 0, 157)),
    ("TWP", 581): Case(each(OVER_RIGHT, 2, 0, 169)),
    ("TWP", 631): Case(each(OVER_RIGHT, 2, 4, 116)),
    ("TWP", 658): Case(each(Ends({2: (DRAWN, 0)}), 2, 3, 165)),
    ("TWP", 663): Case(trim=True),
    ("TWP", 679): Case(each(Ends({0: (DRAWN, 5), 1: (DRAWN, 5)}), 2, 1, 205), trim=True),
    ("TWP", 680): Case(each(Ends({0: (None, 0), 1: (None, 3), 2: (None, 0), 3: (None, 0)}), 2, 3, 17)),
    ("TWP", 160): Case(each(LEAVE, 3, 0, 44)),  # the arm of the black machine
    ("TWP", 161): Case(each(SURE, 2, 3, 67, 68)),
    ("TWP", 194): Case(each(LEAVE, 3, 0, 44)),
    ("TWP", 201): Case(each(MASKED, 2, 1, 6) | each(MASKED, 2, 7, 6)),
    ("TWP", 232): Case(split=(((2, 9), (3, 3)),)),
    ("TWP", 246): Case(each(WRAPS, 2, 2, 104, 105)),
    ("TWP", 277): Case(each(WRAPS, 2, 1, 23) | each(WRAPS, 2, 2, 18) | each(WRAPS, 2, 3, 22), split=(((3, 1), (4, 3)),)),
    ("TWP", 278): Case(each(VEIL, 3, 10, *(k + i for k in (15, 37, 58, 89, 110, 131) for i in range(3)))),
    ("TWP", 347): Case(low=True),
    ("TWP", 482): Case(each(Ends({1: (HOLD, 45)}), 2, 2, 13)),
    ("TWP", 1242): Case(each(Ends({1: (HOLD, 64)}, False), 3, 6, 3)),
    ("TWP", 466): Case({(2, sq, 5): FAN for sq in (1, 2, 7, 8)}),
    ("TWP", 449): Case(each(MASKED, 2, 10, 42, 58, 66)),
    ("TWP", 528): Case(each(Longer(1.6), 3, 2, *range(2, 44))),
    ("TWP", 572): Case({(2, sq, 15): WRAPS for sq in range(1, 6)}),
    ("TWP", 632): Case(low=True),
    ("TWP", 713): Case(each(SURE, 2, 4, 67) | each(SURE, 2, 8, 69)),
    ("TWP", 717): Case(each(SURE, 2, 4, 67) | each(SURE, 2, 8, 69)),
    # A ship's guns: a dark panel hides the hull's end. The enlargement goes with the shot's own, before the ship
    # fades in. At 0.8 there is more to see: the hull's plain side and two more lengths of its rim, and the panel's
    # two halves further out.
    ("TWP", 878): Case({(2, 1, 65): Again((48, 120, 40, 32), [
        ((64, 120, 21, 32), (84, 112, 21, 32)), ((76, 146, 8, 5), (84, 144, 21, 8)),
        ((64, 120, 21, 32), (104, 103, 21, 32)), ((76, 146, 8, 5), (104, 135, 21, 17)),
        ((76, 146, 8, 5), (77, 151, 48, 7)),
    ])} | each(Aside(60), 2, 1, 114, 115), corner={(2, 1): (1.2, 300, 326)}),
    ("TWP", 986): Case(each(SURE, 2, 0, 42)),
    ("TWP", 1099): Case({(2, sq, 15): FAR for sq in (3, 4, 5, 12, 13, 14)}),
    ("TWP", 1126): Case(split=(((2, 3), (3, 0)),)),
    ("TWP", 1139): Case(split=(((2, 3), (3, 0)),)),
    ("TWP", 1118): Case(split=(((2, 0), (3, 2)),)),
    ("TCI", 18): Case(held=True),
    ("TCI", 26): Case(each(STRETCH, 7, 0, 71)),  # a dark rim about the screen, round
    ("TCI", 27): COUNTER,
    ("TCI", 74): Case(whole=True),
    ("TCI", 149): Case(each(LEAVE, 7, 0, 19, 20, 21, 22, 24, 30, 31, 33, 34, 35, 36, 37)),  # a counter on a panel
    ("TCI", 151): COUNTER,
}
# Units with the same weapon: the same pictures in the same tracks.
CASES.update({("TWP", twin): CASES["TWP", n]
              for twin, n in ((105, 87), (193, 158), (250, 246), (575, 572), (674, 658), (670, 663), (688, 679), (689, 680), (1245, 1242))})


def unseen():
    """{file: {(bank, sequence, track): LEAVE}}: what is added there lies behind
    other pictures in every frame, and the renderer has no nodes left for it
    (wide_nodes.py). find_wide_unseen.py writes the table."""
    out = defaultdict(dict)
    with (DOC / "wide-unseen.csv").open() as f:
        for r in csv.DictReader(f):
            out["TWP", int(r["file"])].update(each(LEAVE, int(r["bank"]), int(r["sequence"]), *map(int, r["tracks"].split())))
    return out


for file, tracks in unseen().items():
    CASES[file] = replace(CASES.get(file, Case()), tracks=tracks | CASES.get(file, Case()).tracks)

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


def corner_view(zoom, first, last, clock):
    """The view of a `corner` shot, eased as shot_zoom does."""
    t = min(max((clock - first) / (last - first), 0), 1)
    more = (zoom - 1) * t * t * (3 - 2 * t)
    return 1 + more, HALF169 * more, 112 * more


def push_table(edition):
    return DOC / ("unit-pushes.csv" if edition == "sp" else f"unit-pushes-{edition}.csv")


def picture_table(edition):
    return DOC / ("picture-pushes.csv" if edition == "sp" else f"picture-pushes-{edition}.csv")


def shadow_table(edition):
    return DOC / ("shadow-pushes.csv" if edition == "sp" else f"shadow-pushes-{edition}.csv")


def of_this_edition(read):
    """{(archive, member of this edition): what read(edition) has for it}. The
    original's own table has the files that are not the same on SP, The Best's
    those that are on neither. Of TRICMN 3, which is one, the pushed tracks
    are, so TRICMN is SP's."""
    listed = read("sp")
    if EDITION == "sp":
        return listed
    tables, out = {"same": listed, "original": read("original"), "other": read(EDITION)}, {}
    for (name, n), (number, kind) in sp_numbers().items():
        table, key = (listed, (name, number)) if name == "TRICMN" else (tables[kind], (name, number if kind == "same" else n))
        if key in table:
            out[name, n] = table[key]
    return out


def unit_pushes():
    """{(archive, member of this edition): {(bank, sequence): {track: [(first, last, how, push)]}}},
    what scan_wide_units.py found."""
    def read(edition):
        out = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
        with push_table(edition).open() as f:
            for r in csv.DictReader(f):
                n, bank, sequence, track, first, last, push = (
                    int(r[k]) for k in ("file", "bank", "sequence", "track", "first", "last", "push"))
                out[r["archive"], n][bank, sequence][track].append((first, last, r["how"], push))
        return out
    return of_this_edition(read)


def picture_pushes():
    """The same for the script's own pictures, by push_wide_parked.py:
    {track: {clock: (x, y)}}."""
    def read(edition):
        out = defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))
        with picture_table(edition).open() as f:
            for r in csv.DictReader(f):
                n, bank, sequence, track, first, last, *far = (int(v) for k, v in r.items() if k != "archive")
                a, b = np.array(far, float).reshape(2, 2)
                for t in range(first, last + 1):
                    out[r["archive"], n][bank, sequence][track][t] = a + (b - a) * (t - first) / max(1, last - first)
        return out
    return of_this_edition(read)


def shadow_pushes():
    """The same for the shadows, by push_wide_shadows.py; push: (from, to)."""
    def read(edition):
        out = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
        with shadow_table(edition).open() as f:
            for r in csv.DictReader(f):
                n, bank, sequence, track, first, last, *far = (int(v) for k, v in r.items() if k != "archive")
                out[r["archive"], n][bank, sequence][track].append((first, last, "line", far))
        return out
    return of_this_edition(read)


def parked():
    """{(archive, member): [(bank, sequence, track, first, last)]}: the drawings
    of this edition's own files that push_wide_parked.py is to push."""
    out = defaultdict(list)
    with (DOC / "wide-parked.csv").open() as f:
        for r in csv.DictReader(f):
            if r["edition"] == EDITION:
                out[r["archive"], int(r["file"])].append(tuple(int(r[k]) for k in ("bank", "sequence", "track", "first", "last")))
    return out


def push_at(rows, t):
    """How far 16:9 has the unit further out at clock t."""
    out = [0]
    for first, last, how, far in rows:
        if first <= t <= last:  # 9999: to the end
            n = last - first + 1
            if how == "line":
                out.append(far[0] + (far[1] - far[0]) * (t - first) / max(1, last - first))
                continue
            out.append(far * {"out": t - first + 1, "in": last - t + 1, "all": n}[how] / n)
    return max(out, key=abs)
