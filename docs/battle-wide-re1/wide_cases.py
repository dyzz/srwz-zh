"""What bake_wide_pieces.py cannot tell from the scripts themselves, by file:
pictures that go on another way than the rules say and where a cut-in stands,
looked at one by one, and the pushes of units, which scan_wide_units.py finds.
Files go by SP's numbers. The
original Z and The Best have the same tracks at the places named here."""

import csv
import json
from collections import defaultdict, namedtuple
from dataclasses import dataclass, field, replace

import numpy as np

from script_assets import DOC, EDITION, sp_number, sp_numbers
from wide_player import HALF169

HOLD, DRAWN = 0, 1  # what goes on: the last line drawn out, or the whole picture drawn wider

# How one picture goes on.
LEAVE = "leave"      # not at all: it ends in the frame
SURE = "sure"        # it is cut in a few frames and whole in most: in those few
OVER = "over"        # from its left edge too, which 4:3 shows once it slides in
OVER_RIGHT = "over right"  # the same from its right edge
STRETCH = "stretch"  # by being drawn as wide as 16:9
GROWN = "grown"      # by being drawn a little larger, each axis by what its sides lack: a turned backdrop of streaks, where pieces
#                      at its sides and corners take more room than the file has
FAN = "fan"          # light that spreads from the middle: outwards, in rays
FAR = "far"          # wide enough in the full screen, where a few clocks do not see it: what 0.8 needs
VEIL = "veil"        # as far as the drawn sides that its alpha shows
Again = namedtuple("Again", "whole parts less clocks cover", defaults=((0, 0), None, ()))  # by parts of itself, where it shows `whole`: [(from, to)], all four
#                      boxes x, y, width, height in its texture. less: 16:9 shows the picture itself without so many columns
#                      at its left and right, where its box takes in a neighbour on the sheet.
#                      clocks: limit the additions when another pose uses the same texture.
#                      cover: sides of each part to extend by a subpixel over its neighbour.
Aside = namedtuple("Aside", "x clocks", defaults=(range(1 << 15),))  # 16:9 has it this many scene units further right, at these clocks
Links = namedtuple("Links", "reach left clear", defaults=(False, 0))  # a chain goes on at its right end, or its left, as it is drawn itself, by its last links there: {clock: lines}, a multiple of a link's; clear: so many lines at that end show nothing
Tail = namedtuple("Tail", "rows")  # the last piece of a picture goes on where it ends: wide-tails.json, by make_wide_tails.py
Longer = namedtuple("Longer", "by clocks fixed", defaults=(range(1 << 15), 1))  # a ray that ends in a brush stroke at its left, or a
#                      plain blade: this many times as long at these clocks, from the end that stays (a side, as in Ends)

# {side as drawn (0 left, 1 right, 2 top, 3 bottom): (HOLD, DRAWN or None, lines)}: whatever the rules say it goes on so
# (None: it ends) from this many lines before its end, for the last are darker, half clear or empty. cut: 16:9 does not
# show those lines of the picture itself either. over: also where what goes on begins within 4:3's part. clocks: only then.
Ends = namedtuple("Ends", "sides cut over clocks", defaults=(True, False, range(1 << 15)))
# A transparent rim can lie beyond 4:3 while the last *painted* line ends
# at its border. Per (clock, side), extend the adjacent band by this many
# texels at full size and at 0.8, skipping this much of the transparent rim.
# sure keeps the SURE rule for the earlier poses of this same track.
# along limits the extension to a corner. Split off the existing band
# on this side first, then continue only that band in the other axis.
Bands = namedtuple("Bands", "widths sure along", defaults=(False, None))
RepeatEnd = namedtuple("RepeatEnd", "clocks pitch count")  # overlapping links, along the picture's local y (pitch below 0: up)
WrapAt = namedtuple("WrapAt", "clocks")  # GS wrap across only part of a rotated quad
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
    pans: dict = field(default_factory=dict)  # {(bank, sequence): {clock: units to the right}}: the camera stands aside
    #                       by so much, in between by straight lines, so that what it brings in past 4:3 stays out of 16:9 too
    held: bool = False    # no nodes for pictures in slices: their last line is held, however uneven
    whole: bool = False   # measured as in need of an enlargement, but no frame shows a cut
    # A mounted unit that needs to go farther out between two moves.
    # (bank, sequence, track): {original key time: extra GS units}.
    unit_slides: dict = field(default_factory=dict)
    loops: dict = field(default_factory=dict)  # child: {camera: (last still clock, step in local x, first absent clock)}
    loop_starts: dict = field(default_factory=dict)  # (bank, child, parent track): {camera: first clock to draw}
    # (bank, index): {track or None for the whole part: local clocks}.
    offstage: dict = field(default_factory=dict)
    outgoing: dict = field(default_factory=dict)  # camera: child ticks during the outgoing wipe
    compact_holds: bool = False
    compact_ground: bool = False
    strip_cuts: dict = field(default_factory=dict)  # drawing: rows or columns to avoid a T junction
    strip_guard: tuple = ()  # only when a drawing cannot fit in full-height columns
    guard_clocks: dict = field(default_factory=dict)  # (drawing, side) -> clocks of a rounding crack
    tail_guard: tuple = ()  # reviewed diagonal joins in a chain
    ray_cover: dict = field(default_factory=dict)  # per-clock guard on an opaque strip
    shared_cuts: tuple = ()  # frame the two axes together, even if part of a band goes out of sight


def each(how, bank, sequence, *tracks):
    return {(bank, sequence, track): how for track in tracks}


def slash(*pairs):
    # First the destination-alpha stencil is short at the upper right,
    # then the paint itself at the left, two clocks apiece.
    tracks = {}
    for sq, paint in pairs:
        tracks[2, sq, paint + 1] = Bands({(t, 0): (25, 43, 0, 12) for t in (44, 45)})
        tracks[2, sq, paint] = Bands({(t, 1): (12, 25, 0, 7) for t in (56, 57)})
    return Case(tracks)


def sliding_gun():
    # The gun is already covered on 88..91. On the way out its narrow
    # right edge becomes visible again for two clocks, more so at 0.8.
    barrel = Bands({(92, 1): (12, 54, 0, 18), (93, 1): (5, 47, 0, 18)}, sure=True)
    return Case(each(SURE, 2, 4, 67) | each(barrel, 2, 8, 69))


def lightning():
    # Two bolts per view. On the last clock of the first bolt the
    # transparent tail rotates past the old border. Stretching the
    # bright interior there gives a solid column for one clock.
    last = Ends({3: (None, 0)}, clocks=(130, 211))
    tracks = {}
    for sq, first in enumerate((89, 82, 83, 49, 44, 47), 1):
        tracks[2, sq, first] = last
        tracks[2, sq, first + 2] = LEAVE
    return Case(tracks)


def speed_lines():
    # The close-up enters from the right. Two diagonal stripes alternate
    # below it, sometimes ending in the lower right corner. Keep each
    # extension local to the clocks at which that particular end shows.
    def stripe(clocks):
        return Bands({(t, 2): (24, 70, 0, 12) for t in clocks})
    return Case({(2, 2, 4): Bands({(t, 1): (62, 62, 3, 21) for t in range(13)}),
                 (2, 2, 22): stripe((9, 10, 13, 14, 17, 50, 54, 58)),
                 (2, 2, 23): stripe((8, 11, 12, 15, 16, 52, 56))})


def twin_rays():
    # Both cores start near a flare beyond 4:3. Even the more distant
    # views show the flare at 0.8. Two cameras see the far ends too.
    tracks, lit = {}, range(14, 90)
    for sq, first in ((1, 15), (2, 4), (3, 15), (5, 16), (6, 5), (7, 16), (9, 16), (10, 16), (11, 16)):
        through = sq in (2, 6)
        sides = (0, 1) if through else (1,)
        for ray in (first, first + 5):
            tracks[2, sq, ray] = Bands({(t, side): (66, 66, 6, 10) for t in lit for side in sides})
            tracks[2, sq, ray + 2] = Aside(288, lit)
            if ray == first or not through:
                tracks[2, sq, ray + 3] = Aside(288, lit)
    return Case(tracks)


COUNTER = Case(each(OVER, 7, 0, 10, 110, 127, 132, 135), longer=True)
# Both angles show the same forearm against the translucent dialogue panel.
FOREARM = Again((408, 400, 104, 112), [
    ((427, 463, 65, 40), (412, 503, 30, 20)),
    ((408, 466, 35, 27), (380, 492, 37, 34)),
])
# The illuminated forearm and its sloping highlight are independent.
# Repeating the whole highlight would light the sky behind the head.
LIT_ARM = Case({
    (7, 0, 12): Again((416, 232, 64, 56), [
        ((416, 232, 25, 54), (416 - i * 25, 232 + i * 11, 25, 54)) for i in (1, 2, 3)
    ], clocks=range(4, 13)),
    (7, 0, 13): Again((408, 176, 88, 40), [
        ((408, 176, 32, 32), (386, 143, 37, 33)),
        ((408, 176, 20, 20), (386, 176, 22, 20)),
    ], clocks=range(4, 13)),
})
# A hook on a chain: once the hook has left, the chain ends at the border.
HOOK = Case({(3, 0, 25): Links({78: 32} | dict.fromkeys(range(79, 131), 112)),
             (3, 3, 58): Links({88: 32} | dict.fromkeys(range(89, 131), 112)),
             (2, 10, 47): Links(dict.fromkeys(range(88, 116), 112))})
def sleeve_join(clock, role):
    # At 18 the first strip shares the outline with the original. Adjust
    # its span instead. At 22 a smaller step preserves the highlight.
    if (role == 0 and clock == 18) or (role == 5 and clock == 26):
        return None
    if role == 0 and clock == 22:
        return "left", 48
    return "left", 24


def panel_join(clock, role):
    # As the panel swings up, the lit rim runs along its lower edge.
    if clock in (31, 33, 38, 39):
        return "left", 36
    return ("right", 16) if clock >= 30 and role else ("left", 24)


CASES = {
    # On the finishing blow a triangular portrait enters from the right.
    # Its far backing flashes on the left for one clock in both terrains.
    ("TWP", 499): Case({
        (2, j, k): Ends({0: (None, 0)}, clocks=(310,)) for j, k in ((6, 174), (13, 175))
    }),
    ("TRICMN", 3): Case(compact_ground=True),  # a single displaced clock in a 170-clock hold
    # The arm that comes for the fist ends at 4:3's border: more of its plates, up and out of the picture.
    ("TWP", 11): Case({(2, 2, 124): RepeatEnd(range(183, 215), -46, 3)}),
    ("TWP", 54): Case(each(Ends({0: (HOLD, 0)}, False, clocks=range(5)), 3, 4, 2, 3, 6, 9, 12)  # light that flies in
                      | each(Ends({0: (HOLD, 0)}), 3, 1, 75, 79, 92, 96)  # the beam's light: a bar where it lay twice
                      | {(3, seq, track): Ends({0: (HOLD, 0)}) for seq in (2, 7, 8) for track in (86, 90, 94, 98)}),
    ("TWP", 75): Case(each(LEAVE, 2, 5, 38, 40)),  # a room in space: its walls end there
    ("TWP", 76): Case(trim=True),
    # The upper right of his face's box has a third of an emblem that lies beside it on the sheet.
    **{("TWP", n): Case(speed_lines().tracks | {(2, 4, 11): Again((0, 0, 328, 256), [((297, 110, 31, 146), (297, 110, 31, 146))], (0, 31))})
       for n in (82, 100, 118)},
    # The long sabre: after the thrust its guard, and in the third view the hand, stop past the right
    # border, and its tip past the left one. 4:3 has nothing but the blade there.
    ("TWP", 80): Case({(2, sq, 36): Longer(1.245, range(187, 201), 3) for sq in (0, 2)} |
                      {(2, 3, 4): Longer(1.1, range(21, 60), 0)}, strip_cuts={"twp0080-0514-232-0": "height"}),
    ("TWP", 87): Case(each(Ends({0: (DRAWN, 1)}), 2, 3, 2) | each(Ends({0: (DRAWN, 1)}), 2, 4, 2)
                       | each(Ends({1: (DRAWN, 3)}), 3, 0, 173)),
    ("TWP", 110): Case(each(LEAVE, 2, 9, 13, 17), trim=True),  # a beam that has a tail as drawn
    ("TWP", 68): Case(each(WRAPS, 3, 10, 26) | each(WRAPS, 3, 12, 26)),
    ("TWP", 116): Case(each(Ends({2: (DRAWN, 4)}, False), 2, 3, 3)),
    ("TWP", 158): Case({(2, 0, 58): Ends({0: (HOLD, 1)}, clocks=range(98, 1 << 15), over=True)}  # before, the arm is not there yet
                        | {(2, sq, track): Ends({1: (HOLD, 14)}, over=True)
                        for sq in range(1, 13) for track in ((58, 65, 66) if sq < 5 else (12, 19, 20))}),
    ("TWP", 205): Case({(2, sq, track): Links(dict.fromkeys(range(22, last), 112))  # feelers cut off, at the right
                        for sq, track, last in ((2, 17, 70), (3, 11, 54), (4, 11, 35), (5, 18, 70), (6, 7, 58), (6, 11, 54), (10, 12, 54), (11, 12, 35))}
                       | {(2, sq, track): Links(dict.fromkeys(range(57, 68), 112), left=True, clear=8) for sq in (0, 8) for track in (18, 22, 43, 56)}),
    # The mouth over the third helmet ends in lines that are not the helmet's.
    ("TWP", 305): Case({(3, 6, 12): Ends({1: (None, 30)})}),
    # A chain that does not reach the fist. From then on it hangs loose: wide-tails.csv.
    ("TWP", 327): Case({(3, sq, track): Links(dict.fromkeys(range(at, last), 48), left=True)
                        for sq, track, at, last in ((3, 7, 33, 68), (4, 6, 14, 49), (5, 6, 14, 49))}),
    ("TWP", 229): Case(each(Ends({0: (DRAWN, 0)}), 3, 2, 13)),
    ("TWP", 252): Case(each(Ends({2: (HOLD, 1)}, over=True), 2, 7, 162) | each(Ends({2: (HOLD, 1)}), 2, 6, 70, 74)),
    ("TWP", 226): Case(each(Ends({0: (DRAWN, 9), 1: (DRAWN, 9)}), 2, 8, 75), trim=True),
    # The target shadow is still sliding between keys. Subdividing
    # this interval perturbs the 4:3 transform, so use those keys only.
    ("TWP", 227): Case(unit_slides={(2, 0, 34): {67: 0, 73: -42, 89: 0}}),
    # The GS wraps a corner of the sky, then the far end of the flash back
    # into the right margin. The regular extension resumes at clock 36.
    ("TWP", 348): Case({(2, 3, 3): WrapAt(range(33, 34)), (2, 3, 149): WrapAt(range(33, 36))}),
    ("TWP", 356): twin_rays(),
    # The broad target is stationary beyond the right until the return.
    # Wait for the pan at 96. An earlier start cuts into the moving ship.
    ("TWP", 408): Case(trim=True, unit_slides={
        (2, 3, 53): {77: 0, 95: 0, 99: 202, 120: 228, 159: 228, 164: 206, 170: 0}}),
    # The same squad member appears several times, even on opposite
    # sides. While all its instances are outside 4:3, hold back the
    # drawing on its own clock. The shadows are on the scene clock.
    ("TWP", 416): Case(offstage={
        (4, 1): {None: range(55, 67)}, (4, 3): {None: range(11)},
        (4, 4): {None: range(14)}, (4, 6): {None: range(11)},
        **{(2, i): {6: range(12), 8: range(15)} for i in (1, 2, 3, 9, 10, 11)},
    }),
    # Moving the nose clear uncovers the exhaust that was behind it.
    # The five-clock jet also plays in close-ups, so only the nine
    # entering views get the delay. At clock 10 it is back in phase.
    ("TWP", 437): Case(split=tuple(((2, j), (3, 1)) for j in (1, 2, 3, 5, 6, 7, 9, 10, 11)),
                       loop_starts={(3, 2, 0): {(2, j): 10 for j in (1, 2, 3, 5, 6, 7, 9, 10, 11)}}),
    ("TWP", 464): Case(each(Ends({1: (DRAWN, 0)}), 2, 0, 55)),
    # The two bright spokes stop at a transparent rim. The second pose
    # turns the same picture a quarter turn, exchanging the axes.
    ("TWP", 469): Case(each(Bands({(259, 0): (2, 10, 4, 3), (259, 1): (1, 9, 4, 3),
                                  (260, 2): (1, 8, 7, 3), (260, 3): (8, 15, 3, 3)}), 2, 8, 170)),
    ("TWP", 476): slash((3, 75), (4, 52), (5, 53), (6, 75)),
    ("TWP", 475): Case(each(Ends({0: (DRAWN, 0)}), 2, 2, 45)),
    ("TWP", 486): Case(each(Ends({0: (HOLD, 0)}), 2, 10, 3) | each(Ends({0: (HOLD, 0)}), 2, 17, 8) | each(Ends({0: (HOLD, 0)}), 2, 18, 8)
                       | each(Ends({0: (HOLD, 7)}, False, True, range(19, 21)), 2, 9, 5)  # the slash, cut off for two clocks
                       | each(Ends({2: (HOLD, 0), 3: (HOLD, 0)}), 2, 9, 6)  # no seam across: enlarged, the alpha it sets drew a line there
                       | each(Ends({1: (HOLD, 0)}), 2, 14, 43)),
    ("TWP", 489): Case({(2, sq, track): LEAVE for sq, track in ((15, 38), (16, 37), (17, 38), (18, 37))}),  # the small gun
    ("TWP", 492): Case(each(Ends({0: (DRAWN, 0)}), 2, 2, 47)),
    ("TWP", 493): slash((2, 74), (3, 75), (4, 52), (5, 53)),
    ("TWP", 485): Case(each(Ends({0: (DRAWN, 0)}), 2, 1, 6), trim=True),
    ("TWP", 494): Case(each(LEAVE, 2, 4, 27)),  # its mask has another blade past the 4:3 border
    ("TWP", 478): Case(each(LEAVE, 2, 0, 43) | each(LEAVE, 2, 10, 18)),  # the end of a jet, before the drill that has it
    ("TWP", 506): Case(each(Ends({0: (DRAWN, 0)}), 2, 7, 10) | each(Ends({0: (HOLD, 0)}), 2, 4, 54) | each(Ends({0: (HOLD, 0)}), 2, 10, 50)),
    ("TWP", 481): Case(each(Ends({0: (HOLD, 3), 1: (HOLD, 3)}), 2, 5, 7)),
    ("TWP", 89): Case(held=True),  # no room for the slices of the scenes at 0.8; the held line leaves no gap
    ("TWP", 107): Case(held=True),
    ("TWP", 123): Case(held=True),
    ("TWP", 514): Case(held=True),
    ("TWP", 524): Case(each(Ends({1: (DRAWN, 3)}), 2, 0, 157),
                       strip_cuts={"twp0524-030c-360-0": "height"}),
    **{("TWP", n): Case(tail_guard=((2, 12, 3), (2, 12, 18))) for n in (570, 573, 576)},
    # A face whose hair is drawn as far as 16:9 goes.
    ("TWP", 532): Case(each(LEAVE, 2, 0, 66) | each(LEAVE, 2, 5, 65)),
    ("TWP", 536): Case(each(LEAVE, 2, 0, 67) | each(LEAVE, 2, 5, 66)),
    ("TWP", 562): Case(each(Aside(80, range(120, 170)), 2, 3, 3, 4)),  # white panels that wait there for their turn
    ("TWP", 581): Case(each(OVER_RIGHT, 2, 0, 169)),
    # The coloured backdrop continues moving before the wipe covers the left margin.
    ("TWP", 595): Case(outgoing={(2, 0): 6, (2, 9): 6}),
    ("TWP", 606): Case(each(LEAVE, 5, 12, 4, 11)),  # bars of light, whole by themselves
    ("TWP", 619): Case(each(LEAVE, 5, 12, 4, 11)),
    ("TWP", 124): Case(each(LEAVE, 2, 3, 4, 8, 10)),  # a face whose hair the disc has on both sides
    ("TWP", 365): Case(each(LEAVE, 2, 0, 130, 153)),  # a sight of lines, whole as drawn
    ("TWP", 387): Case(each(LEAVE, 2, 8, 120, 143)),
    ("TWP", 395): Case(each(LEAVE, 2, 0, 142, 165)),
    ("TWP", 513): lightning(),
    # Shots with a tail that ends in sight.
    ("TWP", 564): Case({(2, seq, track): LEAVE for seqs, track in (
        ((1, 6, 11), 213), ((2, 7), 202), ((3, 8, 13), 211), ((4, 9), 139), ((12, 14), 159)) for seq in seqs}),
    ("TWP", 565): Case({(2, 2, 60): LEAVE, (2, 3, 5): LEAVE, (2, 8, 92): LEAVE}),
    ("TWP", 657): Case(each(LEAVE, 2, 1, *range(147, 157))),  # streaks that end in a line of their own grey
    # The speed line is clear of the view for all three clocks. At
    # 164 its far vertex crosses the GS limit and draws through the scene.
    ("TWP", 940): Case({**each(LEAVE, 2, 4, 52, 56), (2, 4, 58): WrapAt(range(164, 165))}),
    # The first pose of this TRI beam is out of view in every role.
    # Slicing it sends a thin white line back over the lower right at
    # the GS limit. Leave the following visible sweep intact.
    ("TWP", 701): Case(offstage={(3, 4): {4: (0,)}}),
    ("TWP", 631): Case(each(OVER_RIGHT, 2, 4, 116)),
    ("TWP", 658): Case(each(Ends({2: (DRAWN, 0)}), 2, 3, 165)),
    ("TWP", 633): Case(each(LEAVE, 2, 17, 104)),  # rays: their side in blocks
    # While the beams fan out the camera drifts toward the machine that sends them, which 4:3 never shows.
    ("TWP", 659): Case(pans={(2, 1): {849: 0, 862: -52, 874: -90, 886: -104, 910: -122, 935: -142, 936: 0}}),
    # Both bodies of the speaking pilot end at the 4:3 border, in the dark.
    # A cable over each arm goes on down: the left one (32) has one more piece, whose end goes on in both.
    ("TCI", 32): Case({(7, 0, track): Again((360, 192, 152, 88), [((296, 256, 64, 72), (491, 273, 64, 72))][:track == 29]
                                            + [((320, 264, 32, 52), (515 + 32 * k, 281 + 34 * k, 32, 52)) for k in (1, 2)],
                                            cover=((),) * (2 if track == 29 else 1) + (("left",),)) for track in (29, 32)},
                      strip_cuts={"tci0032-0004-359-287": "height"},
                      guard_clocks={("tci0032-0004-296-256", "right"): (40,)},
                      ray_cover={(7, 0, 42): sleeve_join, (7, 0, 22): panel_join}),
    # The collar, at both ends, once the view is wide.
    **{("TCI", n): Case({(7, 0, 142): Ends({1: (HOLD, 1)}, cut=False), (7, 0, 143): Ends({0: (HOLD, 1)}, cut=False)}) for n in (100, 101)},
    ("TWP", 48): Case({(2, sq, 37): Ends({1: (HOLD, 3)}, clocks=range(44, 54)) for sq in (2, 6)}),
    ("TWP", 484): Case({(2, 1, 97): Ends({0: (HOLD, 1), 1: (HOLD, 1)})}),  # its ghost, large, before the cut
    ("TWP", 512): Case({(2, 0, track): Longer(None, {13: (1.2, 1), 14: (1.2, 1), 22: (1.3, 0), 23: (1.1, 0), 24: (1.1, 0)}) for track in (9, 19)}),
    ("TWP", 643): Case({(2, 5, 74): Longer(1.06, range(15, 21), 3), (2, 9, 74): Longer(1.06, range(15, 21), 3)}),
    ("TWP", 720): Case({(2, sq, 82): Ends({1: (HOLD, 5)}) for sq in (0, 4, 8)}),
    # The eight cameras of this attack wait on a 175-clock key.
    # SP has a second, stationary copy of a ground track in cameras 5..8.
    # Keep both ends, so the extra keys fit without re-baking unrelated pictures.
    ("TWP", 660): Case(compact_holds=True, compact_ground=EDITION == "sp"),
    ("TWP", 663): Case({(2, sq, 4): Ends({0: (HOLD, 4), 3: (HOLD, 4)}, over=True, clocks=range(44, 66)) for sq in (5, 6)}, trim=True),
    # It lies out of the GS's range and past 16:9's border; a half of it would come in again.
    ("TWP", 665): Case(each(LEAVE, 2, 2, 79) | each(LEAVE, 2, 8, 79)),
    ("TWP", 679): Case(each(Ends({0: (DRAWN, 5), 1: (DRAWN, 5)}), 2, 1, 205) | each(LEAVE, 2, 0, 159), trim=True),  # dust on the ground
    ("TWP", 688): Case(each(Ends({0: (DRAWN, 5), 1: (DRAWN, 5)}), 2, 1, 205) | each(LEAVE, 2, 0, 131), trim=True),
    # The left of the talking pilot ends behind the original border.
    # Carry the speed lines and their oblique mask together for the full loop.
    ("TWP", 680): Case({
        (2, 3, 17): Ends({0: (None, 0), 1: (None, 3), 2: (None, 0), 3: (None, 0)}),
        (3, 15, 2): Ends({0: (HOLD, 0)}),
        (3, 15, 6): Ends({0: (HOLD, 0), 3: (HOLD, 0)}, over=True),
    }),
    ("TWP", 160): Case(each(LEAVE, 3, 0, 44)),  # the arm of the black machine
    ("TWP", 161): Case(each(SURE, 2, 3, 67, 68)),
    ("TWP", 187): Case(each(Ends({1: (DRAWN, 0)}, cut=False), 2, 5, 37) | each(Ends({1: (DRAWN, 0)}, cut=False), 2, 10, 37)),  # clouds that shake: not on some clocks only
    ("TWP", 194): Case(each(LEAVE, 3, 0, 44)),
    ("TWP", 72): Case(each(Ends({2: (HOLD, 2)}, over=True), 2, 12, 7) | each(Ends({2: (HOLD, 2)}, over=True), 3, 5, 3)),  # the corner of a turning band
    ("TWP", 201): Case(each(MASKED, 2, 1, 6) | each(MASKED, 2, 7, 6)),
    ("TWP", 232): Case(split=(((2, 9), (3, 3)),)),
    ("TWP", 246): Case(each(WRAPS, 2, 2, 104, 105)),
    ("TWP", 277): Case(each(WRAPS, 2, 1, 23) | each(WRAPS, 2, 2, 18) | each(WRAPS, 2, 3, 22), split=(((3, 1), (4, 3)),)),
    ("TWP", 278): Case(each(VEIL, 3, 10, *(k + i for k in (15, 37, 58, 89, 110, 131) for i in range(3)))),
    ("TWP", 347): Case(low=True),
    ("TWP", 482): Case(each(Ends({1: (HOLD, 45)}, clocks=range(60, 200)), 2, 2, 13)  # before: the drill, whole as it turns
                       | {(2, seq, track): Ends({1: (HOLD, 1)}) for seq, track in ((7, 30), (10, 30), (13, 30), (15, 25), (16, 30), (17, 30), (18, 30))}),  # one glow of two
    ("TWP", 735): Case(each(Ends({1: (HOLD, 0)}), 3, 1, 2, 3, 4, 5)),
    **{("TWP", n): Case(each(Ends({1: (HOLD, 64)}), 3, 6, 3)) for n in (1242, 1245)},
    # Faint slivers, seen for a few frames. In a split turn of 143 or 793 with 151, or 122 with 639, there are no
    # nodes for them.
    ("TWP", 122): Case(each(LEAVE, 2, 1, 59)),
    ("TWP", 143): Case(each(LEAVE, 2, 1, 126, 150)),
    ("TWP", 151): Case(each(LEAVE, 2, 1, 7)),
    # The tip on the left is only two scanlines high on a large target.
    ("TWP", 756): Case(unit_slides={
        (2, j, 7 if j in (2, 13) else 5): {15: 0, 16: -132, 48: -132, 53: 0}
        for j in (2, 6, 10, 13, 14)}),
    ("TWP", 793): Case(each(LEAVE, 2, 1, 37, 39, 40, 44, 47, 58, 59, 65, 66)
                       | each(LEAVE, 2, 5, 37, 39, 40, 44, 45, 47, 58, 59, 65, 66)
                       | each(LEAVE, 2, 9, 30, 37, 39, 40, 44, 45, 47, 58, 59, 65, 66, 67)),
    ("TWP", 466): Case({(2, sq, 5): FAN for sq in (1, 2, 7, 8)}),
    ("TWP", 449): Case(each(MASKED, 2, 10, 42, 58, 66)),
    ("TWP", 528): Case(each(Longer(1.6), 3, 2, *range(2, 44))),
    # Ten views share these two entries. The craft hovers in
    # the new margin for eleven clocks before the approach starts, and
    # its flame stops there again once it is gone.
    **{("TWP", n): Case(offstage={(3, 7): {None: [*range(11), *range(170, 200)]}, (3, 9): {None: range(11)}})
       for n in (541, 544, 547)},
    ("TWP", 572): Case({(2, sq, 15): WRAPS for sq in range(1, 6)}),
    ("TWP", 632): Case(low=True),
    # Three superimposed layers per ray. Use one band wide enough
    # to reach the more distant 0.8 border within the scale limit.
    ("TWP", 703): Case(each(Bands({(t, 1): (124, 124, 12, 22) for t in range(15, 70)}),
                            3, 2, 46, 47, 48, 53, 54, 55, 60, 61, 62)),
    ("TWP", 713): sliding_gun(),
    ("TWP", 717): sliding_gun(),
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
    # The black backings travel with the foreground. Extending them to
    # the edge leaves a streak on the way in and again on the way out.
    ("TWP", 889): Case(each(LEAVE, 3, 2, 23)),
    ("TWP", 894): Case({(3, 2, 22): LEAVE, (3, 3, 18): LEAVE, (3, 4, 18): LEAVE}),
    # Only the last two clocks of this child cover the moving display lines.
    ("TWP", 919): Case(each(Ends({i: (None, 0) for i in range(4)}, clocks=(161, 162)), 3, 6, 2)),
    ("TWP", 986): Case(each(SURE, 2, 0, 42)),
    # The full Iron Gear pose jumps to the right at the cut to the
    # gun on its foot. The arm, aerial and raised foot survive there
    # until the pan at 178. In two views the arm hides the next layer
    # of the old pose, so take the pieces behind it away together.
    **{("TWP", n): Case(offstage={
        (2, j): {t: range(91, 178) for t in (7, 9, 10, 11, 12, 15, 16, 17, 18, 29, 30, 31, 32, 33, 34, 35, 36)}
        for j in (9, 10, 11, 12)
    }) for n in (1007, 1082)},
    ("TWP", 1036): HOOK, ("TWP", 1039): HOOK,
    ("TWP", 1044): Case(each(Ends({0: (HOLD, 1)}), 2, 4, 70)),  # a flash whose first line is clear
    # Camera 0 stops at 173. The moving sky (3,0) continues from 127
    # through 133 before the wipe closes, including both fields per pose.
    ("TWP", 953): Case(outgoing={(2, 0): 6}),
    # The thrusters loop every four clocks. Continue their exit in the
    # clock of each camera instead of moving every occurrence of the flame.
    # The nose and exhaust sit beyond 4:3 before the approach.
    # The same layers surround the nose in all nine affected views.
    ("TWP", 937): Case(offstage={
        (2, j): {nose + i: range(11) for i in (-18, -17, -15, -13, -3, -2, -1, 0, 6, 11, 13)}
        for j, nose in ((1, 79), (2, 105), (3, 80), (6, 103), (7, 105), (8, 77), (9, 79), (10, 78), (11, 80))
    }, loops={(3, 4): {
        **{(2, i): (129, -65, 135) for i in (0, 4, 5)},
        **{(2, i): (182, -36, 188) for i in (2, 6, 7)},
        **{(2, i): (154, 0, 154) for i in (1, 8, 9)},  # no exit in these views
        **{(2, i): (196, 0, 196) for i in (3, 10, 11)},
    }}),
    # The upper jet starts before the craft. Leave camera 10's
    # interrupted loop on its original group, and keep the same phase
    # in both uninterrupted views once the craft arrives.
    ("TWP", 976): Case(split=(((2, 9), (3, 6)), ((2, 11), (3, 6))),
                       loop_starts={(3, 10, 11): {(2, 9): 17, (2, 11): 17}}),
    # The neck uses the same overlapping link from different angles.
    # At 0.8 its end can be another 89 texels from the visible edge.
    ("TWP", 1099): Case({(3, 3, 2): RepeatEnd(range(6, 34), 11, 9)}
                        | {(2, sq, 15): FAR for sq in (3, 4, 5, 12, 13, 14)}
                        | {(3, 4, track): Links(dict.fromkeys(range(at, at + 62), 40), clear=8) for track, at in ((2, 6), (13, 7))}),  # a cord cut off
    # The original child is parked above the pilot view until it
    # returns on local clock 160. Camera 3 uses its own copy.
    ("TWP", 1126): Case(split=(((2, 3), (3, 0)),),
                       offstage={(3, 0): {t: range(129, 160) for t in (2, 4, 6, 21, 29, 30, 31, 38)}}),
    # Only the six farther angles see the second nose waiting before it flies.
    ("TWP", 1133): Case(split=tuple(((2, seq), (3, 0)) for seq in (4, 7, 8, 11, 12, 15))),
    ("TWP", 1139): Case(split=(((2, 3), (3, 0)),),
                       offstage={(3, 0): {t: range(129, 160) for t in (2, 4, 6, 21, 29, 30, 31, 38)}}),
    # The tip of a large target (TRB 331) waits on the left for over
    # 100 clocks. Only move it during the departure, hold and return.
    ("TWP", 1198): Case({(3, k, 14): LEAVE for k in (1, 2, 3)}, unit_slides={
        (2, j, 6 if j == 11 else 8): {
            27: 0, 33: -290, end - 8: -290, end: -290, end + 4: -166, end + 8: 0,
        } for j in range(3, 12) for end in (133 if j >= 9 else 135,)
    } | {
        # Use the original shadow keys. Splitting at clock 32 also
        # changes the rounding of the motion in the narrow picture.
        (2, j, 5): {27: 0, 33: -232, end - 8: -232, end: -232,
                    end + 4: -215 if j in (6, 8) else -168, end + 8: 0}
        for j in (3, 5, 6, 8, 9, 10) for end in (133 if j >= 9 else 135,)
    }),
    # All three views stop the rockets beyond the left edge. After
    # the flash the thrust and sparks otherwise stay in place until
    # the cut. The first camera has one fewer track before this group.
    # The second also has a generated strip on its upper streak.
    ("TWP", 1221): Case({
        (2, 1, 142): Ends({side: (None, 0) for side in range(4)}, clocks=range(114, 134)),
    }, offstage={
        (2, j): {tr + int(j != 0): range(114, 134)
                 for tr in (116, 117, *range(120, 127), 128, 129, 130, 135, 136, *range(139, 146),
                            *range(158, 164), 166, 167, 168, 185, 193, 212, 215, 216, 217, 219, 220)}
        for j in range(3)
    }),
    # A panel's edge held out for a few clocks where it lies past 4:3 already.
    ("TWP", 1118): Case(each(LEAVE, 2, 0, 64, 66) | each(LEAVE, 2, 1, 61, 63) | each(LEAVE, 2, 2, 61, 63), split=(((2, 0), (3, 2)),)),
    ("TWP", 1230): Case(each(LEAVE, 2, 0, 52)),  # firelight has its own moving background
    # The diagonal flashes stop short of the lower right corner during
    # both punches. Continue the top strip of light and only the outer
    # strip of the rear plate. The two sequences can still share keys.
    ("TCI", 2): Case({
        (7, 1, 12): Bands({(t, 1): (18, 18, 0, 3) for t in range(59)}, along=2),
        (7, 2, 11): Bands({(t, 1): (18, 18, 0, 3) for t in range(59)}, along=2),
        # In the middle the streaks behind the shots lack a little at every
        # side. In pieces at sides and corners the file is 12 KB too large.
        (7, 1, 3): GROWN, (7, 2, 3): GROWN, (7, 3, 3): GROWN, (7, 3, 24): GROWN,
        (7, 0, 27): Aside(-8),  # his shoulder is drawn to 6 units short of the 16:9 border
    }, guard_clocks={("tci0002-0004-0-0", "right"): (13,)}),
    # The lettering ends within the picture. Drawing more pulls a red stripe out of the final stroke.
    ("TCI", 4): Case(each(LEAVE, 7, 0, 214, 215)),
    ("TCI", 18): Case(held=True),
    # The ladder reaches the side only at the end of the pullback. Grow
    # the outer band with the pullback. The two ceiling lights stay put.
    ("TCI", 23): Case({
        (7, 0, track): Bands({(t, side): (w, w, 0, 74)
                              for t, w in enumerate((1, 1, 1, 1, 3, 6, 12, 23, 36), 10)})
        for track, side in ((5, 0), (6, 1))
    }),
    ("TCI", 26): Case(each(STRETCH, 7, 0, 71)),  # a dark rim about the screen, round
    ("TCI", 27): COUNTER,
    ("TCI", 30): Case(each(LEAVE, 7, 0, 47, 58, 59, 65)),  # plates behind the earpiece
    ("TCI", 33): Case(each(LEAVE, 7, 0, 60)),  # a leg that comes in: its side is a wedge
    ("TCI", 34): Case(each(Bands({(21, 1): (56, 56, 0, 13)}), 7, 0, 43)),
    # In the middle of 16:9 the green hull ends a little short of both borders (one half is the other turned over).
    ("TCI", 35): Case(each(Ends({1: (HOLD, 0)}), 7, 0, 26, 42) | each(FOREARM, 7, 0, 52, 55)),
    ("TCI", 37): Case(each(Ends({1: (HOLD, 0)}), 7, 0, 27, 43) | each(FOREARM, 7, 0, 53, 56)),
    ("TCI", 39): Case(each(LEAVE, 7, 0, 112, 113),  # backgrounds under the hair
                      guard_clocks={("tci0039-0000-0-272", "bottom"): (31,)}),
    ("TCI", 41): Case(each(Again((128, 0, 160, 272), [
        ((128, 128, 35, 70), (88, 151, 40, 70)),
    ], clocks=range(34, 39)), 7, 0, 4)),
    ("TCI", 53): LIT_ARM,
    ("TCI", 55): LIT_ARM,
    ("TCI", 59): Case(each(Bands({(52, 3): (22, 22, 0, 10)}), 7, 0, 34)),
    ("TCI", 61): Case(each(Ends({2: (None, 0)}, clocks=range(39, 42)), 7, 0, 54)),
    ("TCI", 62): Case(each(Bands({(t, 3): (35, 35, 0, 4) for t in range(11, 19)}), 7, 0, 49)),
    ("TCI", 64): Case(each(LEAVE, 7, 0, 70)),  # a sleeve past the 4:3 border
    ("TCI", 66): Case(each(Ends({2: (None, 0), 3: (None, 0)}), 7, 0, 20, 21)),
    ("TCI", 67): Case(each(Ends({2: (None, 0)}, cut=False), 7, 0, 24, 25)),  # sleeves past the 4:3 border: no column up from them
    ("TCI", 69): Case(each(LEAVE, 7, 0, 26)),  # a shoulder, as TCI 33
    ("TCI", 72): Case(each(LEAVE, 7, 0, 56, 59), longer=True),  # keep the speed lines within the node budget
    ("TCI", 78): Case(each(LEAVE, 7, 0, 52)),  # white lines crossing the drill already show in full
    ("TCI", 79): Case(each(Ends({1: (None, 0)}), 7, 0, 16)),  # the red chest ends behind the black sleeve
    ("TCI", 82): Case(each(Bands({(t, 0): (92, 92, 0, 23) for t in range(14, 22)}), 7, 0, 4)),
    ("TCI", 85): Case(each(Again((264, 376, 40, 136), [
        ((264, 376, 40, 110), (224, 386, 40, 110)),
    ], clocks=range(20, 35)), 7, 0, 6)),
    ("TCI", 86): Case(each(LEAVE, 7, 0, 7)),  # the slope along the shoulder is complete behind this piece
    # Both arms end at the bottom of their sheets. Follow the slope of
    # each stripe instead of stretching its last row vertically.
    ("TCI", 94): Case({
        (7, 0, 9): Again((0, 234, 282, 182), [
            ((0, 356, 244, 60), (-60, 416, 244, 61)),
        ], clocks=range(29, 50), cover=(("top",),)),
        (7, 0, 12): Again((0, 0, 236, 229), [
            ((55, 206, 176, 23), (76, 229, 168, 26)),
        ], clocks=range(29, 50), cover=(("top",),)),
    }),
    # The upper black mask rotates past the right rim for two clocks.
    # Over a bright scene a small triangle of background comes through.
    ("TCI", 104): Case({(7, j, 107): Ends({1: (HOLD, 0)}, clocks=range(5, 7)) for j in (0, 1)}),
    # Below the badge the last three rows are transparent. The two tilted
    # layers separate along a scanline before the end of the upper one.
    # Start the upper repeat inside its flat colour, one row taller.
    ("TCI", 105): Case({
        (7, 0, k): Again((400, 200, 112, 8), [
            ((476, 200, 36, 8), (x, 200, 560 - x, h)),
        ], clocks=range(37, 56)) for k, x, h in ((89, 488, 9), (90, 512, 8))
    }, strip_cuts={"tci0104-0300-400-64": "rows"}),
    # When the cockpit shakes the flat blue backing is too short at the
    # lower left. Carry it down there and keep the previous right edge.
    ("TCI", 111): Case(each(Ends({1: (HOLD, 0)}), 7, 0, 23, 24)),  # the red light over the drawn helmet
    ("TCI", 116): Case(each(Ends({2: (None, 0)}), 7, 0, 29)),  # the panel stays behind the hair
    ("TCI", 117): Case({
        (7, s, 5): Again((0, 0, 400, 200), [
            ((0, 0, 68, 176), (8, 200, 68, 176)),
            ((352, 0, 48, 200), (400, 0, 48, 200)),
        ]) for s in (0, 1)
    }),
    ("TCI", 121): Case(each(LEAVE, 7, 0, 7, 8)),  # smoke that ends within 4:3 of itself
    ("TCI", 122): Case(strip_cuts={"tci0122-0004-0-384": "columns"}),
    ("TCI", 125): Case(each(LEAVE, 7, 0, 46)),  # a collar, as TCI 33
    ("TCI", 127): Case(each(LEAVE, 7, 0, 18)),  # the opening mask ends in a slope
    ("TCI", 134): Case(each(Bands({(t, 0): (24, 24, 0, 3) for t in range(21, 28)}), 7, 0, 28)),
    ("TCI", 139): Case(each(LEAVE, 7, 0, 9, 11, 12, 14)),  # tiles of a carpet that has its neighbours there
    ("TCI", 149): Case(each(LEAVE, 7, 0, 19, 20, 21, 22, 24, 30, 31, 33, 34, 35, 36, 37)),  # a counter on a panel
    ("TCI", 138): Case(each(LEAVE, 7, 0, 8, 10)),  # streaks that slide in: their end shows within 4:3
    ("TCI", 144): Case(each(LEAVE, 7, 0, 9, 11)),  # the same
    ("TCI", 150): Case(longer=True),  # the same, its glow: 330
    ("TCI", 151): COUNTER,
    ("TCI", 157): Case(each(Again((272, 280, 128, 56), [
        ((368, 291, 32, 21), (400, 303, 23, 46)),
        ((368, 320, 32, 10), (336, 333, 64, 12)),
    ], clocks=range(17, 27)), 7, 0, 35)),
    ("TCI", 161): Case(each(Aside(-100), 7, 0, 67)),  # a dark strip left lying past the 4:3 border
    # Continue the white shoulder, splitting at the end of its vertical shade.
    # The green sleeve on the other side has a separate drawing.
    ("TCI", 162): Case(each(Again((424, 448, 88, 64), [
        ((492, 455, 20, 15), (512, 474, 19, 38)),
        ((492, 470, 20, 11), (512, 512, 19, 27)),
        ((472, 496, 40, 13), (466, 512, 46, 22)),
    ], cover=(("left",), ("left", "top"), ("right", "top"))), 7, 0, 23)),
    # Texture placement for drawn borders. Prefer one uninterrupted edge
    # against the original layer, even when that needs a sideways slot.
    # On 50 and 155 no such slot fits. Cover only the inward edge.
    ("TCI", 19): Case(strip_cuts={"tci0019-f3ed24d1": "columns"}),
    ("TCI", 31): Case(strip_cuts={"tci0031-0001-0-0": "height", "tci0031-0004-296-0": "turn"}),
    ("TCI", 50): Case(strip_guard=("tci0050-0001-0-0",)),
    ("TCI", 65): Case(strip_cuts={"tci0065-0001-328-304": "height"}),
    ("TCI", 83): Case(strip_cuts={"tci0083-0004-0-224": "rows"}),
    ("TCI", 110): Case(strip_cuts={"tci0110-0204-256-0": "height", "tci0110-0000-40-0": "height"}),
    ("TCI", 155): Case(strip_cuts={"tci0155-0000-336-136": "height"}, strip_guard=("tci0155-0000-416-416",)),
    ("TCI", 163): Case(strip_cuts={"tci0163-0000-32-288": "height"}),
    ("TCI", 165): Case(strip_cuts={"tci0165-0200-0-344": "turn"}),
    ("TCI", 166): Case(strip_cuts={"tci0166-0400-0-344": "height"}),
    ("TCI", 170): Case(strip_cuts={"tci0170-0004-0-352": "height"}),
}
# A moving band can leave the picture before the centre does. Both must
# still split their common edge at the same positions on their return.
for member, common in {
    124: ((2, 0, 81),),
    252: ((2, 3, 28), (2, 3, 31)),
    482: tuple((2, j, 25 if j == 15 else 30) for j in (7, 10, 13, 15, 16, 17, 18)),
    537: ((2, 1, 43), (2, 2, 35), (2, 3, 35)),
}.items():
    CASES["TWP", member] = replace(CASES.get(("TWP", member), Case()), shared_cuts=common)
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


def pan(moves, clock):
    """The view of a `pans` shot."""
    return 1, float(np.interp(clock, list(moves), list(moves.values()))), 0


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
    what scan_wide_units.py found plus reviewed large-target stops."""
    def read(edition):
        out = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
        with push_table(edition).open() as f:
            for r in csv.DictReader(f):
                n, bank, sequence, track, first, last, push = (
                    int(r[k]) for k in ("file", "bank", "sequence", "track", "first", "last", "push"))
                out[r["archive"], n][bank, sequence][track].append((first, last, r["how"], push))

        def stop(n, j, track, legs):
            tracks = out["TWP", n][2, j]
            if track in tracks:
                raise ValueError(f"duplicate large-target displacement {n}/{j}/{track}")
            tracks[track] = legs

        # The same offscreen turn is present in different files on the
        # two discs, including the second camera used by a side target.
        if edition in ("sp", "original"):
            files = (1044, 1048, 1052) if edition == "sp" else (1027, 1031, 1035)
            for n in files:
                for j in (0, 1):
                    stop(n, j, 39, [(94, 96, "line", (-10, -30)), (97, 106, "all", -40),
                                    (107, 110, "line", (-32, -8))])
        if edition == "sp":
            # The 4:3 scan looks for pops. These ships slide out, stop
            # with the nose visible, then slide back in. Keep the motion
            # and clear the entire hold, including the widest target.
            for n in (607, 615, 621):
                stop(n, 8, 5, [(63, 64, "out", 174), (65, 100, "all", 174), (101, 106, "in", 174)])
            for n in (1027, 1030, 1033):
                for j in (1, 2, 3):
                    stop(n, j, 6 if j == 1 else 4, [
                        (19, 24, "out", -264), (25, 59, "all", -264), (60, 70, "in", -264)])
            # These units briefly return to the expanded strip during
            # an offscreen turn. Leave the entry and exit in motion.
            for n in (1015, 1018, 1021, 1024):
                stop(n, 1, 4, [(148, 149, "line", (15, 29)), (150, 155, "all", 44),
                               (156, 161, "line", (38, 6))])
            for n in (1027, 1030, 1033):
                for j in (0, 5):
                    stop(n, j, 5, [(69, 69, "all", -20), (70, 78, "all", -40),
                                   (79, 81, "line", (-30, -10))])
            for n in (611, 620):
                # The last scale ramp starts at 89. A displacement inside
                # it slides across the whole ramp. Start at the first
                # clock outside the original picture with constant scale.
                stop(n, 7, 8, [(119, 125, "line", (23, 161)), (126, 147, "all", 184),
                               (148, 149, "line", (123, 61))])
        return out
    return of_this_edition(read)


def picture_holds(edition):
    """Offscreen poses made of several pictures and a separate ground track.

    Return file, sequence, inclusive clocks, component tracks, x (or x and y) and ground.
    The clock is local to the camera. Never postpone a continuous entry.
    """
    if edition == "sp":
        # The shoulder hides another layer at the upper left. Release both
        # together when the charge begins. Camera 4 already clears the edge.
        for j in (0, 8):
            yield 48, j, 62, 67, (42, 43, 69, 78, 79, 80, 81, 86), -108, 5
        # Hold all three layers in each pose together through 41. Moving
        # just the blue tip leaves the neighbouring green layer visible
        # for four pixels in cameras 9 and 11. The entry from above is 42.
        for j, tracks in ((9, (22, 23, 28)), (10, (34, 35, 40)), (11, (130, 131, 136))):
            yield 535, j, 41, 41, tracks, (27, 40), None
        # The same launch in three files. The nose and its adjoining
        # piece barely move at 20. The actual flight starts at 21.
        for n in (797, 801, 805):
            for j, tracks, dx in ((1, (109, 113), 61), (2, (95, 99), 61), (3, (85, 89), 62)):
                yield n, j, 20, 20, tracks, (dx, -5), None
        # Her weapon, out of the picture at the left while that shakes.
        yield 943, 10, 335, 375, (57,), (-110, 0), None
        # The dark rim at the right of the pilot, at 4:3's border: out of the picture now that his shoulder is drawn on
        # (wide-strips.csv), red down to the corner.
        yield 943, 10, 205, 270, (102,), 200, None
        # Double Harken stays still through 280. The automatic entry ramp
        # reaches zero on that last hold, one tick before the flight at 281.
        yield 943, 13, 280, 280, (130,), (-46, 1), None

    if edition in ("sp", "original"):
        # A limb on its way up: its lower end, which 4:3 never shows, hangs from the upper left corner.
        for n in (570, 573, 576) if edition == "sp" else (560, 563, 566):
            yield n, 12, 62, 65, (18,), (0, -60), None
        # The long sabre, out along its blade: the guard and the hand once it has shot out, and the
        # point of the one that comes from the front.
        yield 80, 0, 187, 200, (35, 36), 75, None
        yield 80, 2, 187, 200, (15, 17, 34, 35, 36), (110, -19), None
        yield 80, 3, 0, 20, (4,), (90, 15), None
        # The circle behind the one in front, which begins to open past the left border once the one in front is done with it.
        yield 657 if edition == "sp" else 643, 5, 231, 240, range(6, 23), (-400, 0), None
        # The face that a wedge opens on ends short of the border until it moves.
        yield 537 if edition == "sp" else 527, 4, 210, 212, (110,), 58, None
        # At the right-hand turn the outgoing pose has a second set of
        # keys after the sampled stop. The incoming pose is on other tracks.
        first, second = (675, 684) if edition == "sp" else (658, 667)
        for j, start in ((3, 114), (4, 116), (13, 116), (14, 114)):
            tracks = range(37, 56) if j < 10 else range(26, 45)
            yield first, j, start, start + 15, tracks, 138, 4 if j < 10 else 5
        yield second, 3, 119, 134, range(36, 55), 138, 3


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
        for n, j, first, last, tracks, x, _ in picture_holds(edition):
            far = x if isinstance(x, tuple) else (x, 0)
            for track in tracks:
                clocks = out["TWP", n][2, j][track]
                for t in range(first, last + 1):
                    if t in clocks and np.hypot(*clocks[t]) > np.hypot(*far):  # a hold may only shorten the way out
                        raise ValueError(f"duplicate picture hold {edition}/{n}/{j}/{track}/{t}")
                    clocks[t] = far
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
        if edition == "sp":
            # The ground track becomes visible before its participant.
            # Release on the actor's first clock. 245 also has a parallel
            # cut with different timing. Index 6 is from the unbaked file.
            for n, scene, last in ((245, 5, 13), (151, 1, 70)):
                tracks = out["TWP", n][2, scene]
                if 6 in tracks:
                    raise ValueError(f"duplicate {n} camera {scene} shadow")
                tracks[6] = [(0, last, "line", [100, 100])]

            # The miss and hit cuts of 706 share the camera change at 61,
            # but use different keys. In cut 2 only the shadow peeks out.
            # Keep cut 3's independent actor and ground motion unchanged.
            tracks = out["TWP", 706][2, 2]
            if 4 in tracks:
                raise ValueError("duplicate 706 camera 2 shadow")
            tracks[4] = [(61, 72, "line", [100, 100])]

            # The reviewed key motion in CASES replaces the sampled
            # stop here, including the short ramp after it.
            for j in (3, 5, 6, 8, 9, 10):
                rows = out["TWP", 1198][2, j].pop(5)
                if len(rows) != 2 or rows[0][3] != [-122, -122]:
                    raise ValueError(f"unexpected 1198 shadow stop {j}")
        for n, j, first, last, _, _, ground in (hold for hold in picture_holds(edition) if hold[-1] is not None):
            moves = out["TWP", n][2, j][ground]
            if n == 48:
                if moves:
                    raise ValueError(f"unexpected 48 shadow stop {j}")
                moves.append((first, last, "line", [-135, -135]))
            else:
                # The ground stays offscreen for two clocks longer than
                # the body. Replace its return ramp, preserving the exit.
                if not moves or moves[-1] != (first + 2, first + 6, "line", [48, 10]):
                    raise ValueError(f"unexpected shadow ramp {edition}/{n}/{j}")
                moves[-1:] = [(first + 2, first + 6, "line", [76, 148]),
                              (first + 7, last, "line", [166, 166])]
        return out
    return of_this_edition(read)


def moving_shadows():
    """Additional ground movement. Retain independent stationary stops."""
    return movement_table("shadow-pushes-moving.csv", "shadow")


def returning_units():
    """Short offscreen holds between an exit and a genuine reentry."""
    return movement_table("unit-pushes-moving.csv", "role")


def movement_table(filename, column):
    """Shared scripts use the corrections for their source edition."""
    def read(edition):
        out = defaultdict(lambda: defaultdict(list))
        with (DOC / filename).open() as f:
            for row in csv.DictReader(f):
                if row["edition"] not in ("sp", "original", "best"):
                    raise ValueError(f"unknown motion edition {row}")
                if row["edition"] == edition:
                    n, j, actor, target, a, b, x, y = (
                        int(row[k]) for k in ("file", "sequence", "actor", column, "first", "last", "start", "end"))
                    participant = (target, int(row["member"])) if column == "role" else (target,)
                    out["TWP", n][2, j].append((actor, *participant, a, b, x, y))
        return out
    return of_this_edition(read)


def tails():
    """{(archive, SP's number): {(bank, sequence, track): Tail}}, with what only the original's own file has."""
    out = defaultdict(lambda: defaultdict(list))
    for name, rows in json.loads((DOC / "wide-tails.json").read_text()).items():
        edition, _, name = name.rpartition(":")
        archive, n = name.rstrip("0123456789"), int(name.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
        if edition:
            if EDITION == "sp":
                continue
            n = sp_number(archive, n)
        for bank, index, track, *row in rows:
            out[archive, n][bank, index, track].append(row)
    return {file: {track: Tail(rows) for track, rows in part.items()} for file, part in out.items()}


def parked():
    """{(archive, member): [(bank, sequence, track, first, last, alone)]}: the drawings
    of this edition's own files that push_wide_parked.py is to push."""
    out = defaultdict(list)
    with (DOC / "wide-parked.csv").open() as f:
        for r in csv.DictReader(f):
            if r["edition"] == EDITION:
                mode = {"": False, "alone": True, "exit": "exit"}[r["alone"]]
                keys = (int(r[k]) for k in ("bank", "sequence", "track", "first", "last"))
                out[r["archive"], int(r["file"])].append((*keys, mode))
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
