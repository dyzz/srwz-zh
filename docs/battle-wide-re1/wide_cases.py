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
#                      boxes x, y, width, height in its texture.
Aside = namedtuple("Aside", "x clocks", defaults=(range(1 << 15),))  # 16:9 has it this many scene units further right, at these clocks
Links = namedtuple("Links", "reach left clear", defaults=(False, 0))  # a chain goes on at its right end, or its left, as it is drawn itself, by its last links there: {clock: lines}, a multiple of a link's; clear: so many lines at that end show nothing
Longer = namedtuple("Longer", "by")  # a ray that ends in a brush stroke at its left: this much longer from its right end

# {side as drawn (0 left, 1 right, 2 top, 3 bottom): (HOLD, DRAWN or None, lines)}: whatever the rules say it goes on so
# (None: it ends) from this many lines before its end, for the last are darker, half clear or empty. cut: 16:9 does not
# show those lines of the picture itself either. over: also where what goes on begins within 4:3's part. clocks: only then.
Ends = namedtuple("Ends", "sides cut over clocks", defaults=(True, False, range(1 << 15)))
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
# A hook on a chain: once the hook has left, the chain ends at the border.
HOOK = Case({(3, 0, 25): Links({78: 32} | dict.fromkeys(range(79, 131), 112)),
             (3, 3, 58): Links({88: 32} | dict.fromkeys(range(89, 131), 112)),
             (2, 10, 47): Links(dict.fromkeys(range(88, 116), 112))})
CASES = {
    ("TWP", 54): Case(each(Ends({0: (HOLD, 0)}, False, clocks=range(5)), 3, 4, 2, 3, 6, 9, 12)  # light that flies in
                      | each(Ends({0: (HOLD, 0)}), 3, 1, 75, 79, 92, 96)  # the beam's light: a bar where it lay twice
                      | {(3, seq, track): Ends({0: (HOLD, 0)}) for seq in (2, 7, 8) for track in (86, 90, 94, 98)}),
    ("TWP", 75): Case(each(LEAVE, 2, 5, 38, 40)),  # a room in space: its walls end there
    ("TWP", 76): Case(trim=True),
    ("TWP", 87): Case(each(Ends({0: (DRAWN, 1)}), 2, 3, 2) | each(Ends({0: (DRAWN, 1)}), 2, 4, 2)
                       | each(Ends({1: (DRAWN, 3)}), 3, 0, 173)),
    ("TWP", 110): Case(each(LEAVE, 2, 9, 13, 17), trim=True),  # a beam that has a tail as drawn
    ("TWP", 68): Case(each(WRAPS, 3, 10, 26) | each(WRAPS, 3, 12, 26)),
    ("TWP", 116): Case(each(Ends({2: (DRAWN, 4)}, False), 2, 3, 3)),
    ("TWP", 158): Case({(2, sq, track): Ends({1: (HOLD, 14)}, over=True)
                        for sq in range(1, 13) for track in ((58, 65, 66) if sq < 5 else (12, 19, 20))}),
    ("TWP", 205): Case({(2, sq, track): Links(dict.fromkeys(range(22, last), 112))  # feelers cut off, at the right
                        for sq, track, last in ((2, 17, 70), (3, 11, 54), (4, 11, 35), (5, 18, 70), (6, 7, 58), (6, 11, 54), (10, 12, 54), (11, 12, 35))}
                       | {(2, sq, track): Links(dict.fromkeys(range(57, 68), 112), left=True, clear=8) for sq in (0, 8) for track in (18, 22, 43, 56)}),
    ("TWP", 327): Case({(3, sq, track): Links(dict.fromkeys(range(at, 100), 48), left=True)  # a chain that does not reach the fist
                        for sq, track, at in ((3, 7, 33), (4, 6, 14), (5, 6, 14))}),
    ("TWP", 229): Case(each(Ends({0: (DRAWN, 0)}), 3, 2, 13)),
    ("TWP", 252): Case(each(Ends({2: (HOLD, 1)}, over=True), 2, 7, 162)),
    ("TWP", 226): Case(each(Ends({0: (DRAWN, 9), 1: (DRAWN, 9)}), 2, 8, 75), trim=True),
    ("TWP", 408): Case(trim=True),
    ("TWP", 464): Case(each(Ends({1: (DRAWN, 0)}), 2, 0, 55)),
    ("TWP", 475): Case(each(Ends({0: (DRAWN, 0)}), 2, 2, 45)),
    ("TWP", 486): Case(each(Ends({0: (HOLD, 0)}), 2, 10, 3) | each(Ends({0: (HOLD, 0)}), 2, 17, 8) | each(Ends({0: (HOLD, 0)}), 2, 18, 8)
                       | each(Ends({0: (HOLD, 7)}, False, True, range(19, 21)), 2, 9, 5)  # the slash, cut off for two clocks
                       | each(Ends({2: (HOLD, 0), 3: (HOLD, 0)}), 2, 9, 6)  # no seam across: enlarged, the alpha it sets drew a line there
                       | each(Ends({1: (HOLD, 0)}), 2, 14, 43)),
    ("TWP", 489): Case({(2, sq, track): LEAVE for sq, track in ((15, 38), (16, 37), (17, 38), (18, 37))}),  # the small gun
    ("TWP", 492): Case(each(Ends({0: (DRAWN, 0)}), 2, 2, 47)),
    ("TWP", 485): Case(each(Ends({0: (DRAWN, 0)}), 2, 1, 6), trim=True),
    ("TWP", 494): Case(each(LEAVE, 2, 4, 27)),  # its mask has another blade past the 4:3 border
    ("TWP", 478): Case(each(LEAVE, 2, 0, 43) | each(LEAVE, 2, 10, 18)),  # the end of a jet, before the drill that has it
    ("TWP", 506): Case(each(Ends({0: (DRAWN, 0)}), 2, 7, 10) | each(Ends({0: (HOLD, 0)}), 2, 4, 54)),
    ("TWP", 481): Case(each(Ends({0: (HOLD, 3), 1: (HOLD, 3)}), 2, 5, 7)),
    ("TWP", 89): Case(held=True),  # no room for the slices of the scenes at 0.8; the held line leaves no gap
    ("TWP", 107): Case(held=True),
    ("TWP", 123): Case(held=True),
    ("TWP", 514): Case(held=True),
    ("TWP", 524): Case(each(Ends({1: (DRAWN, 3)}), 2, 0, 157)),
    # A face whose hair is drawn as far as 16:9 goes.
    ("TWP", 532): Case(each(LEAVE, 2, 0, 66) | each(LEAVE, 2, 5, 65)),
    ("TWP", 536): Case(each(LEAVE, 2, 0, 67) | each(LEAVE, 2, 5, 66)),
    ("TWP", 562): Case(each(Aside(80, range(120, 170)), 2, 3, 3, 4)),  # white panels that wait there for their turn
    ("TWP", 581): Case(each(OVER_RIGHT, 2, 0, 169)),
    ("TWP", 606): Case(each(LEAVE, 5, 12, 4, 11)),  # bars of light, whole by themselves
    ("TWP", 619): Case(each(LEAVE, 5, 12, 4, 11)),
    ("TWP", 124): Case(each(LEAVE, 2, 3, 4, 8, 10)),  # a face whose hair the disc has on both sides
    ("TWP", 365): Case(each(LEAVE, 2, 0, 130, 153)),  # a sight of lines, whole as drawn
    ("TWP", 387): Case(each(LEAVE, 2, 8, 120, 143)),
    ("TWP", 395): Case(each(LEAVE, 2, 0, 142, 165)),
    ("TWP", 513): Case({**each(LEAVE, 2, 4, 51), **each(LEAVE, 2, 1, 91), **each(LEAVE, 2, 2, 84), **each(LEAVE, 2, 3, 85), **each(LEAVE, 2, 5, 46), **each(LEAVE, 2, 6, 49)}),
    # Shots with a tail that ends in sight.
    ("TWP", 564): Case({(2, seq, track): LEAVE for seqs, track in (
        ((1, 6, 11), 213), ((2, 7), 202), ((3, 8, 13), 211), ((4, 9), 139), ((12, 14), 159)) for seq in seqs}),
    ("TWP", 565): Case({(2, 2, 60): LEAVE, (2, 3, 5): LEAVE, (2, 8, 92): LEAVE}),
    ("TWP", 657): Case(each(LEAVE, 2, 1, *range(147, 157))),  # streaks that end in a line of their own grey
    ("TWP", 940): Case(each(LEAVE, 2, 4, 52, 56)),
    ("TWP", 631): Case(each(OVER_RIGHT, 2, 4, 116)),
    ("TWP", 658): Case(each(Ends({2: (DRAWN, 0)}), 2, 3, 165)),
    ("TWP", 633): Case(each(LEAVE, 2, 17, 104)),  # rays: their side in blocks
    ("TWP", 663): Case(trim=True),
    # It lies out of the GS's range and past 16:9's border; a half of it would come in again.
    ("TWP", 665): Case(each(LEAVE, 2, 2, 79) | each(LEAVE, 2, 8, 79)),
    ("TWP", 679): Case(each(Ends({0: (DRAWN, 5), 1: (DRAWN, 5)}), 2, 1, 205) | each(LEAVE, 2, 0, 159), trim=True),  # dust on the ground
    ("TWP", 688): Case(each(Ends({0: (DRAWN, 5), 1: (DRAWN, 5)}), 2, 1, 205) | each(LEAVE, 2, 0, 131), trim=True),
    ("TWP", 680): Case(each(Ends({0: (None, 0), 1: (None, 3), 2: (None, 0), 3: (None, 0)}), 2, 3, 17)),
    ("TWP", 160): Case(each(LEAVE, 3, 0, 44)),  # the arm of the black machine
    ("TWP", 161): Case(each(SURE, 2, 3, 67, 68)),
    ("TWP", 187): Case(each(Ends({1: (DRAWN, 0)}, cut=False), 2, 5, 37) | each(Ends({1: (DRAWN, 0)}, cut=False), 2, 10, 37)),  # clouds that shake: not on some clocks only
    ("TWP", 194): Case(each(LEAVE, 3, 0, 44)),
    ("TWP", 201): Case(each(MASKED, 2, 1, 6) | each(MASKED, 2, 7, 6)),
    ("TWP", 232): Case(split=(((2, 9), (3, 3)),)),
    ("TWP", 246): Case(each(WRAPS, 2, 2, 104, 105)),
    ("TWP", 277): Case(each(WRAPS, 2, 1, 23) | each(WRAPS, 2, 2, 18) | each(WRAPS, 2, 3, 22), split=(((3, 1), (4, 3)),)),
    ("TWP", 278): Case(each(VEIL, 3, 10, *(k + i for k in (15, 37, 58, 89, 110, 131) for i in range(3)))),
    ("TWP", 347): Case(low=True),
    ("TWP", 482): Case(each(Ends({1: (HOLD, 45)}, clocks=range(60, 200)), 2, 2, 13)  # before: the drill, whole as it turns
                       | {(2, seq, track): LEAVE for seq, track in ((7, 30), (10, 30), (13, 30), (15, 25), (16, 30), (17, 30), (18, 30))}),  # a ray that has ended
    ("TWP", 735): Case(each(Ends({1: (HOLD, 0)}), 3, 1, 2, 3, 4, 5)),
    ("TWP", 1242): Case(each(Ends({1: (HOLD, 64)}, False), 3, 6, 3)),
    # Faint slivers, seen for a few frames. In a split turn of 143 or 793 with 151, or 122 with 639, there are no
    # nodes for them.
    ("TWP", 122): Case(each(LEAVE, 2, 1, 59)),
    ("TWP", 143): Case(each(LEAVE, 2, 1, 126, 150)),
    ("TWP", 151): Case(each(LEAVE, 2, 1, 7)),
    ("TWP", 793): Case(each(LEAVE, 2, 1, 37, 39, 40, 44, 47, 58, 59, 65, 66)
                       | each(LEAVE, 2, 5, 37, 39, 40, 44, 45, 47, 58, 59, 65, 66)
                       | each(LEAVE, 2, 9, 30, 37, 39, 40, 44, 45, 47, 58, 59, 65, 66, 67)),
    ("TWP", 466): Case({(2, sq, 5): FAN for sq in (1, 2, 7, 8)}),
    ("TWP", 449): Case(each(MASKED, 2, 10, 42, 58, 66)),
    ("TWP", 528): Case(each(Longer(1.6), 3, 2, *range(2, 44))),
    ("TWP", 572): Case({(2, sq, 15): WRAPS for sq in range(1, 6)}),
    ("TWP", 632): Case(low=True),
    ("TWP", 713): Case(each(SURE, 2, 4, 67) | each(SURE, 2, 8, 69)),
    ("TWP", 717): Case(each(SURE, 2, 4, 67) | each(SURE, 2, 8, 69)),
    ("TWP", 774): Case(each(LEAVE, 2, 1, 95) | each(LEAVE, 2, 5, 95) | each(LEAVE, 2, 9, 95) | each(LEAVE, 2, 12, 112)),  # a slash, whole by itself
    ("TWP", 838): Case(each(LEAVE, 2, 1, 113) | each(LEAVE, 2, 2, 88) | each(LEAVE, 2, 3, 108)),  # the tip of a bolt
    # A jet's glow, which ends behind its unit, and the beams of a ship, which end at its muzzles.
    ("TWP", 862): Case({(2, sq, track): LEAVE for sq, tracks in enumerate((
        (13, 48, 81, 88), (42, 81, 115), (18, 57, 91), (33, 72, 106), (13, 48, 81, 88), (13, 48, 81, 88), (43, 82, 116),
        (18, 57, 91), (33, 72, 106))) for track in tracks}),
    # A ship's guns: a dark panel hides the hull's end. The enlargement goes with the shot's own, before the ship
    # fades in. At 0.8 there is more to see: the hull's plain side and two more lengths of its rim, and the panel's
    # two halves further out.
    ("TWP", 878): Case({(2, 1, 65): Again((48, 120, 40, 32), [
        ((64, 120, 21, 32), (84, 112, 21, 32)), ((76, 146, 8, 5), (84, 144, 21, 8)),
        ((64, 120, 21, 32), (104, 103, 21, 32)), ((76, 146, 8, 5), (104, 135, 21, 17)),
        ((76, 146, 8, 5), (77, 151, 48, 7)),
    ])} | each(Aside(60), 2, 1, 114, 115), corner={(2, 1): (1.2, 300, 326)}),
    ("TWP", 986): Case(each(SURE, 2, 0, 42)),
    ("TWP", 1036): HOOK, ("TWP", 1039): HOOK,
    ("TWP", 1044): Case(each(Ends({0: (HOLD, 1)}), 2, 4, 70)),  # a flash whose first line is clear
    ("TWP", 1099): Case({(2, sq, 15): FAR for sq in (3, 4, 5, 12, 13, 14)}
                        | {(3, 4, track): Links(dict.fromkeys(range(at, at + 62), 40), clear=8) for track, at in ((2, 6), (13, 7))}),  # a cord cut off
    ("TWP", 1126): Case(split=(((2, 3), (3, 0)),)),
    ("TWP", 1139): Case(split=(((2, 3), (3, 0)),)),
    # A panel's edge held out for a few clocks where it lies past 4:3 already.
    ("TWP", 1118): Case(each(LEAVE, 2, 0, 64, 66) | each(LEAVE, 2, 1, 61, 63) | each(LEAVE, 2, 2, 61, 63), split=(((2, 0), (3, 2)),)),
    ("TCI", 18): Case(held=True),
    ("TCI", 26): Case(each(STRETCH, 7, 0, 71)),  # a dark rim about the screen, round
    ("TCI", 27): COUNTER,
    ("TCI", 33): Case(each(LEAVE, 7, 0, 60)),  # a leg that comes in: its side is a wedge
    ("TCI", 64): Case(each(LEAVE, 7, 0, 70)),  # a sleeve past the 4:3 border
    ("TCI", 69): Case(each(LEAVE, 7, 0, 26)),  # a shoulder, as TCI 33
    ("TCI", 74): Case(whole=True),
    ("TCI", 121): Case(each(LEAVE, 7, 0, 7, 8)),  # smoke that ends within 4:3 of itself
    ("TCI", 125): Case(each(LEAVE, 7, 0, 46)),  # a collar, as TCI 33
    ("TCI", 139): Case(each(LEAVE, 7, 0, 9, 11, 12, 14)),  # tiles of a carpet that has its neighbours there
    ("TCI", 149): Case(each(LEAVE, 7, 0, 19, 20, 21, 22, 24, 30, 31, 33, 34, 35, 36, 37)),  # a counter on a panel
    ("TCI", 138): Case(each(LEAVE, 7, 0, 8, 10)),  # streaks that slide in: their end shows within 4:3
    ("TCI", 144): Case(each(LEAVE, 7, 0, 9, 11)),  # the same
    ("TCI", 151): COUNTER,
    ("TCI", 161): Case(each(Aside(-100), 7, 0, 67)),  # a dark strip left lying past the 4:3 border
}
# Units with the same weapon: the same pictures in the same tracks.
CASES.update({("TWP", twin): CASES["TWP", n]
              for twin, n in ((96, 75), (105, 87), (193, 158), (250, 246), (495, 486), (575, 572), (670, 663), (672, 665), (674, 658), (689, 680), (778, 774), (1048, 1044), (1052, 1044), (1245, 1242))})


def unseen():
    """{file: {(bank, sequence, track): LEAVE}}: what is added there lies behind
    other pictures in every frame, and the renderer has no nodes left for it
    (wide_nodes.py). find_wide_unseen.py writes the table for SP: a file that
    this edition has otherwise keeps all of its pieces."""
    out, same = defaultdict(dict), {sp for (name, _), (sp, how) in sp_numbers().items() if name == "TWP" and how == "same"}
    with (DOC / "wide-unseen.csv").open() as f:
        for r in csv.DictReader(f):
            if int(r["file"]) in same:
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
    """{(archive, member): [(bank, sequence, track, first, last, alone)]}: the drawings
    of this edition's own files that push_wide_parked.py is to push."""
    out = defaultdict(list)
    with (DOC / "wide-parked.csv").open() as f:
        for r in csv.DictReader(f):
            if r["edition"] == EDITION:
                out[r["archive"], int(r["file"])].append((*(int(r[k]) for k in ("bank", "sequence", "track", "first", "last")), r["alone"] == "alone"))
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
