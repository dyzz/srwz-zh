"""Bake 16:9 into the SP battle animations and pilot cut-ins.

The new data serves both formats, and no code decides anything in the game.
Every frame of every camera sequence is posed offline and judged by the rules
of decomp/sp/wide/rules (matching/tests/wide_bake.c). What they say is laid
down as new type-0 tracks that 4:3 passes over (WIDE_OTHER in wide.h):

  pieces    what goes on past each side of a picture that ends beyond a 4:3
            border. One answer is kept per side and picture for the whole
            track. Children of the picture's node, right after it: they
            follow its place, turn, size, colour and depth, and hold only
            their own source and shape. A key hides a piece on the clocks
            where it would show inside the 4:3 window.
  a copy    of a picture that 16:9 lays elsewhere or wider; the picture
            itself is marked for 4:3 only.
  a note    how far a close-up is enlarged and moved, per clock (view_note).
  strips    what was drawn by hand past the border of the pictures listed in
            wide-strips.csv (wide_strips.py). A sequence that shows one is not
            enlarged; the other close-ups of its file still are.

wide_cases.py lists what is different in single files. bake_wide_library.py
runs it.
"""

from collections import Counter, defaultdict
from copy import copy
import ctypes as ct
import struct

import numpy as np

from wide_mounted_positions import mounted_xy
from script_assets import HEAD, parent, require, sp_number, tracks, words
from wide_cases import (CASES, FAN, FAR, GROWN, LEAVE, MASKED, OVER, OVER_RIGHT, STRETCH, SURE, VEIL, VIEWS, WRAPS, DRAWN, HOLD, Again, Aside, Case, Ends, Links, Longer,
                        Bands, RepeatEnd, Tail, WrapAt, corner_view, cutin_views, moving_shadows, pan, picture_pushes, push_at, returning_units, shadow_pushes, tails, unit_pushes)
from wide_files import block, rebuild, require_plain, require_plain_block, require_split, same_picture, split
from wide_holds import DIALOGUE, held_frames
import wide_player
from wide_player import HALF169, Inst, Scanner, archive, instances, media, tops
from wide_tracks import (ALONGX, BOX_SLIDES, DEFAULT, EXPLICIT, FLIP, HIDDEN, MODE, REVERSE, SLIDES, SPRITE, UPRIGHT,
                         WIDE, for_43, is_note, keys_at, keys_of, note, read_track, write_sequence, write_track)
import wide_strips
import wide_rays

SIDE = np.dtype([("need", "<i2"), ("state", "i1"), ("kind", "i1"), ("inset", "<i2"), ("bottom", "<i2"), ("sight", "<i2")])
DRAW = np.dtype([(n, "<i4") for n in ("handle", "track", "time", "crosses", "bin", "inst", "order", "moved")]
                + [("m", "<f4", 6), ("side", SIDE, 4), ("row", "<f4", (2, 2)), ("seen", "<f4", 2), ("view", "<f4", 3),
                   ("alpha", "<f4")])
# A frame's draws as asks() keeps them: with what the same frame asks at 0.8.
ASKED = np.dtype(DRAW.descr + [("far_side", SIDE, 4), ("far_row", "<f4", (2, 2)), ("far_seen", "<f4", 2)])
GS_MOST = 2047      # how far from the middle a corner may lie; beyond it comes in again from the other side
FAR_MOST = 2000, 1500  # and what is added is kept within, in a file without and with enlarged shots
SMALL = 0.8         # paired and split turns draw their scene at this size (scene_windows)
EDGE = np.array([HALF169, 112]) / SMALL  # what the widest scene shows, from the middle
EDGE43, EDGE169 = np.array([320, 112]), np.array([HALF169, 112])
PIECE = np.dtype([("p", SPRITE), ("chain", "<i4"), ("along", "<i4")])
FREE, SHOWN, JOINED, CLEAR, KEEP, WANT, AWAY = range(7)
ASKS = np.isin(range(7), (WANT, CLEAR, KEEP, AWAY))  # by state: whether a side goes past the 4:3 border
RAYS = 3
CHAIN = 7           # what one node of a chain scales by
MOST_ROW = 6
BAND = 1.5          # what is drawn wider next to an edge, against what is to be filled beyond it
FEW = 8             # as in wide_bake.c
MOST_DRAWN = 4      # the most of that, against the picture; more is held
NEARLY = 1.5        # what 0.8 needs besides is one with it up to here
NO_TEST = 0x10000    # b: TEST_1 lets a clear pixel through as well, and with it its depth
LID_OUT = 317        # past the 4:3 border, near enough
COMES_IN = 0.1  # of the 4:3 screen: a picture that would come in that far ends where it does
ALIKE = 1.5         # by how much more than needed, so that what follows on it is drawn as wide
PLACES = (0, -1), (1, -1), (-1, 0), (-1, 1), (0, 0), (0, 1), (1, 0), (1, 1)  # out at which end of X and Y
SKY = 11, 7  # the common pictures' sequence that no TWP plays
# What configure_store gives one script, by how many are loaded together, and
# cutin_buffer a cut-in.
ROOMS = {"TWP": (0xBC000, 0x116000, 0x1B9000, 0x261000), "TCI": (0xB3000,), "TICI": (0x14400,)}
ROOMS["TRICMN"] = ROOMS["TWP"]
PAIRED = ROOMS["TWP"][1]  # in the squad turns, the only ones that draw at SMALL: a larger script is never whole there
# One script of the largest size is loaded alone and has no cut-in, so what the
# store (0x51C400 bytes, init_sources) holds behind it lies idle.
IDLE = 0x26C000 - 0x261000
PLAIN = 1, 0, 0
REPEAT = ALONGX, REVERSE  # in mode 1: the picture repeats along that axis


class Lay(ct.Structure):
    """BakeLay"""
    _fields_ = [("n", ct.c_int)] + [(k, ct.c_void_p) for k in ("at", "r", "state", "kind", "first", "count", "pieces", "how")] + \
        [("side", ct.c_int * 2), ("over", ct.c_int), ("most", ct.c_float)]


class View(ct.Structure):
    """WideShot"""
    _fields_ = [(k, ct.c_float) for k in ("zoom", "shift", "lift", "half")] + \
        [("layer", ct.c_int), ("bin", ct.c_void_p)]


# Both ground cameras share the three participants, in the order escort,
# leader, second escort. The edges of their marks can precede an entrance
# or outlast the last visible part of a retreating unit. Leave the actor
# and the rest of each mark's motion intact.
TRI_GROUND_MOTION = {
    2: ((6, 3, 100, 100, 12, 12), (7, 4, 105, 106, -50, -50),
        (7, 4, 133, 143, -64, -64), (8, 5, 104, 104, 12, 12)),
    3: ((8, 5, 74, 74, 12, 12),),
    4: ((6, 3, 27, 27, 28, 28), (6, 3, 74, 74, 56, 56)),
}


def triple_ground_pushes(kinds, moves):
    """Move the first escort's shadow with it in TRICMN 3 cameras 0 and 4.

    Track 3 continues across the wing while track 6 leaves the screen.
    The shadow is wider than the last visible part of the escort. At 163
    it still shows on clock 83. Keep the same ramps and allow 200 for it.
    """
    require(tuple(kinds[3:9]) == (130, 130, 130, 129, 129, 129), "TRI ground participants")
    require(3 not in moves and moves.get(6) == [
        (77, 88, "out", 163), (89, 173, "all", 163), (174, 181, "in", 163),
    ], "TRI ground escort departure")
    return {**moves, 3: [(a, b, how, 200) for a, b, how, _ in moves[6]]}


def reentry_pushes(sq, moves, legs):
    """Only the named body can be displaced. Neither its shadow nor a
    neighbour on a different member should inherit these intervals.
    """
    out = dict(moves)
    used = set()
    for track, role, member, first, last, start, end in legs:
        kinds = sq.seq["kinds"]
        require(sq.seq["cam"] and 0 < track < len(kinds) and kinds[track] == 128
                and role in (0, 1) and member in (0, 1, 2), "returning actor track")
        _, p, _ = sq.place(track)
        require(sq.seq["data"][p + 4:p + 6] == bytes((role, member)), "returning actor participant")
        require(0 <= first <= last < sq.length and start * end > 0
                and (first < last or start == end), "returning actor interval")
        for t in range(first, last + 1):
            require((track, t) not in used and push_at(moves.get(track, ()), t) * start >= 0,
                    "conflicting actor displacement")
            used.add((track, t))
        out[track] = [*out.get(track, ()), (first, last, "line", (start, end))]
    return out


def moving_ground_pushes(sq, moves, legs):
    """Extend a shadow's displacement only over reviewed clocks. Keep
    stationary corrections and all motion of the actor itself intact.
    """
    out = dict(moves)
    data, kinds = sq.seq["data"], sq.seq["kinds"]
    used = set()
    for actor, shadow, a, b, x, y in legs:
        require(sq.seq["cam"] and 0 <= actor < len(kinds) and 0 < shadow < len(kinds)
                and kinds[shadow] == 130, "moving ground tracks")

        def participant(i):
            _, p, _ = sq.place(i)
            return data[p + 4:p + 6]

        owner = participant(shadow)
        if actor:
            require(kinds[actor] in (128, 129) and participant(actor) == owner, "moving ground participant")
        else:
            # Camera 0 cannot be an actor. This sentinel is for a
            # script-drawn attacker with no corresponding mounted unit.
            require(owner == bytes(2) and all(participant(i) != owner
                    for i, kind in enumerate(kinds) if kind in (128, 129)), "unexpected ground actor")
        require(0 <= a <= b < sq.length and x * y > 0 and (a < b or x == y), "moving ground leg")
        for t in range(a, b + 1):
            require((shadow, t) not in used and push_at(moves.get(shadow, ()), t) * x >= 0,
                    "conflicting ground leg")
            used.add((shadow, t))
        out[shadow] = [*out.get(shadow, ()), (a, b, "line", (x, y))]
    return out


def compact_holds(marks, original, samples):
    """Keep both ends of every bit-identical run of inserted actor or ground keys.
    Never discard a key from the disc, including a command with no motion.
    Check the immediate neighbors in the expanded timeline before dropping
    a clock. Isolated keys and both sides of each ramp stay explicit.
    """
    return [t for t in sorted(marks) if t in original
            or t - 1 not in marks or t + 1 not in marks
            or not (samples[t - 1].tobytes() == samples[t].tobytes() == samples[t + 1].tobytes())]


def scanner(tmp, name="wide_bake"):
    """Scanner over tests/wide_bake.c."""
    sc = Scanner(tmp, name)
    c = sc.c
    require((c.bake_draw_size(), c.bake_piece_size(), c.shot_view_size(), c.bake_lay_size()) ==
            (DRAW.itemsize, PIECE.itemsize, ct.sizeof(View), ct.sizeof(Lay)), "layouts")
    p, i, f, h = ct.c_void_p, ct.c_int, ct.c_float, ct.c_uint16
    c.bake_ask.argtypes = [p, i, f, f, i]
    c.bake_asked.argtypes = [p]
    c.bake_once.argtypes = [p, i, p]
    c.bake_strays.argtypes = [p, p, p, f]
    c.bake_tried.argtypes = [p, i, p, p, p, p, p, p]
    c.bake_kinds.argtypes = [p, i, p, p, p, i, p, p, p, p, p, p, p]
    c.bake_tracks.argtypes = [p, i, p]
    c.bake_ready.argtypes = [p, i, i, i, i, i, p, p, p, p]
    c.bake_decide.argtypes = [p, i, p, i, i, p]
    c.bake_widen.argtypes = [p, i, p, i, p, i]
    c.bake_states.argtypes = [p, p, i, p, p]
    c.bake_halved.argtypes = [p, p, i, p, p, p, i, i, f, p]
    c.bake_copy.argtypes = [p]
    c.bake_copies.argtypes = [p, i]
    c.step_view.argtypes = [p, i, f, i]
    c.node_matrix.argtypes = [p, i, f, i, i, p]
    c.sample_key.argtypes = [p, p, h, h, h, p]
    return sc


class Sequence(wide_player.Sequence):
    """What is known of one sequence while its pieces are made."""

    def place(self, track):
        """(its number without the camera, where it begins and ends)"""
        q, cam = self.seq, self.seq["cam"]
        return next(at for at in tracks(q["data"], q["seq"], q["end"]) if at[0] + cam == track)

    def child(self, track):
        """The same as a child of the picture's own node."""
        s = self.sample(track).copy()
        require(self.c.bake_copies(s.ctypes.data, len(s)), "a tint no child can have")
        return s

    def copied(self, track, edit):
        """The first of what copy gives."""
        s = self.sample(track)
        want, show = self.child(track), np.where(s["b"] & np.uint32(HIDDEN), 0, 1)
        edit(want, show)
        return keys_of(want, show, self.times(track))

    def copy(self, track, edit):
        """(keys of a copy of a picture that only 16:9 shows, the track itself
        for 4:3 only). edit(copy, show) changes the copy, clock by clock."""
        return self.copied(track, edit), for_43(self.seq["data"], *self.place(track))

    def masked(self, track, clocks):
        """Mark just the hidden interval on the original picture.
        When a boundary cuts through interpolation, retain every original
        pose in that interval. Do not round a scale that a key cannot hold."""
        d = self.seq["data"]
        i, p, stop = self.place(track)
        if i <= 0 or d[p + 1] not in (0, 2, 3):
            return None
        keys = read_track(d, i, p, stop)
        if keys["commands"].any() or keys["time"][0] or keys["time"][-1] >= self.length or (keys["s"]["b"] & np.uint32(WIDE)).any():
            return None
        cut = np.zeros(self.length, bool)
        cut[sorted(clocks)] = True
        times = keys["time"].astype(int).tolist()
        if times != sorted(set(times)):
            return None
        extra = set()
        s = self.sample(track)
        cut &= (s["b"] & np.uint32(HIDDEN)) == 0
        if not cut.any():
            return d[p + 1:stop]
        for k, (t0, t1) in enumerate(zip(times, times[1:] + [self.length])):
            boundaries = np.flatnonzero(cut[t0 + 1:t1] != cut[t0:t1 - 1]) + t0 + 1
            if len(boundaries):
                if k + 1 < len(times) and int(keys["s"][k]["b"]) & SLIDES:
                    extra.update(range(t0 + 1, t1))
                else:
                    extra.update(map(int, boundaries))
        ready = sorted(set(times) | extra)
        marked = keys_at(ready, s[ready].copy())
        marked["s"]["b"][cut[ready]] |= np.uint32(WIDE)
        try:
            data = write_track(marked, d[p + 1])
        except ValueError:
            return None
        if extra:
            blob = bytes(1) + data
            test = read_track(blob, i, 0, len(blob))
            if not same_picture(keys, test, self.length, self.c.sample_key):
                return None
        return data

    def copy_at(self, track, edit, clocks):
        """The same copy for no more than these clocks, and up to the track's
        own keys around them: elsewhere the track itself is for both."""
        at = sorted({*self.times(track), 0, self.length})
        part = np.zeros(self.length, bool)
        for a, z in zip(at, at[1:]):
            part[a:z] = any(a <= t < z for t in clocks)

        def only(want, show):
            edit(want, show)
            show[~part] = 0
        return self.copied(track, only), for_43(self.seq["data"], *self.place(track), part)


def moved(recs):
    """Sequence.copy's edit for a picture that 16:9 lays elsewhere: as wide as
    16:9 about the middle (1), or one step right (2)."""
    how, known = recs["moved"].max(), np.unique(recs["time"])

    def edit(want, show):
        for r in recs:
            t, m = r["time"], r["m"]
            require(abs(m[1]) + abs(m[2]) < 1e-3, "a turned picture to move")
            # m may be the place after that; the quotient is the same.
            want["x"][t] = round((float(m[4]) / 3 if how == 1 else HALF169 - 320) / float(m[0]))
            if how == 1:
                want["sx"][t] = 4096 * 4 / 3
        show[show == 1] = -1
        show[known] = 1
        # On the first clock of a shot the rules do not know it yet.
        for t in np.flatnonzero(show < 0):
            near = known[np.abs(known - t).argmin()]
            want["x"][t], want["sx"][t] = want["x"][near], want["sx"][near]
    return edit


def aside(recs, far):
    """The same for a picture that 16:9 has far(clock) scene units further on.
    Two scenes that play it may have it turned the other way round: the push is
    the one of them that takes it out of the middle in both."""
    known = np.unique(recs["time"])

    def edit(want, show):
        for t in known:
            step = np.array(far(int(t)), float)
            ms = recs["m"][recs["time"] == t].astype(float)
            ms = ms[np.abs(np.linalg.det(ms[:, :4].reshape(-1, 2, 2))) > 1e-9]
            if not step.any() or not len(ms):  # else there is nothing of it
                continue
            s, turns = want[t], ms[:, :4].reshape(-1, 2, 2)
            at = np.array([s["cx"] + s["u"] / 2, s["cy"] + s["v"] / 2]) @ turns + ms[:, 4:6]
            ways = step @ np.linalg.inv(turns)
            out = [((way @ turns)[:, 0] * np.sign(at[:, 0])).min() for way in ways]
            want["x"][t], want["y"][t] = ways[int(np.argmax(np.round(out)))].round().clip(-32768, 32767)
        show[show == 1] = -1
        show[known] = 1
    return edit


def clipped(shape, axis, line, sign):
    """A convex shape's corners on one side of an upright (axis 0) or level line."""
    out = []
    for a, b in zip(np.roll(shape, 1, 0), shape):
        p, q = sign * (a[axis] - line), sign * (b[axis] - line)
        if (p < 0) != (q < 0):
            out.append(a + (b - a) * p / (p - q))
        if q >= 0:
            out.append(b)
    return np.array(out)


def lid_shapes(s, recs):
    """(record, its four corners in turn) where a picture is a lid, see lid."""
    clear = (s["w"] > 0) & (s["color"][:, 3] == 0) & (s["b"] & np.uint32(NO_TEST) != 0)
    for r in recs[clear[recs["time"]]]:
        q, m = s[r["time"]], r["m"].astype(float)
        x, y = np.array([[0, 1, 1, 0], [0, 0, 1, 1]]) * [[q["u"]], [q["v"]]] + [[q["cx"]], [q["cy"]]]
        yield r, np.stack((x, y), 1) @ m[:4].reshape(2, 2) + m[4:6]


def lid(s, recs):
    """The clocks at which a cut-in's lid lies aside. A lid is a picture that is
    all clear and, by its depth (w), keeps out what is drawn after it. Two such
    open like an eye and then wait just past the 4:3 border: 16:9 goes without
    them there. Pushed out of its sight they would leave the GS's range."""
    out = set()
    for r, shape in lid_shapes(s, recs):
        for sign in (1, -1):
            if len(shape):
                shape = clipped(shape, 1, -112 * sign, sign)
        if len(shape) and (shape[:, 0].min() > LID_OUT or shape[:, 0].max() < -LID_OUT):
            out.add(int(r["time"]))
    return out


def within_shape(points, shape):
    """Which of the points lie in a convex shape."""
    edge = np.roll(shape, -1, 0) - shape
    off = points[..., None, :] - shape
    turn = edge[:, 0] * off[..., 1] - edge[:, 1] * off[..., 0]
    return (turn >= -1e-6).all(-1) | (turn <= 1e-6).all(-1)


def third_lid(shapes):
    """(track, {clock: push}) or None: a third lid for a cut-in, one of its two
    again, that far off. shapes: {clock: [(record, track, corners)]} of both.
    They meet at the 4:3 border and gape past it, which 16:9 has in sight where
    the cut-in moves to a side: while they are shut there, so is all beyond."""
    rows = np.arange(-108, 73, 6.0)
    pushes = np.stack(np.meshgrid(np.arange(-990, 991, 30.0), np.arange(-240, 241, 30.0)), -1).reshape(-1, 2)
    inner = np.stack(np.meshgrid(np.arange(-318, 319, 12.0), rows), -1).reshape(-1, 2)
    best = {}
    for t, lids in shapes.items():
        zoom, shift, _ = lids[0][0]["view"].tolist()
        for side in (-1, 1):
            far = (side * HALF169 - shift) / zoom
            beyond43 = np.arange(side * 322, far, side * 10.0)
            shut = lambda points: np.any([within_shape(points, shape) for *_, shape in lids], 0)
            if len(lids) < 2 or not len(beyond43) or not shut(np.stack((np.full(len(rows), side * 318.0), rows), 1)).all():
                continue
            outer = np.stack(np.meshgrid(beyond43, rows), -1).reshape(-1, 2)
            outer, eye = outer[~shut(outer)], inner[~shut(inner)]
            if not len(outer):
                continue
            for _, track, shape in lids:
                held = (np.abs(shape + pushes[:, None]) < GS_MOST).all((1, 2))
                hides = held & ~within_shape(eye - pushes[:, None], shape).any(1)
                gain = np.where(hides, within_shape(outer - pushes[:, None], shape).sum(1), -1)
                # Of those as good the nearest.
                k = int(np.argmax(gain - np.abs(pushes).sum(1) * 1e-5))
                if gain[k] > 0:
                    best.setdefault(track, {})[t] = gain[k], pushes[k]
    if not best:
        return None
    track = max(best, key=lambda q: sum(n for n, _ in best[q].values()))
    return track, {t: push for t, (_, push) in best[track].items()}


def without(clocks):
    """Sequence.copy's edit for a picture that 16:9 does not have at these clocks."""
    def edit(want, show):
        show[sorted(clocks)] = 0
    return edit


def longer(recs):
    """The same for a picture of rays that is drawn longer in 16:9, from its
    inner end on, instead of going on in pieces."""
    rays = (recs["side"]["state"] == WANT) & (recs["side"]["kind"] == RAYS)

    def edit(want, show):
        s, far = want.copy(), {}
        for j, side in np.argwhere(rays).tolist():
            t = int(recs["time"][j])
            far[t, side] = 1 + int(recs["side"]["sight"][j, side]) / int(s[("u", "v")[side >> 1]][t])
        for t, side in far:
            most = min(max(q for (_, k), q in far.items() if k == side), 7.9)
            at, size, scale, place = (("cx", "u", "sx", "x"), ("cy", "v", "sy", "y"))[side >> 1]
            inner = int(s[at][t]) + (0 if side & 1 else int(s[size][t]))
            want[scale][t], want[place][t] = 4096 * most, round(inner * (1 - most))
    return edit


def grown(recs):
    """The same for a turned backdrop that lacks a little at several sides:
    one size for all its clocks, so that it does not pulse."""
    asks, most = recs["side"]["state"] == WANT, [0] * 4
    for side in range(4):
        most[side] = int(recs["side"]["sight"][asks[:, side], side].max(initial=-1)) + 1

    def edit(want, show):
        for low, (at, size, scale, place) in ((0, ("cx", "u", "sx", "x")), (2, ("cy", "v", "sy", "y"))):
            by = 1 + (most[low] + most[low + 1]) / want[size]
            require((by < 1.3).all(), "a backdrop that lacks little")
            want[scale], want[place] = np.round(4096 * by), np.round(want[at] * (1 - by) - most[low])
    return edit


def stroke(by, clocks, fixed):
    """The same for a ray whose drawn end 16:9 has further out. clocks: {clock: (by, fixed)} where they differ."""
    size, at, scale, place = (("u", "cx", "sx", "x"), ("v", "cy", "sy", "y"))[fixed >> 1]

    def edit(want, show):
        if isinstance(clocks, dict):
            for t, how in clocks.items():
                stroke(how[0], (t,), how[1])(want, show)
            return
        on = np.isin(np.arange(len(want)), clocks)
        require(fixed != 1 or not (want["b"][on] & np.uint32(FLIP[0])).any(), "a ray from its right end")
        end = want[at][on] + (want[size][on] if fixed & 1 else 0)
        want[place][on] += np.round(end * (1 - by)).astype(want[place].dtype)
        want[scale][on] = 4096 * by
    return edit


def shorter(cuts):
    """The same for a picture that 16:9 shows without the lines its drawn sides
    have too. cuts: {clock: (at the left of its texels, at the right)}."""
    def edit(want, show):
        for t, (left, right) in cuts.items():
            want["du"][t] += left
            want["cx"][t] += right if int(want["b"][t]) & FLIP[0] else left
            want["u"][t] -= left + right
    return edit


def crop(want, lines):
    """Leave out of each clock's sprite that many lines at each side."""
    flags, on = want["b"], lines.any(1)
    if not on.any():
        return
    require(not (flags[on] & np.uint32(EXPLICIT)).any(), "a picture of its own kind to cut")
    for axis, (size, at, source) in enumerate((("u", "cx", "du"), ("v", "cy", "dv"))):
        low, high = lines[:, 2 * axis], lines[:, 2 * axis + 1]
        for t in np.flatnonzero((low + high > 0) & (flags & np.uint32(MODE) == 0x200) & ((flags & np.uint32(ALONGX) == 0) == axis)):
            cut_ramp(want[t:t + 1], int(low[t]), int(high[t]), int(want[size][t]))  # its shades end where they do now
        flipped = flags & np.uint32(FLIP[axis]) > 0
        first, last = np.where(flipped, high, low), np.where(flipped, low, high)
        framed = (flags & np.uint32(MODE) == 0x100) & (flags & np.uint32(REPEAT[axis]) == 0)
        inset = want["m"][:, 4 + 2 * axis:6 + 2 * axis].astype(int)
        want["m"][:, 4 + 2 * axis] = np.where(framed & (first > 0), (inset[:, 0] - first).clip(0), inset[:, 0])
        want["m"][:, 5 + 2 * axis] = np.where(framed & (last > 0), (inset[:, 1] - last).clip(1), inset[:, 1])
        want[source] += first.astype("<i2")
        want[at] += low.astype("<i2")
        want[size] -= (low + high).astype(want[size].dtype)


def cut_ramp(q, a, z, long):
    ends = [q["m"][0, 4:].astype(float), q["color"][0].astype(float)]
    turned = -1 if int(q["b"][0]) & REVERSE else 1
    first, last = ends[::turned]
    second, own = (first + (last - first) * a / long, last - (last - first) * z / long)[::turned]
    q["color"][0] = own.round()
    q["m"][0, 4:] = np.clip(second * 128 / np.maximum(own, 1), 0, 255).round()


def part_ramp(q, t, whole, dest):
    """Shade a copied piece where it lands. Beyond the ramp hold its end
    colour. A piece crossing an end must be split there by the caller."""
    axis = int((int(q["b"][t]) & ALONGX) == 0)
    length = whole[axis + 2]
    start = dest[axis] - whole[axis]
    end = start + dest[axis + 2]
    if end <= 0 or start >= length:
        side = ("left", "right", "top", "bottom")[2 * axis + int(start >= length)]
        q[t] = wide_strips.held(q[t], side)
    else:
        require(0 <= start < end <= length, "split the copied picture at the end of its ramp")
        cut_ramp(q[t:t + 1], start, length - end, length)


def odd_lines(s, recs):
    """{side: lines}: the last lines of a picture, darker
    or brighter than the rest, where it goes on from the lines before them. The
    pieces lie over them, which hides them unless the picture is half clear."""
    flags, out = s["b"][recs["time"]], {}
    if (flags & np.uint32(EXPLICIT)).any() or recs["moved"].any():
        return out
    for k in range(4):
        side = recs["side"][:, k]
        lines = side["inset"][(side["state"] == WANT) & (side["kind"] <= DRAWN)]
        shaded = (flags & np.uint32(MODE) > 0) & ((flags & np.uint32(ALONGX) == 0) == k >> 1)
        if lines.any() and not (side["state"] == JOINED).any() and not shaded.any():
            out[k] = int(np.bincount(lines[lines > 0]).argmax())
    return out


def sees(edge, corners):
    """Whether a window that reaches `edge` from the middle has some of the box about these corners."""
    return ((corners.min(0) < edge) & (corners.max(0) > -edge)).all()


def beyond(s, recs, wraps=False, added=False):
    """{clock: (left, right, top, bottom)}: the lines of a picture that show in no
    window, where an enlarged shot has a corner of it out of the GS's range. All
    of them where that is so on the disc already and none of it is in sight
    there, or only past the 4:3 border (wraps): 16:9 has the light that 4:3 has.
    added: it is not the disc's, which has some that come in again plainly."""
    at, look = recs["time"], recs["view"].astype(float)
    # Few can be out of range at all.
    q, m, reach = s[at], np.abs(recs["m"].astype(float)), 0
    size = [np.maximum(np.abs(q[a].astype(float)), np.abs(q[a].astype(float) + q[b])) for a, b in (("cx", "u"), ("cy", "v"))]
    for k in (0, 1):
        reach = np.maximum(reach, (size[0] * m[:, k] + size[1] * m[:, 2 + k] + m[:, 4 + k]) * look[:, 0] + np.abs(look[:, 1 + k]))
    out, some = {}, set()
    for r in recs[np.isin(at, at[reach > GS_MOST - 1])]:
        t, m, (zoom, shift, lift) = int(r["time"]), r["m"].astype(float), r["view"].tolist()
        q = s[t]
        if int(q["b"]) & HIDDEN:
            continue
        lo, size = (np.array([int(q[f]) for f in names], float) for names in (("cx", "cy"), ("u", "v")))
        corners = np.array([lo + size * end for end in ((0, 0), (0, 1), (1, 0), (1, 1))]) @ m[:4].reshape(2, 2) + m[4:]
        disc = (corners + GS_MOST + 1) % (2 * GS_MOST + 2) - GS_MOST - 1  # where the GS has them unenlarged
        plain = (zoom, shift, lift) == PLAIN
        # A tilted edge may cross the GS limit halfway up. Its wrapped
        # bounding box then straddles 4:3 even when only the margin shows it.
        reentry = t in wraps.clocks if isinstance(wraps, WrapAt) else (
            wraps and not sees(EDGE43, disc) and sees(EDGE169, disc))
        lost = not added and np.abs(corners).max() > GS_MOST and (reentry if plain else not sees(EDGE, disc))
        corners = corners * zoom + (shift, lift)
        if lost:
            cut = int(size[0]), 0, 0, 0
        elif plain and not added:
            cut = 0, 0, 0, 0  # as in 4:3
        else:
            if np.abs(corners).max() > GS_MOST:
                some.add(t)
            window = EDGE * [(x, y) for x in (-1, 1) for y in (-1, 1)]
            sight = (window - m[4:] * zoom - (shift, lift)) @ np.linalg.inv(m[:4].reshape(2, 2) * zoom)
            low, high = np.floor(sight.min(0) - lo - 2), np.floor(lo + size - sight.max(0) - 2)
            cut = tuple(int(v) for k in (0, 1) for v in np.clip((low[k], high[k]), 0, size[k]))
        out[t] = tuple(map(min, cut, out.get(t, cut)))
    whole = {t for t, cut in out.items() if 0 < s["u"][t] <= cut[0]}
    for t in some - whole:
        b = int(s["b"][t])
        require(b & MODE in (0, 0x200) and not b & EXPLICIT, "a picture of its own kind to cut")
    return {t: out[t] for t in out if t in some | whole}


def within(cuts):
    """Sequence.copy's edit for such a picture."""
    def edit(want, show):
        for t, cut in cuts.items():
            for k, (at, size, source) in enumerate((("cx", "u", "du"), ("cy", "v", "dv"))):
                a, z = cut[2 * k:2 * k + 2]
                long, flags = int(want[size][t]), int(want["b"][t])
                if a + z >= long:
                    show[t] = 0
                    break
                if flags & MODE == 0x200 and (flags & ALONGX == 0) == k:  # its shades end where it does now
                    cut_ramp(want[t:t + 1], a, z, long)
                want[source][t] += z if flags & FLIP[k] else a
                want[at][t] += a
                want[size][t] -= a + z
    return edit


def decide(c, recs, sign, sure=False):
    """[signature][side] = (kind, inset), or -1: by majority of the frames that
    ask; sure: whatever the other frames say."""
    out = np.empty((sign.max() + 1, 4, 2), "<i4")
    c.bake_decide(recs.ctypes.data, len(recs), sign.ctypes.data, len(out), sure, out.ctypes.data)
    return out


def of(recs, n, field="track"):
    """The records of one track, of records in that order."""
    return recs[slice(*np.searchsorted(recs[field], (n, n + 1)))]


def signatures(s, times):
    """One number per clock for the picture shown: its source and blend, or
    just the key where those slide."""
    keyed = np.searchsorted(times, np.arange(len(s)), "right") - 1
    seen, out = {}, np.zeros(len(s), "<i4")
    source = list(zip(*(s[n].tolist() for n in ("u", "v", "du", "dv"))))
    times, blend = list(times), s["m"][:, [0, 2, 3]].tolist()
    for t, (b, k) in enumerate(zip(s["b"].tolist(), keyed.tolist())):
        slides = b & 32 and k + 1 < len(times) and times[k + 1] < len(s) and \
            source[times[k]] != source[times[k + 1]]
        what = (k,) if slides else source[t]
        out[t] = seen.setdefault((slides, what, tuple(blend[t]), b & 0x103F4F03), len(seen))
    return out


def widen(c, recs, sign, sure, away):
    """Give the records what a paired or split turn needs besides: it shows a
    quarter more on every side. A full-screen picture's answers hold for it,
    they only reach further out; a side that is wide enough there, but not at
    0.8, gets the answers of 0.8. away: clocks where it is out of sight count as
    wide enough. When a piece shows in the full screen goes by what that asked
    itself (Picture.plain)."""
    first = decide(c, recs, sign, sure)
    c.bake_widen(recs.ctypes.data, len(recs), sign.ctypes.data, len(first), first.ctypes.data, away)


def ends(place):
    """The sides that a place is out of."""
    return [2 * k + o for k, o in enumerate(place) if o >= 0]


class Picture:
    """How one picture goes on: `tracks`, as (keys, index of the parent in this
    list or -1). recs: what the frames ask of it. how: see wide_cases.py.
    trim: {side: lines} that 16:9 shows it without. edits: Sequence.copy's, for
    one that 16:9 has elsewhere.

    A picture with an uneven edge goes on by itself: what lies next to the edge
    is drawn wider, up to the 16:9 border, the rest stays as it is, so that all
    layers of a drawing still lie on each other. Never in mirror image. Such a
    picture consists of slices, each a Picture of its own: the sides it goes on
    past the other way it has from what lies there."""

    def __init__(self, c, sq, track, recs, how, stats, most, trim, edits, nearly, held,
                 *, shared=False, joins=None, cover=None):
        self.c, self.stats, self.over, self.most = c, stats, 1 if how == OVER else 2 if how == OVER_RIGHT else 0, most
        self.tracks, self.sq, self.track = [], sq, track
        self.joins, self.cover = joins, cover
        self.wraps = how if isinstance(how, WrapAt) else how == WRAPS
        self.widths = how.widths if isinstance(how, Bands) else {}
        self.corner_band = isinstance(how, Bands) and how.along is not None
        sure = how == SURE or (isinstance(how, Bands) and how.sure)
        self.s, self.n, self.times = sq.sample(track), sq.length, sq.times(track)
        self.bank, self.nearly = sq.bank, nearly
        self.held = held
        self.none = self.s["b"] & np.uint32(HIDDEN) > 0
        self.sign = sign = signatures(self.s, self.times)
        n = int(np.searchsorted(recs["time"], self.n))  # they come clock by clock
        self.recs, self.plain = np.empty(n, ASKED), np.empty((n, 4), SIDE)  # plain: what the full screen asks
        # The clocks where 0.8 asks nothing of a side: there pieces are no longer than the full screen needs.
        self.near, self.at = np.empty((self.n, 4), bool), np.empty(self.n + 1, "<i4")
        c.bake_ready(recs.ctypes.data, n, self.n, self.over, how == MASKED, how == FAN, self.recs.ctypes.data,
                     self.plain.ctypes.data, self.near.ctypes.data, self.at.ctypes.data)
        for k, answer in how.sides.items() if isinstance(how, Ends) else ():
            self.over |= how.over << k
            at = np.isin(self.recs["time"], how.clocks)
            for sides in (self.recs["side"], self.recs["far_side"], self.plain):
                sides["state"][at, k] = SHOWN if answer[0] is None else WANT
                sides["kind"][at, k], sides["inset"][at, k] = answer[0] or HOLD, answer[1]
        for k, lines in trim.items():
            for sides in (self.recs["side"], self.recs["far_side"], self.plain):
                sides["inset"][:, k][sides["state"][:, k] == WANT] = lines
        if n and self.recs["far_seen"][0].any():
            widen(c, self.recs, sign, sure, how == FAR)
        answers = {g: sides for g, a in enumerate(decide(c, self.recs, sign, sure).tolist())
                   if any(sides := [(kind, inset) if kind >= 0 else None for kind, inset in a])}
        self.state = np.empty((n, 2, 4), "<i4")
        c.bake_states(self.s.ctypes.data, self.recs.ctypes.data, n, self.plain.ctypes.data, self.state.ctypes.data)
        whole = beyond(self.s, self.recs, self.wraps)
        self.none[[t for t, cut in whole.items() if cut[0] >= self.s["u"][t]]] = True
        self.cut = np.zeros((self.n, 4), int)  # lines this slice is without, of each side
        self.trim, self.copied = [trim.get(k, 0) for k in range(4)], False
        self.edits, self.gone, self.place = edits, bool(whole), [None, None]  # of a slice, for each axis: (where it begins, where that is laid, scale)
        self.inside = [self.comes_in(k) if any(a[k] and a[k][0] == DRAWN for a in answers.values()) else None for k in range(4)]
        # Use the parent's visibility intervals on both axes. A short
        # absence of one column must not put a new horizontal cut on it
        # when the adjacent column has continued without that cut.
        self.shared_none = self.none.copy() if shared else None
        self.slices(answers, how.along if isinstance(how, Bands) else None)
        for k in (0, 1):
            row = recs["row"][:, k]
            if row.any():
                self.lay_row(sq.child(track), *np.median(row[np.abs(row).sum(1) > 0], axis=0))

    def slices(self, answers, along=None):
        if along is not None:
            require(along in range(4) and all(k // 2 != along // 2 for _, k in self.widths),
                    "a corner must extend across the other axis")
        for axis in ((0, 1) if along is None else (along // 2,)):
            if (along is not None or any(k // 2 == axis for _, k in self.widths)
                    or any(a and a[0] == DRAWN for told in answers.values() for a in told[2 * axis:2 * axis + 2])):
                parts = self.sliced(axis, answers, along)
                break
        else:
            self.lay_slice(answers)
            return
        for part, told in parts:
            part.slices(told)
            base = len(self.tracks)
            self.copied |= part.copied
            self.tracks += [(keys, up + base if up >= 0 else -1) for keys, up in part.tracks]

    def sliced(self, axis, answers, along):
        """[(Picture, its answers)]: the slices of this one along that axis, for the
        ends that are drawn wider: the picture without them, and one or two at
        each end. The outer goes on from where the full screen ends, for 0.8."""
        ends, time, size = (2 * axis, 2 * axis + 1), self.recs["time"], self.s[("u", "v")[axis]].astype(float)
        ask = np.zeros((self.n, 6))  # for each end, in parts of the picture: what the full screen needs, what 0.8, lines to leave out
        answers = {g: list(told) for g, told in answers.items()}
        for g, told in answers.items():
            here = self.sign == g
            mine, long = here[time], max(1, size[self.first(here)])
            for e, k in enumerate(ends):
                if told[k] and told[k][0] == DRAWN:
                    far = [int(q["sight"][mine & (q["state"][:, k] == WANT), k].max(initial=0)) for q in (self.plain, self.recs["side"])]
                    if far[0] > long and not (self.recs["crosses"][mine] == 2).any():
                        told[k] = None  # a spark on its way out: it ends where it ends
                    elif self.held or far[1] > MOST_DRAWN * long or long < 8:
                        told[k] = HOLD, told[k][1]
                    else:
                        ask[here & self.goes(k), e::2] = np.array([far[0], max(far), told[k][1]]) / long
                        ask[here & (np.bincount(time[self.inside[k]], minlength=self.n) > 0) & (ask[:, e + 2] == 0), e::2] = -1
                        told[k] = None
        ask, core, out = self.steady(ask, size), self.part(axis), []
        for g, told in answers.items():
            for e, k in enumerate(ends):
                if told[k]:
                    ask[self.sign == g, e::2] = 0  # it goes on otherwise there
        for e, k in enumerate(ends):
            full, small, lines = (np.ceil(ask[:, e + 2 * q] * size - 1e-6).astype(int) for q in range(3))
            # After steady(): an explicit band belongs to this pose only,
            # even when the next clock reuses the texture at another angle.
            for (t, side), (a, z, rim, width) in self.widths.items():
                if side == k:
                    require(0 <= t < self.n and 0 < a <= z and 0 <= rim and 1 < width
                            and rim + width + 1 <= size[t] / 2, "an invalid band")
                    full[t], small[t], lines[t] = a, z, rim
            small = np.maximum(small, full)
            on = (small > 0) & ~self.none
            if not on.any():
                continue
            one = np.where((full > 0) & (small / np.maximum(full, 1) > self.nearly), full, small)
            room = np.maximum((size - 2 * lines).astype(int) // 2, 2)
            band = np.clip(np.ceil(BAND * one).astype(int), 8, None).clip(None, room)
            for (t, side), (_, _, _, width) in self.widths.items():
                if side == k:
                    band[t] = width
            more = small - one
            last = np.where(more > 0, np.ceil(np.minimum(band / 3, more / 5)).astype(int).clip(1), 0)
            begins = lines + band
            if self.corner_band:
                # At a corner the band already shares a long edge with
                # the centre. Keep that edge whole. Borrow the outer
                # texels for the extension beyond it, without cutting a
                # new vertex into the opposite edge (TCI 2, both blows).
                for t, side in self.widths:
                    if side == k:
                        begins[t] = 0
            core.cut[:, k] = np.where(on, np.maximum(core.cut[:, k], begins), core.cut[:, k])
            for inner, outer, begins, long, shown in (
                    (lines + band, lines + last, begins, begins + one, on), (lines + last, lines, -one, more, on & (more > 0))):
                if shown.any():
                    part = self.band(axis, e, inner, outer, begins, long, shown)
                    if along is not None and k != along:
                        part.widths = {}
                    out.append(part)
        if along is not None:
            core.widths = {}
            require(any(q.widths for q in out), "a corner needs an existing band")
        rest = {g: told for g, told in answers.items() if any(told)}
        other = {g: q for g, told in rest.items() if any(q := [None if k in ends else a for k, a in enumerate(told)])}
        self.stats["drawn wider"] += bool(out)
        return [(core, rest)] + [(q, {g: list(a) for g, a in other.items()}) for q in out]

    def goes(self, k):
        """The clocks where side k goes on, and those between them where it is
        beyond all windows, whether it does or not: a change would show. Not where
        it would come in, or may lie so far out that it does from the other side."""
        time, state = self.recs["time"], self.recs["side"]["state"][:, k].copy()
        state[(state == WANT) & self.inside[k]] = SHOWN
        votes = [np.bincount(time[np.isin(state, those)], minlength=self.n) for those in ((WANT, CLEAR), (SHOWN, JOINED, KEEP, AWAY))]
        goes = votes[0] > FEW * votes[1]
        told = np.flatnonzero(votes[0] + votes[1])
        if not len(told):
            return goes
        near = np.searchsorted(told, np.arange(self.n)).clip(0, len(told) - 1)
        return goes | (votes[0] + votes[1] == 0) & (np.bincount(time[~self.inside[k]], minlength=self.n) > 0) &\
            (np.bincount(time[self.inside[k]], minlength=self.n) == 0) & (goes[told[near]] | goes[told[(near - 1).clip(0)]])

    def comes_in(self, k):
        """For each record, whether what goes on past side k would cover a good
        part of the 4:3 screen, where the disc has the picture end. A frame that
        asks nothing itself: as far as the others ask at most."""
        axis, end, r, at = k >> 1, k & 1, self.recs, self.recs["time"]
        asks, far = r["side"]["state"][:, k] == WANT, r["side"]["sight"][:, k]
        far = np.where(asks, far, far[asks].max(initial=0))
        m = r["m"].astype(float)
        m, off = m[:, :4].reshape(-1, 2, 2), m[:, 4:]
        turned = np.abs(np.linalg.det(m)) > 1e-6
        m[~turned] = np.eye(2)
        x, y = np.meshgrid(np.linspace(-310, 310, 24), np.linspace(-108, 108, 12))
        p = (np.stack([x.ravel(), y.ravel()], 1)[None] - off[:, None]) @ np.linalg.inv(m)
        low, size = (np.stack([self.s[f][at].astype(float) for f in fs], 1)[:, None] for fs in (("cx", "cy"), ("u", "v")))
        across = (p > low) & (p < low + size)
        past = p[..., axis] - (low + size)[..., axis] if end else low[..., axis] - p[..., axis]
        return turned & ((across[..., 1 - axis] & (past > 0) & (past < far[:, None])).mean(1) > np.where(asks, COMES_IN, COMES_IN / 5))

    def part(self, axis):
        q = copy(self)
        q.widths = {key: v for key, v in self.widths.items() if key[1] // 2 != axis}
        q.tracks, q.cut, q.none, q.recs, q.place = [], self.cut.copy(), self.none.copy(), self.recs.copy(), list(self.place)
        return q

    def band(self, axis, e, inner, outer, begins, long, shown):
        """The slice between the lines `inner` and `outer` from end e, laid from
        `begins` lines within that end on (below 0: beyond it), `long` lines wide."""
        # Share one texel of the previous slice at a hand-picked seam. This
        # keeps a magnified alpha gradient continuous without moving the seam
        # or overlapping the two drawn quads (which may be additive).
        if self.widths:
            inner = inner.copy()
            for t, side in self.widths:
                if side == 2 * axis + e and shown[t]:
                    inner[t] += 1
        q, size = self.part(axis), self.s[("u", "v")[axis]].astype(int)
        q.none |= ~shown
        q.cut[:, 2 * axis + e], q.cut[:, 2 * axis + 1 - e] = outer, size - inner
        q.cut[~shown] = self.cut[~shown]
        low = self.s[("cx", "cy")[axis]].astype(int)
        at = low + size - begins if e else low + begins
        scale = np.where(shown, long / np.maximum(inner - outer, 1), 1).clip(None, 7.99)
        q.place[axis] = np.where(e, 0, outer - inner), at, scale
        m, time = q.recs["m"].astype(float), q.recs["time"]
        m[:, 4:] += m[:, 2 * axis:2 * axis + 2] * at[time][:, None]
        m[:, 2 * axis:2 * axis + 2] *= scale[time][:, None]
        q.recs["m"] = np.where(shown[time][:, None], m, q.recs["m"])
        return q

    def shape(self, want):
        """Make a sprite of the whole picture one of this slice."""
        crop(want, np.maximum(self.cut, self.trim))
        for axis, told in enumerate(self.place):
            if told:
                begins, at, scale = told
                there, own = ("sx", "sy")[axis], ~self.none
                want[("cx", "cy")[axis]][own] = begins[own]
                want[("x", "y")[axis]][own] += np.round(want[there] / 4096 * at)[own].astype("<i2")
                want[there][own] = np.round(want[there] * scale)[own]
                require((want[there][own] < 8 * 4096).all(), "a scale no key can hold")

    def first(self, on):
        return int(np.argmax(on & ~self.none)) if (on & ~self.none).any() else int(np.argmax(on))

    def lay_slice(self, answers):
        c, whole = self.c, self.s
        self.s = whole.copy()
        crop(self.s, self.cut)
        for axis, told in enumerate(self.place):
            if told:
                self.s[("cx", "cy")[axis]] = np.where(self.none, self.s[("cx", "cy")[axis]], told[0])
        far = beyond(self.s, self.recs[~self.none[self.recs["time"]]], self.wraps, any(self.place))
        self.none[[t for t, cut in far.items() if cut[0] >= self.s["u"][t]]] = True
        self.heads = np.array([self.first(self.sign == g) for g in range(self.sign.max() + 1)], "<i4")  # a clock of each signature
        form = self.s.copy()  # what a picture's pieces go by
        for f in ("x", "y", "sx", "sy", "rot"):
            form[f] = 0
        self.form = np.unique(np.frombuffer(form.tobytes(), f"V{SPRITE.itemsize}"), return_inverse=True)[1].ravel()
        if answers:
            self.lay_sides(answers)
        if not (far or self.gone or self.edits or self.cut.any() or any(self.trim)):
            return
        self.copied = True

        def edit(want, show):
            for one in self.edits:
                one(want, show)
            self.shape(want)
            within(far)(want, show)
            show[self.none & (show != 0)] = 0
        keys = self.sq.copied(self.track, edit)
        # What goes on from a copy hangs on it. None: it never shows.
        self.tracks = [] if keys is None else [(keys, -1)] + [(q, up + 1) for q, up in self.tracks]

    def steady(self, ask, size):
        """The same for as long as the picture is in sight: a flame's drawings
        ask for this and that, and would shake. Below 0: not at all there."""
        absent = self.none if self.shared_none is None else self.shared_none
        ends = np.flatnonzero(np.append(True, (np.diff(ask, axis=0) != 0).any(1) | (np.diff(size) != 0) | (np.diff(absent) != 0)))
        runs = []
        for a, b in zip(ends.tolist(), ends[1:].tolist() + [self.n]):
            if absent[a]:
                continue
            runs.append([a, b, ask[a]])
            while len(runs) > 1 and runs[-2][1] == runs[-1][0] and size[runs[-2][0]] == size[runs[-1][0]]:
                most = np.maximum(runs[-2][2], runs[-1][2])
                if ((most > 0) & (np.minimum(runs[-2][2], runs[-1][2]) < 0)).any() or 1 + most[:4].clip(0).sum() > ALIKE * (1 + min(q[2][:4].clip(0).sum() for q in runs[-2:])):
                    break
                runs[-2:] = [[runs[-2][0], runs[-1][1], most]]
        out = np.zeros_like(ask)
        for a, b, most in runs:
            out[a:b] = most.clip(0)
        return out

    def lay_sides(self, answers):
        every, ways, shut = np.ones(self.n, bool), self.reaches(answers), {}
        for place in PLACES:
            if min(place) >= 0:
                # Where a side had to go, so does the corner beside it.
                both = [shut[k] for k in ends(place) if shut.get(k) is not None]
                self.lay(place, answers, ways, every, None, np.logical_or.reduce(both) if both else None)
                continue
            k, = ends(place)
            time, lost = self.recs["time"], np.zeros(self.n, bool)
            shut[k] = self.lay(place, answers, ways, every, lost)
            # Where one way for the whole picture would show, what those clocks ask for themselves.
            second = self.own_way(k, answers, lost, lost[time] & (self.recs["side"]["state"][:, k] == WANT))
            if second:
                self.lay(place, second, self.reaches(second, lost), lost)
                if shut[k] is not None:
                    shut[k] &= ~lost

    def own_way(self, k, answers, clocks, asks):
        """{signature: sides}: what those clocks ask most for side k, if not the answer."""
        second = {}
        for g in np.unique(self.sign[clocks]).tolist():
            votes = Counter((int(a["kind"]), int(a["inset"]))
                            for a in self.recs["side"][:, k][asks & (self.sign[self.recs["time"]] == g)])
            votes = Counter({q: n for q, n in votes.items() if q[0] != DRAWN})
            votes.pop(answers[g][k] if g in answers else None, None)
            if votes:
                second[g] = [votes.most_common(1)[0][0] if e == k else None for e in range(4)]
        return second

    def reaches(self, answers, clocks=None):
        """How far each answer has to go: at any size, and for the full screen
        alone."""
        return [{g: self.needs(g, sides, clocks, asked) for g, sides in answers.items()}
                for asked in (self.recs["side"], self.plain)]

    def asked_far(self, k, a, asked):
        """What each frame asks of side k for answer a, 0 if nothing. Rays go in
        a set number of steps: no longer than has to be."""
        side = self.recs["side"]
        far, those = (side["sight"], side["state"] == WANT) if a[0] == RAYS else \
            (asked["need"], ASKS[asked["state"]])
        return np.where(those[:, k], far[:, k], 0)

    def needs(self, g, sides, clocks, asked):
        inside = self.sign[self.recs["time"]] == g
        if clocks is not None:
            inside &= clocks[self.recs["time"]]
        return [int(self.asked_far(k, a, asked)[inside].max(initial=0)) + a[1] if a else 0 for k, a in enumerate(sides)]

    def halved(self, k, answers, ways):
        """For each clock, how often to halve what goes past side k. One length
        does for all clocks, in the picture's own lines; where it is drawn large
        that is out of the GS's range, to come in again from the other side.
        The same for as long as it does: a change takes a key."""
        time, out = self.recs["time"], np.zeros(self.n, "<i4")
        far, need = np.zeros(len(time), "<i4"), np.zeros(self.n, "<i4")
        for g, sides in answers.items():
            if sides[k]:
                mine = self.sign[time] == g
                far[mine] = self.asked_far(k, sides[k], self.recs["side"])[mine] + sides[k][1]
                need[self.sign == g] = max(way[g][k] for way in ways)
        self.c.bake_halved(self.s.ctypes.data, self.recs.ctypes.data, len(time), far.ctypes.data, need.ctypes.data,
                           self.sign.ctypes.data, self.n, k, self.most, out.ctypes.data)
        return out

    def pieces(self, place, answers, groups, clocks, needs, most=None):
        """(PIECE rows after a first that shows nothing, how many each kind of
        clock has): the pieces past the sides of `place`. groups, clocks, needs,
        most: of each kind, see bake_kinds."""
        told, most = np.full((len(self.heads), 4, 2), -1, "<i4"), np.full(len(groups), 64) if most is None else most
        for g, sides in answers.items():
            for k, a in enumerate(sides):
                if a:
                    told[g, k] = a
        rows, count, stats = np.empty(1 + 64 * len(groups), PIECE), np.empty(len(groups), "<i4"), (ct.c_int * 2)()
        rows[:1] = 0
        rows["p"][0] = DEFAULT
        groups, clocks, needs, most = (np.array(q, "<i4") for q in (groups, clocks, needs, most))
        n = self.c.bake_kinds(self.s.ctypes.data, self.bank, (ct.c_int * 2)(*place), told.ctypes.data, self.heads.ctypes.data,
                              len(groups), clocks.ctypes.data, groups.ctypes.data, needs.ctypes.data, most.ctypes.data,
                              rows.ctypes.data + PIECE.itemsize, count.ctypes.data, stats)
        for what, k in zip(("tinted ramps", "too many pieces"), stats):
            self.stats[what] += k
        return rows[:1 + n], count

    def lay(self, place, answers, ways, clocks, lost=None, cut=None):
        """All pieces past the sides of `place` at the clocks given. ways: see
        reaches. lost, cut: see add; returns the clocks where the first had to
        go, if there was one."""
        sides = ends(place)
        found = [g for g, a in answers.items()
                 if all(a[k] for k in sides) and (len(sides) == 1 or all(a[k][0] != RAYS for k in sides))]
        if not found:
            return None
        _, count = self.pieces(place, answers, found, self.heads[found], [ways[0][g] for g in found])
        if not count.any():
            return None
        # Clocks of one kind get the same pieces.
        g = self.sign
        own = np.zeros(g.max() + 1, bool)
        own[[g for g in found if all(ways[1][g][k] for k in sides)]] = True
        way = self.near[:, sides].any(1) & own[g]
        kinds = np.stack([self.form, g, way, *(self.halved(k, answers, ways) for k in sides)], 1)
        on = np.flatnonzero(clocks & np.isin(g, list(found)))
        _, one, which = np.unique(kinds[on] @ (1 << 40, 1 << 16, 1 << 8, 16, 1)[:kinds.shape[1]], return_index=True, return_inverse=True)
        kind, how, most = np.full(self.n, -1, "<i4"), np.zeros(g.max() + 1, "u1"), np.zeros(g.max() + 1, "<i4")
        kind[on], most[found] = which, count
        for e in found:
            answer = [answers[e][k] for k in sides]
            how[e] = any(a[0] == RAYS for a in answer) | any(a[1] for a in answer) << 1
        clock = on[one]
        needs = np.array([ways[w][e] for _, e, w, *_ in kinds[clock].tolist()], "<i4").reshape(-1, 4)
        needs[:, sides] = np.maximum(needs[:, sides] >> kinds[clock][:, 3:], 1)

        gone = np.zeros(self.n, bool) if cut is None else cut.copy()  # they come nearest first
        shut = np.zeros(self.n, bool)
        rows, each = self.pieces(place, answers, g[clock], clock, needs, most[g[clock]])
        tracks = self.laid(rows, each, kind, count.max(), sides, how[g], gone, shut, lost)
        self.tracks += tracks
        self.stats["pieces"] += len(tracks)
        return shut

    def lay_row(self, like, dx, dy):
        """The picture is the last of a row, which goes on in steps."""
        for i in range(1, MOST_ROW + 1):
            rows = np.zeros(1 + self.n, PIECE)
            rows["p"][0], rows["p"][1:] = DEFAULT, like
            rows["p"]["x"][1:], rows["p"]["y"][1:] = round(i * dx), round(i * dy)
            tracks = self.laid(rows, np.ones(self.n, "<i4"), np.arange(self.n, dtype="<i4"), 1, [],
                                   np.zeros(self.n, "u1"), np.zeros(self.n, bool))
            if not tracks:
                break
            self.tracks += tracks
            self.stats["pieces"] += 1

    def laid(self, rows, count, kind, roles, sides, how, gone, shut=None, lost=None):
        """Tracks to come after self.tracks. rows, count: see pieces; kind: of each clock, or -1. The rest is as in bake_tried."""
        n = self.n
        first = np.cumsum(count, dtype="<i4") - count
        which, show, stray = np.empty((roles, n), "<i4"), np.empty((roles, n), "<i4"), ct.c_int()
        arrays = self.at, self.recs, self.state, kind, first, count, rows[1:], how
        lay = Lay(n, *(q.ctypes.data for q in arrays), (ct.c_int * 2)(*sides, *[-1] * (2 - len(sides))), self.over, GS_MOST)
        self.c.bake_tried(ct.byref(lay), roles, gone.ctypes.data, *(None if q is None else q.ctypes.data for q in (shut, lost)),
                          which.ctypes.data, show.ctypes.data, ct.byref(stray))
        show[:, self.none] = 0
        tracks, base, none = [], len(self.tracks), np.append(count, 0)[kind]  # -1: the last, 0
        rays = not base and len(sides) == 1 and (self.joins or self.cover) and np.any(how & 1)
        if rays and self.joins:
            for t, fit in self.joins.items():
                require(t < n and how[t] & 1 and fit.side == sides[0] and len(fit.shifts) == none[t] + 1,
                        "reviewed rays changed shape")
        for role in range(roles):
            picked = rows[which[role]]
            want, chain, parent, links = picked["p"], np.where(role < none, picked["chain"], 0), -1, []
            for link in range(chain.max()):  # nodes that only scale stand between
                h = np.full(n, DEFAULT)
                h["b"] = HIDDEN
                h["sy" if picked["along"][-1] else "sx"] = np.where(chain > link, 4096 * CHAIN, 4096)
                if not link:
                    h["x"], h["y"] = want["x"], want["y"]
                links.append(keys_of(h, np.ones(n, int), [0]))
                links[-1]["s"]["b"] &= ~np.uint32(WIDE)
            if links:
                want["x"] = want["y"] = 0
            if rays:
                for t in np.flatnonzero((show[role] != 0) & (kind >= 0) & ((how & 1) != 0)):
                    if self.joins and t in self.joins:
                        wide_rays.place(want[t], role, self.joins[t])
                    if self.cover and (rule := self.cover(t, role)):
                        q = want[t]
                        require(sides[0] == 1 and q["sx"] == 4096 and q["m"][0] == wide_strips.PLAIN
                                and q["color"][3] == 128, "expected an opaque right extension")
                        wide_strips.cover(q, (rule[0],), units=rule[1])
            keys = keys_of(want, show[role], self.times)
            for q in links + [keys] if keys is not None else ():
                tracks.append((q, parent))
                parent = base + len(tracks) - 1
        return tracks


class Baker(wide_player.Player):
    code = "wide_bake"  # of decomp/sp/matching/tests; what is made from this class may need more

    def __init__(self, tmp):
        super().__init__(tmp)
        self.pushes, self.drawn, self.views = unit_pushes(), wide_strips.listed(), cutin_views()
        self.parked, self.tails = picture_pushes(), tails()
        self.motion = moving_shadows()
        self.returning = returning_units()
        for file, seqs in shadow_pushes().items():
            own = self.pushes.setdefault(file, {})
            for key, rows in seqs.items():
                own[key] = {**own.get(key, {}), **rows}
        self.seen = View.in_dll(self.sc.c, "play_view")  # what the next frame is seen by
        self.start("TWP")

    def scanner(self, tmp):
        return scanner(tmp, self.code)

    def start(self, name, n=None, small=False):
        """What holds for one file, so that none is left over from the last.
        small: it may play at SMALL, too."""
        twin = name, n if n is None else sp_number(name, n)
        super().start(name)
        self.case, self.tail = CASES.get(twin, Case()), self.tails.get(twin, {})
        self.joins = wide_rays.joins_for(twin, n)
        self.waits = DIALOGUE.get(twin)
        self.loop_originals, self.loop_copies = {}, {}
        self.rows, self.parts = self.drawn.get(twin, ()), {}  # what is drawn by hand
        # The one view of a cut-in, which has no camera.
        self.place = None if not self.cutin else VIEWS["right"] if name == "TICI" else \
            VIEWS["centre"] if self.rows else self.views[twin]
        # Triple attacks fill the screen; what is drawn by hand reaches no further than that.
        self.small = small and name == "TWP" and not self.rows
        self.nearly = NEARLY
        self.most = FAR_MOST[1]
        self.faint = {}  # {(handle, track): the clocks it is half clear}
        self.art = {}  # {handle: the clocks it shows a picture that is drawn on by hand}, see drawn_in
        for flag, on in (("bake_still", self.rows and not self.place), ("bake_low", self.case.low),
                         ("play_cutin", self.place and self.place[0] > 1)):
            ct.c_int.in_dll(self.sc.c, flag).value = bool(on)

    def library(self, d, blocks):
        self.art = {}
        return super().library(d, blocks)

    def ask(self, frame):
        """Keep what the draws of a frame ask, for once."""
        insts, n = instances(frame)
        self.sc.c.bake_ask(insts, n, HALF169 / 2, HALF169 / 2 / SMALL if self.small else 0,
                           self.name != "TRICMN")  # see bake_common

    def once(self):
        """The records asked, sorted and each once."""
        at = ct.c_void_p()
        n = self.sc.c.bake_asked(ct.byref(at))
        found = np.frombuffer((ct.c_char * (n * ASKED.itemsize)).from_address(at.value), ASKED) if n else np.zeros(0, ASKED)
        if self.rows:
            half = found[(found["alpha"] > 0) & (found["alpha"] < 0.99)]
            for *at, time in set(zip(*(half[f].tolist() for f in ("handle", "track", "time")))):
                self.faint.setdefault(tuple(at), set()).add(time)
        found["alpha"] = 0  # says nothing about where a picture ends
        out = np.empty_like(found)
        return out[:self.sc.c.bake_once(found.ctypes.data, len(found), out.ctypes.data)]

    def look(self, view=PLAIN):
        self.seen.zoom, self.seen.shift, self.seen.lift = view
        self.seen.half, self.seen.layer = HALF169, 0

    def view(self):
        return self.seen.zoom, self.seen.shift, self.seen.lift

    def drawn_in(self, frame):
        """Does a frame show a picture that is drawn on by hand?"""
        for handle, time, *_, seq in frame:
            if handle not in self.art:
                sq = Sequence(self.sc.c, seq)
                self.art[handle] = {t for track in range(len(seq["cmds"])) for t, s in enumerate(sq.sample(track))
                                    if any(wide_strips.holds(row, s) for row in self.rows)}
            if time in self.art[handle]:
                return True
        return False

    def play(self, lib, key):
        """(clock, frame, view) of one top sequence; self.seen is set to it."""
        def frames():
            timeline = self.timeline(lib)
            yield from timeline.play(lib.seq(*key))
            if key in self.case.outgoing:
                yield from timeline.outgoing(self.case.outgoing[key])

        # Such a shot fills 16:9 as it is.
        still = self.rows and not self.place and any(self.drawn_in(frame) for _, frame in frames())
        for k, (clock, frame) in enumerate(frames()):
            if self.place and self.place[0] == 1:  # shots.txt frames an enlarged one
                self.look(self.place)
            elif still:
                self.look()
            elif key in self.case.corner:
                self.look(corner_view(*self.case.corner[key], clock))
            elif key in self.case.pans:
                self.look(pan(self.case.pans[key], clock))
            else:
                self.sc.c.step_view(*instances(frame), 1.0, not k)
            yield clock, frame, self.view()

    def asks(self, lib):
        """What the frames of a script ask, each once: records that name a clock
        of a sequence, whatever part plays it. And the views that are not
        plain: {top sequence: {clock: view}}."""
        views = {}
        self.faint.clear()
        for key in tops(lib, self.place):
            seen = {}
            for clock, frame, view in self.play(lib, key):
                self.ask(frame)
                if self.waits and (child := self.waits.get((key, clock))):
                    # Only the inner drawing advances during speech. Ask at
                    # the parent's current view without advancing it again.
                    for pose in held_frames(frame, child):
                        self.ask(pose)
                seen[clock] = view
            if any(v != PLAIN for v in seen.values()):
                views[key] = seen
        self.look()
        for _, frames in self.triples(lib):
            for _, frame in frames:
                if any(q[5]["data"] is lib.data for q in frame):
                    self.ask(frame)
        return self.once(), views

    def seen_strips(self, lib, recs):
        """{(name, side): which drawn texels some frame shows}, and the names
        whose keys shade them from end to end."""
        out, ramps = {}, set()  # to the last row: behind a cut-in the message window is half clear
        for seq in lib.seqs.values():
            if seq["data"] is not lib.data:
                continue
            sq = Sequence(self.sc.c, seq)
            for r in recs[slice(*np.searchsorted(recs["handle"], (seq["handle"], seq["handle"] + 1)))]:
                s = sq.sample(int(r["track"]))[r["time"]]
                for row in self.rows:
                    for side in wide_strips.shows(row, s, r["m"]):
                        poly = wide_strips.sight(row, s, r["m"], r["seen"])
                        if poly and s["color"][3]:
                            on = wide_strips.window(row, side, poly)
                            if on.any():
                                out[row["name"], side] = out.get((row["name"], side), False) | on
                                flags = int(s["b"])
                                if flags & MODE == 0x200 and (flags & ALONGX == 0) == (side in ("left", "right")):
                                    ramps.add(row["name"])
        return out, ramps

    def strips(self, sq, track, recs, far=None):
        """(keys of each strip that hangs on one picture, the clocks it has some,
        shorter's cuts or {}). recs: what the frames ask of the track. far: {clock:
        push} that picture_pushes moves it by, and them with it. A picture
        that is half clear at some time may neither lie under its strips there nor
        end in its last line, which the art often has darker."""
        s = sq.sample(track)
        faint = self.faint.get((int(recs["handle"][0]), track), ())
        at, cuts = {int(r["time"]): r["m"] for r in recs}, {}
        cut = any((t in faint or wide_strips.soft(s[t]) or row["clean"]) and set(wide_strips.shows(row, s[t], m)) & {"left", "right"}
                  for t, m in at.items() for row in self.rows)
        roles = []  # [(want, show)]: the first strip of each clock, the second, ...
        every, w = defaultdict(set), np.zeros((), PIECE)
        for r in recs:
            every[int(r["time"])].add((r["m"].tobytes(), r["view"].tobytes()))
        for t, q in enumerate(s):
            laid = []
            for row in self.rows:
                sides = wide_strips.shows(row, q, at.get(t))
                if not sides:
                    continue
                if row["inside"] and t in at:
                    sides = [k for k in sides if not wide_strips.ends_inside(q, at[t], k)]
                of = [(k, p) for k in ("free", *sides) for p in self.parts.get((row["name"], k), ())]
                of += [("rest", p) for k, p in wide_strips.rest(row, q)
                       if t in at and not wide_strips.ends_inside(q, at[t], k)]
                joint = {k: wide_strips.joint(row, q, k) if cut and k in sides and self.parts.get((row["name"], k)) else 0
                         for k in wide_strips.SIDES}
                if joint["left"] or joint["right"]:
                    cuts[t] = joint["left"], joint["right"]
                laid = []
                for k, p in of:
                    guard = row["name"] in self.case.strip_guard or t in self.case.guard_clocks.get((row["name"], k), ())
                    if k == "bottom" and guard:
                        # Only a T junction. Equal edges have identical GS vertices.
                        guard = any(other == k and a.y + a.h == p.y and a.x <= p.x
                                    and p.x + p.w <= a.x + a.w and a.w > p.w for other, a in of)
                    laid.append(wide_strips.sprite(row, q, p, self.sc.c.bake_copy, k, t in faint,
                                                   joint.get(k, 0) > 0, guard))
                laid = [q for q in laid if q is not None]
            for i, strip in enumerate(laid):
                if i == len(roles):
                    roles.append((np.zeros(sq.length, SPRITE), np.zeros(sq.length, int)))
                w["p"] = strip  # not where a corner is out of the GS's range: see bake_strays
                off = any(self.sc.c.bake_strays(m, w.tobytes(), view, GS_MOST) for m, view in every[t])
                roles[i][0][t], roles[i][1][t] = strip, not off
        if far:
            here = sq.child(track)
            to = here.copy()
            aside(recs, lambda t: far.get(t, (0, 0)))(to, np.zeros(sq.length, int))
            for want, show in roles:
                for axis in "xy":
                    want[axis] += np.where(show, to[axis] - here[axis], 0)
        shown = np.array([any(wide_strips.shows(row, q, at.get(t)) for row in self.rows) for t, q in enumerate(s)])
        return self.laid(roles, sq.times(track)), shown, cuts

    def veil(self, sq, track, recs):
        """The strips' alpha: what strips() returns first, for a VEIL."""
        s, roles = sq.sample(track), []
        for side in ("left", "right"):
            wide = max(row[side] for row in self.rows if row["inside"])
            want, show = s.copy(), np.zeros(sq.length, int)
            for t, m in ((int(r["time"]), r["m"]) for r in recs):
                if t < sq.length and not wide_strips.ends_inside(s[t], m, side):
                    want[t], show[t] = wide_strips.beside(s[t], side, wide, self.sc.c.bake_copy), 1
            roles.append((want, show))
        return self.laid(roles, sq.times(track))

    def again(self, sq, track, how):
        """What goes on by parts of its own picture: a track for each."""
        s, roles = sq.child(track), []
        on = np.logical_and.reduce([s[f] & 511 == v for f, v in zip(("du", "dv", "u", "v"), how.whole)])
        if how.clocks is not None:
            require(not any(how.less), "cannot shorten the whole picture for a partial repeat")
            on &= np.isin(np.arange(len(s)), how.clocks)
        mode = s["b"] & np.uint32(MODE)
        require(on.any() and not (s["b"][on] & np.uint32(FLIP[0] | FLIP[1] | EXPLICIT)).any()
                and np.isin(mode[on], (0, 0x200)).all(), "a plain or shaded picture")
        shaded = np.flatnonzero(on & (mode == 0x200))
        require(not how.cover or len(how.cover) == len(how.parts), "a cover for each part")
        for i, ((x, y, w, h), (x1, y1, w1, h1)) in enumerate(how.parts):
            q = s.copy()
            for t in shaded:
                part_ramp(q, t, how.whole, (x1, y1, w1, h1))
            q["x"], q["y"] = s["cx"] + x1 - how.whole[0], s["cy"] + y1 - how.whole[1]
            q["du"], q["dv"], q["u"], q["v"] = s["du"] + x - how.whole[0], s["dv"] + y - how.whole[1], w, h
            q["sx"], q["sy"], q["cx"], q["cy"] = 4096 * w1 / w, 4096 * h1 / h, 0, 0
            if how.cover:
                for t in np.flatnonzero(on):
                    wide_strips.cover(q[t], how.cover[i])
            roles.append((q, np.where(s["b"] & np.uint32(HIDDEN), 0, on)))
        return self.laid(roles, sq.times(track))

    def links(self, sq, track, how):
        """A chain that goes on at one end: its last links there, once more."""
        s = sq.child(track)
        if isinstance(how, RepeatEnd):
            on = np.isin(np.arange(len(s)), how.clocks) & (s["b"] & np.uint32(HIDDEN) == 0)
            require(on.any() and how.count > 0 and 0 < abs(how.pitch) < s["v"][on].min()
                    and np.abs(s["cy"][on] + how.pitch * how.count).max() < 32768, "overlapping links")
            links = []
            for i in range(how.count, 0, -1):
                q = s.copy()
                q["cy"][on] += i * how.pitch
                links.append((q, on))
            return self.laid(links, sq.times(track))
        if isinstance(how, Tail):
            ends, links = [], []
            for row in how.rows:  # a picture with two ends has two rows for a clock
                end = next((end for end in ends if all(row[0] > q[1] or row[1] < q[0] for q in end)), None)
                if end is None:
                    ends.append(end := [])
                end.append(row)
            for i, end in sorted(((i + 1, end) for end in ends for i in range(max(row[-1] for row in end))), key=lambda q: -q[0]):
                q, on = s.copy(), np.zeros(len(s), bool)  # the furthest lies behind
                for first, last, x, y, w, h, dx, dy, count in end:
                    if i > count:
                        continue
                    k = slice(first, last + 1)
                    flags = s["b"][k]
                    require(not (flags & np.uint32(EXPLICIT | MODE)).any() and (s["u"][k] >= x + w).all()
                            and (s["v"][k] >= y + h).all(), f"a tail of another picture {track} {first}-{last} {hex(int(flags[0]))} {s[k][['u','v','du','dv']].tolist()} {x, y, w, h}")
                    q["du"][k] += np.where(flags & np.uint32(FLIP[0]), s["u"][k] - x - w, x).astype("<i2")
                    q["dv"][k] += np.where(flags & np.uint32(FLIP[1]), s["v"][k] - y - h, y).astype("<i2")
                    q["cx"][k] += x + i * dx
                    q["cy"][k] += y + i * dy
                    q["u"][k], q["v"][k] = w, h
                    on[k] = flags & np.uint32(HIDDEN) == 0
                    if dx and dy and (sq.seq["bank"], sq.seq["index"], track) in self.case.tail_guard:
                        require((q["m"][k, 0] == wide_strips.PLAIN).all(), "a plain diagonal tail")
                        if dy == h and abs(dx) < w:
                            if i < count:
                                for t in range(first, last + 1):
                                    wide_strips.cover(q[t], ("bottom",), units=16)
                        else:
                            require(dx == w and abs(dy) < h, "unexpected diagonal tail")
                            if i == 1:
                                for t in range(first, last + 1):
                                    wide_strips.cover(q[t], ("left",), units=64)
                links.append((q, on))
            return self.laid(links, sq.times(track))
        q, far = s.copy(), np.array([how.reach.get(t, 0) for t in range(sq.length)], "<i2")
        on = (far > 0) & (s["b"] & np.uint32(HIDDEN) == 0)
        require(on.any() and (s["u"][on] >= far[on]).all() and not (s["b"][on] & np.uint32(EXPLICIT | MODE)).any(), "a plain chain")
        flipped = s["b"] & np.uint32(FLIP[0]) != 0  # then its picture's first lines are at the right
        q["du"] += np.where(flipped == how.left, s["u"] - far, 0).astype("<i2")
        q["cx"], q["u"] = s["cx"] + (how.clear - far if how.left else s["u"] - how.clear), far
        return self.laid([(q, on)], sq.times(track))

    @staticmethod
    def laid(roles, times):
        return [(keys, -1) for keys in (keys_of(*role, times) for role in roles) if keys is not None]

    def pushed(self, sq, track, rows, *, slide=None):
        """The track of a unit, or a shadow, with the pushes in cx and cy (push_mounted in
        wide_units.c). Its keys and commands stay. Where a push lies between two
        keys, every clock there gets the key the game would work out; or, when
        that has a scale or turn no key can hold, the push slides from the one to
        the other (BOX_SLIDES), which 4:3 does not read."""
        seq, cam, d, c, m = sq.seq, sq.seq["cam"], sq.seq["data"], self.sc.c, (ct.c_float * 6)()
        require(cam, "a unit in a scene")
        s, frame = sq.sample(track).copy(), (Inst * 1)()
        i, p, _ = sq.place(track)
        kind, up = d[p + 1], parent(d, seq["seq"], i, p) + cam
        require(kind in (128, 129, 130, 131), "a unit's track, or a shadow's")
        told = dict(seq["cmds"][track])
        times, marks = sorted(told), set(told)
        far = np.array([push_at(rows, t) for t in range(sq.length)] + [0.0])

        def write(t, far):
            frame[0].handle, frame[0].time, frame[0].owner = seq["handle"], t, -1
            c.node_matrix(frame, 1, 1.0, 0, up, m)
            xx, xy, yx, yy = (2, 0, 0, 1) if int(s["b"][t]) & UPRIGHT else m[:4]
            area = xx * yy - xy * yx
            s["cx"][t], s["cy"][t] = round(far * yy / area), round(-far * xy / area)

        # Do not round an interpolated x or y into new absolute keys:
        # even a one-pixel change would be visible in the original aspect.
        # Interpolate just the 16:9 displacement, at the existing key times.
        if slide is not None:
            lo, hi = min(slide), max(slide)
            require(not rows and lo < hi and slide.keys() == {t for t in times if lo <= t <= hi}
                    and slide[lo] == slide[hi] == 0, "a slide between original keys")
            for t, distance in slide.items():
                write(t, distance)
                if t != hi:
                    s["b"][t] |= WIDE | BOX_SLIDES

        for a, b in zip(times, times[1:] + [sq.length]):
            live = a + np.flatnonzero(far[a:b])
            if not len(live):
                continue
            if all((s[f][a:b] == np.round(s[f][a:b])).all() for f in ("sx", "sy", "rot")):
                marks |= set(range(a, b))
                for t in live.tolist():
                    write(t, far[t])
                    s["b"][t] |= WIDE
                continue
            require(b < sq.length, "a key to slide to")
            t0, t1 = int(live[0]), int(live[-1])
            p0, p1 = far[t0], far[t1]
            late, early = t0 > a and not far[a - 1], t1 < b - 1 and not far[b]
            if t0 > a and abs(p0) < abs(p1) or late and not early:  # it goes out from the key on
                t0, p0 = a, 0
            if t1 < b - 1 and abs(p1) < abs(p0) or early and not late:  # it is in by the next key
                t1, p1 = b, 0
            rate = (p1 - p0) / (t1 - t0) if t1 > t0 else 0
            write(a, p0 + rate * (a - t0))
            write(b, p0 + rate * (b - t0))
            s["b"][a] |= WIDE | BOX_SLIDES
        mounted_xy(s, times, marks)
        compact = self.case.compact_holds if kind in (128, 129) else self.case.compact_ground
        marks = compact_holds(marks, told, s) if compact else sorted(marks)
        return write_track(keys_at(marks, s[marks]), kind, d[p + 4:p + 4 + HEAD[kind]], told)

    def start_loops(self, lib):
        """Keep a jet on the craft when the latter enters from off screen.
        Leave the original loop intact for 4:3. Start its wide copy in
        phase on the scene clock. A jet mounted directly on the neutral
        root needs no extra parent. Other jets keep their static parent.
        """
        for (bank, index, up), arrivals in self.case.loop_starts.items():
            part = lib.seq(bank, index)
            child = Sequence(self.sc.c, part)
            d = part["data"]
            require(not part["cam"] and not part["live"] and child.length > 1,
                    "a repeating group of pictures")
            root = child.sample(0)
            require((root["color"] == 128).all() and
                    all((root[f] == DEFAULT[f]).all() for f in ("x", "y", "z", "w", "sx", "sy", "rot")),
                    "a neutral root on the loop")
            if up:
                j, q, stop = child.place(up)
                require(j > 0 and part["kinds"][j] == 2 and parent(d, part["seq"], j, q) == 0,
                        "a picture on the root")
                base = read_track(d, j, q, stop)
                require(len(base) == 1 and base["time"][0] == 0 and not base["commands"].any(),
                        "a static parent")
            sources = []
            require((bank, index) not in self.loop_originals, "one edit to the loop")
            originals = self.loop_originals[bank, index] = {}
            for track, kind in enumerate(part["kinds"][1:], 1):
                i, p, end = child.place(track)
                if parent(d, part["seq"], i, p) != up:
                    continue
                source = read_track(d, i, p, end)
                require(kind == 2 and np.array_equal(source["time"], np.arange(len(source)))
                        and not source["commands"].any() and 0 < len(source) <= child.length, "consecutive keys from zero")
                art = source["s"]
                require(not (art["b"] & np.uint32(HIDDEN | WIDE | UPRIGHT)).any()
                        and (art["sx"] >= 0).all() and (art["sy"] >= 0).all(), "a visible loop")
                originals[track] = for_43(d, i, p, end)
                # A track without a last key holds its final drawing.
                poses = art[np.minimum(np.arange(child.length), len(art) - 1)]
                sources.append(poses)
            require(bool(sources), "pictures under this mount")
            seen = set()
            for camera in tops(lib):
                scene = lib.seq(*camera)
                mount = {}
                for clock, frame in wide_player.Timeline(lib).play(scene):
                    for _, local, owner, tr, _, seq in frame:
                        if seq is not part:
                            continue
                        require(owner == 0 and scene["kinds"][tr] == 1, "a loop on a scene")
                        require(mount.setdefault(clock, (tr, local)) == (tr, local), "one loop on the camera")
                if not mount:
                    continue
                seen.add(camera)
                require(camera in arrivals, "a start clock for each camera")
                begin = arrivals[camera]
                last = max(mount) + 1
                require(0 in mount, "a loop present at the start of the shot")
                tr = mount[0][0]
                require(0 < begin < last <= scene["length"] and
                        mount == {t: (tr, t % child.length) for t in range(last)}, "a regular loop")
                copies = self.loop_copies.setdefault(camera, {})
                require(tr not in copies, "one delay per mount")
                copies[tr] = []
                if up:
                    hidden = base.copy()
                    hidden["s"]["b"] |= np.uint32(HIDDEN)
                    copies[tr].append((hidden, -1))
                # Do not emit a key beyond the end of a full-length mount.
                cut = last < scene["length"]
                when = np.r_[0, begin:last + int(cut)]
                for art in sources:
                    pictures = art[when % child.length].copy()
                    pictures["b"] |= np.uint32(HIDDEN | WIDE)
                    pictures["b"][0] = HIDDEN
                    if cut:
                        pictures["b"][-1] = HIDDEN
                    copies[tr].append((keys_at(when, pictures), 0 if up else -1))
            require(seen == arrivals.keys(), "the loop plays on all the listed cameras")

    def follow_loops(self, lib):
        """Keep a repeating effect on its mount while the mount leaves.

        The child only knows its short loop clock. Its commands and pictures
        still play for 4:3. For 16:9, lay the same pictures under the same
        node in the parent, where the exit has a unique clock. Only flat
        loops with a neutral root and one phase per parent clock qualify.
        """
        for key, exits in self.case.loops.items():
            part = lib.seq(*key)
            child = Sequence(self.sc.c, part)
            root = child.sample(0)
            require(not part["cam"] and not part["live"] and (root["color"] == 128).all()
                    and all((root[f] == DEFAULT[f]).all() for f in ("x", "y", "z", "w", "sx", "sy", "rot")),
                    "a loop with a neutral root")
            originals = self.loop_originals[key] = {}
            for j, kind in enumerate(part["kinds"][1:], 1):
                i, p, end = child.place(j)
                require(kind == 2 and parent(part["data"], part["seq"], i, p) == 0
                        and not (child.sample(j)["b"] & np.uint32(UPRIGHT)).any(),
                        "a flat loop of pictures")
                originals[j] = for_43(part["data"], i, p, end)
            cameras = set()
            for camera in tops(lib):
                scene = lib.seq(*camera)
                starts = {}
                for clock, frame in wide_player.Timeline(lib).play(scene):
                    for _, local, up, track, _, src in frame:
                        if src is not part:
                            continue
                        require(up == 0 and scene["kinds"][track] == 1, "a loop on the scene")
                        phase = starts.setdefault(track, np.full(scene["length"], -1, int))
                        require(phase[clock] in (-1, local), "one phase per clock")
                        phase[clock] = local
                if not starts:
                    continue
                cameras.add(camera)
                require(camera in exits, "an exit for each camera of the loop")
                last, step, stop = exits[camera]
                t = np.arange(scene["length"])
                for track, phase in starts.items():
                    first = int(np.flatnonzero(phase >= 0)[0])
                    require(first <= last <= stop <= len(t)
                            and (phase[first:] == (t[first:] - first) % child.length).all(), "a regular loop")
                    copies = self.loop_copies.setdefault(camera, {})
                    require(track not in copies, "one loop per mount")
                    # Keep the fractional interpolation of scale and angle.
                    # Sampling a cycle at every clock and writing it back
                    # would round intermediate values to integers. Move an
                    # invisible parent instead, leaving the keys untouched.
                    offset = step * np.clip(t - last, 0, stop - last)
                    require((abs(offset) < 32768).all(), "a loop within key range")
                    at = np.unique(np.r_[0, t[last:stop + 1]])
                    move = np.full(len(at), DEFAULT)
                    move["b"] = HIDDEN
                    move["x"] = offset[at]
                    copies[track] = [(keys_at(at, move), -1)]
                    for j in originals:
                        source = read_track(part["data"], *child.place(j))
                        art = source["s"]
                        require(source["time"][0] == 0 and source["time"][-1] < child.length
                                and not (art["b"] & np.uint32(HIDDEN | WIDE)).any()
                                and (art["sx"] >= 0).all() and (art["sy"] >= 0).all()
                                and (art["u"] > 0).all(), "a visible loop starting on zero")
                        starts_at = np.arange(first, stop, child.length)
                        when = (starts_at[:, None] + source["time"]).ravel()
                        pictures = np.tile(art, len(starts_at))
                        pictures["b"] |= np.uint32(HIDDEN | WIDE)
                        if stop < len(t):
                            end = np.searchsorted(when, stop)
                            when = np.r_[when[:end], stop]
                            pictures = pictures[:end + 1] if end < len(pictures) else np.r_[pictures, pictures[:1]]
                            pictures["b"][-1] = HIDDEN
                        if first:
                            when = np.r_[0, when]
                            pictures = np.r_[pictures[:1], pictures]
                            pictures["b"][0] = HIDDEN
                        copies[track].append((keys_at(when, pictures), 0))
            require(cameras == exits.keys(), "the loop plays on all the listed cameras")

    def sequence(self, seq, recs, views, pushes, parked, stats):
        """New bytes for one sequence, or None. views: of its frames, where
        they are not plain. pushes: {track: rows} of its units;
        parked: {track: {clock: push}} of its pictures."""
        c, cam, key = self.sc.c, seq["cam"], (seq["bank"], seq["index"])
        sq, added, own = Sequence(c, seq), {}, {}

        def replace(track, edit):
            require(track not in own, "a picture copied twice")
            keys, own[track] = sq.copy(track, edit)
            return [] if keys is None else [(keys, -1)]  # None: it never shows

        hows, strips = {t: how for (*at, t), how in (self.tail | self.case.tracks).items() if tuple(at) == key}, {}
        left = []
        for track in np.unique(recs["track"]).tolist() if self.rows else ():
            # Such a picture goes on by its drawing and nothing else.
            mine = of(recs, track)
            strips[track], clocks, cuts = self.strips(sq, track, mine)
            if cuts:
                strips[track] = replace(track, shorter(cuts)) + strips[track]
            if hows.get(track) == VEIL:
                strips[track] = self.veil(sq, track, mine)
            out = np.zeros(sq.length, bool)
            out[[k for k, by in parked.get(track, {}).items() if any(by) and k < sq.length]] = True
            if (out & clocks).any():  # it is out of 4:3 then, and its drawing goes along
                strips[track] = self.strips(sq, track, mine, parked[track])[0]
                mine = mine.copy()
                mine["side"]["state"][clocks[mine["time"]]] = 0
                clocks = clocks & ~out
            left.append(mine[~clocks[mine["time"]]])
        if left:
            recs = np.concatenate(left)
        lids = {track: clocks for track in (np.unique(recs["track"]).tolist() if self.cutin else ())
                if track not in parked and (clocks := lid(sq.sample(track), of(recs, track)))}
        # A bank of whole actors can be attached many times in one shot
        # (TWP 416). Copying all its limbs would exhaust the node pool on
        # a split turn. Mask on the original track when no other edit is made.
        actors = any(bank == 4 and None in group for (bank, _), group in self.case.offstage.items())
        if key in self.case.offstage:
            pictures = set(np.unique(recs["track"]).tolist())
            for one, clocks in self.case.offstage[key].items():
                group = pictures if one is None else {one}
                require(group and group <= pictures and not group.intersection(parked)
                        and 0 <= min(clocks) <= max(clocks) < sq.length, "offstage picture clocks")
                for track in group:
                    lids.setdefault(track, set()).update(clocks)
        shapes = defaultdict(list)
        for track in np.unique(recs["track"]).tolist() if self.cutin else ():
            for r, shape in lid_shapes(sq.sample(track), of(recs, track)):
                shapes[int(r["time"])].append((r, track, shape))
        # Lids at depths of their own part layers and hide nothing for sure.
        depths = {sq.sample(track)["w"][t] for t, lots in shapes.items() for _, track, _ in lots}
        third = third_lid(shapes) if len(depths) == 1 else None
        away = lids | {track: {t for t, by in far.items() if any(by)} for track, far in parked.items()}
        tracks = np.empty((recs["track"].max(initial=0) + 1, 4), "<i4")
        for track, lo, hi, asks in tracks[:c.bake_tracks(recs.ctypes.data, len(recs), tracks.ctypes.data)].tolist():
            how, mine = hows.get(track), recs[lo:hi]
            odd = odd_lines(sq.sample(track), mine) if self.case.trim and not how else {}
            far = beyond(sq.sample(track), mine, how if isinstance(how, WrapAt) else how == WRAPS)
            if (how == LEAVE and track not in away) or not (asks or far or track in away or how == STRETCH or isinstance(how, (Again, Aside, Bands, Ends, Links, Longer, RepeatEnd, Tail))):
                continue
            if how == LEAVE and track in parked:
                # The original layer already ends where it should. Keep its
                # depth and length before the exit. Widening a second copy
                # can make a beam run across its own launcher (TWP 862).
                require(track not in lids and track not in own, "a parked original layer")
                shift = aside(mine, lambda t: parked[track].get(t, (0, 0)))
                keys, own[track] = sq.copy_at(track, shift, away[track])
                added[track] = [] if keys is None else [(keys, -1)]
                continue
            if how == STRETCH:
                mine = mine.copy()
                mine["moved"], asks = 1, 3
            side = mine["side"]
            if self.case.longer and (side["kind"][side["state"] == WANT] == RAYS).any():
                added[track] = replace(track, longer(mine))
                continue
            if isinstance(how, (Again, Links, RepeatEnd, Tail)):
                added[track] = (self.again if isinstance(how, Again) else self.links)(sq, track, how)
                if isinstance(how, Links) and (*key, track) in self.tail:
                    added[track] += self.links(sq, track, self.tail[*key, track])
                if isinstance(how, Again) and any(how.less):
                    require(track not in parked, "a picture copied twice")
                    added[track] = replace(track, shorter(dict.fromkeys(range(sq.length), how.less))) + added[track]
                if track in parked:  # and once it has left, it is moved on like any other
                    require(track not in own, "a picture copied twice")
                    keys, own[track] = sq.copy_at(track, aside(mine, lambda t: parked[track].get(t, (0, 0))), away[track])
                    added[track] += [] if keys is None else [(keys, -1)]
                continue
            if how == GROWN:
                added[track] = replace(track, grown(mine))
                continue
            if isinstance(how, Longer):
                edits = [aside(mine, lambda t: parked[track].get(t, (0, 0)))] if track in parked else []
                edits.append(stroke(how.by, how.clocks, how.fixed))
                added[track] = replace(track, lambda want, show: [edit(want, show) for edit in edits])
                continue
            if asks & 2 or far:
                odd = {}
            stats["trimmed"] += bool(odd)
            trim = {k: lines for k, (kind, lines) in how.sides.items() if lines and kind != DRAWN} \
                if isinstance(how, Ends) and how.cut else odd
            edits = [aside(mine, lambda t: (how.x * (t in how.clocks), 0))] if isinstance(how, Aside) else [moved(mine)] if asks & 2 else []
            if track in parked:
                edits.append(aside(mine, lambda t: parked[track].get(t, (0, 0))))
            if track in lids:
                edits.append(without(lids[track]))
            label = (*key, track)
            pic = Picture(c, sq, track, mine, how, stats, self.most, trim, edits, self.nearly, self.case.held,
                          shared=label in self.case.shared_cuts, joins=self.joins.get(label),
                          cover=self.case.ray_cover.get(label))
            if pic.copied:
                require(track not in own, "a picture copied twice")
                own[track] = for_43(seq["data"], *sq.place(track))
                if track in away and len(edits) == len(pic.tracks) == 1 and np.array_equal(pic.tracks[0][0], sq.copied(track, edits[0])):
                    if actors and key in self.case.offstage and track in lids:
                        marked = sq.masked(track, lids[track])
                        if marked is not None:
                            own[track], added[track] = marked, []
                            continue
                    keys, rest = sq.copy_at(track, edits[0], away[track])
                    if keys is not None and len(rest) + len(write_track(keys)) < len(own[track]) + len(write_track(pic.tracks[0][0])):
                        own[track], pic.tracks = rest, [(keys, -1)]
            added[track] = pic.tracks
        if third:
            track, beside = third
            edits = aside(of(recs, track), lambda t: beside.get(t, (0, 0))), without(set(range(sq.length)) - set(beside))
            strips[track] = strips.get(track, []) + [(sq.copied(track, lambda want, show: [one(want, show) for one in edits]), -1)]
        for track, new in strips.items():
            added[track] = added.get(track, []) + new
            stats["strips"] += len(new)
        require(not any(is_note(keys["s"]) for new in added.values() for keys, _ in new),
                "a piece that reads as a note")
        for track, new in added.items():
            own_way = sq.sample(track)["b"] & np.uint32(FLIP[0] | FLIP[1])
            for keys, _ in new:
                q = keys["s"][keys["s"]["b"] & np.uint32(WIDE) != 0]
                at = keys["time"][keys["s"]["b"] & np.uint32(WIDE) != 0]
                require((q["sx"] >= 0).all() and (q["sy"] >= 0).all() and (q["b"] & np.uint32(FLIP[0] | FLIP[1]) == own_way[at]).all(),
                        "a picture in mirror image")
        if views and self.name != "TICI":  # see cutin_views
            added[cam] = added.get(cam, []) + [(note(views), -1)]
            stats["notes"] += 1
        for track, rows in pushes.items() if cam else ():
            own[track] = self.pushed(sq, track, rows)
            stats["units pushed"] += 1
        for (bank, index, track), slide in self.case.unit_slides.items():
            if (bank, index) == key:
                require(cam and track not in own, "a unit on its own camera track")
                own[track] = self.pushed(sq, track, [], slide=slide)
                stats["units pushed"] += 1
        if key in self.loop_originals:
            require(not own and not any(added.values()), "a loop with no other edits")
            own = self.loop_originals[key]
        if key in self.loop_copies:
            require(not (added.keys() & self.loop_copies[key].keys()), "a mount used once")
            added.update(self.loop_copies[key])
        if any(added.values()) or own:
            return write_sequence(seq["data"], seq, added, own)

    def bake(self, name, n, small=True, nearly=NEARLY):
        """(new bytes, what was done) for a member of TWP, TCI or TICI, or a
        stage of TRICMN (2 to 4). TRICMN's common pictures stay as they are
        there: most edges that go on in one script show in 4:3 in another.
        small: with what it needs at SMALL, if there is room; nearly: see NEARLY."""
        stats = Counter()
        disc, blocks = d, _ = media(name, n)
        if not blocks:  # 64 bytes that say there is nothing
            return d, stats
        self.start(name, n, small)
        self.nearly = nearly
        if self.case.split:
            d = split(disc, blocks, self.case.split)
            old, blocks = blocks, list(archive(name).resources(n, d))
            require_split(disc, old, d, blocks)
        lib = self.library(d, blocks)
        recs, views = self.asks(lib)
        # What is listed by hand for a place the file has not would be lost without a word.
        met = {(*key, track) for key, seq in lib.seqs.items() if seq["data"] is d
               for track in np.unique(of(recs, seq["handle"], "handle")["track"]).tolist()}
        require((self.case.tracks.keys() | self.case.ray_cover.keys() | self.joins.keys() | set(self.case.shared_cuts)) <= met and
                (self.case.corner.keys() | self.case.pans.keys() | self.case.outgoing.keys()) <= set(tops(lib)), "a case that no frame meets")
        if self.rows:
            seen, ramps = self.seen_strips(lib, recs)
            require({row["name"] for row in self.rows} <= {row for row, _ in seen}, "a drawing that no frame shows")
            d, self.parts = wide_strips.paint(d, blocks, self.rows, seen, ramps, cuts=self.case.strip_cuts)
            lib = self.library(d, blocks)  # the scripts are as before
            recs, views = self.asks(lib)
        self.most = FAR_MOST[bool(views)]
        pushes, parked, changed = self.pushes.get((name, n), {}), self.parked.get((name, n), {}), {}
        motion = self.motion.get((name, n), {})
        if name == "TRICMN" and n in TRI_GROUND_MOTION:
            require(not motion, "separate TRI and weapon motion")
            motion = {(2, j): TRI_GROUND_MOTION[n] for j in (0, 4)}
        returning = self.returning.get((name, n), {})
        triple_ground = (name, n) == ("TRICMN", 3)
        if triple_ground:
            require({(2, 0), (2, 4)} <= pushes.keys(), "both TRI ground cameras")
        for bank, index in self.case.offstage:
            lib.seq(bank, index)
        for bank, index, _ in self.case.unit_slides:
            lib.seq(bank, index)
        if self.case.loops:
            self.follow_loops(lib)
        if self.case.loop_starts:
            self.start_loops(lib)
        for key in dict.fromkeys((*pushes, *motion, *returning)):
            lib.seq(*key)
        for key, seq in list(lib.seqs.items()):
            if seq["data"] is d:
                moves = pushes.get(key, {})
                if key in returning:
                    moves = reentry_pushes(Sequence(self.sc.c, seq), moves, returning[key])
                if key in motion:
                    moves = moving_ground_pushes(Sequence(self.sc.c, seq), moves, motion[key])
                if triple_ground and key in ((2, 0), (2, 4)):
                    moves = triple_ground_pushes(seq["kinds"], moves)
                new = self.sequence(seq, of(recs, seq["handle"], "handle"), views.get(key), moves, parked.get(key, {}), stats)
                if new:
                    changed[key] = new
        room = min(q for q in ROOMS[name] if q >= len(disc))
        idle = IDLE if name == "TWP" and room == ROOMS[name][-1] else 0
        for less in (0, 1, 2):
            new = rebuild(d, blocks, changed, less)
            if len(new) <= room:
                break
        if len(new) > room:  # only then
            room += idle
        if len(new) > room and self.small:
            if nearly == NEARLY:  # one for both takes fewer
                return self.bake(name, n, True, np.inf)
            new, stats = self.bake(name, n, False)  # then at least the full screen
            stats["full screen only"] = len(disc) <= PAIRED  # else it lacks nothing that shows
            return new, stats
        stats["made smaller"], stats["too large"] = less, max(0, len(new) - room)
        require_plain(d, blocks, new, self.sc.c.sample_key)
        return new, stats

    def bake_common(self):
        """New TRICMN 0 and 1, with the sky that only the three triple attack
        scripts (TRICMN 2 to 4) play. What follows the changed blocks of TRICMN
        1 moves by the growth, and so do the words of TRICMN 0 that say where."""
        (d, blocks), asked, new, ends = self.common, [], b"", [0]
        for n in (2, 3, 4):
            self.start("TRICMN", n)
            lib = self.library(*media("TRICMN", n))
            recs, _ = self.asks(lib)
            recs = recs[recs["handle"] == lib.seqs[SKY]["handle"]]
            asked.append(recs)
        recs, seq = np.concatenate(asked), lib.seqs[SKY]
        recs["handle"] = seq["handle"]
        recs = recs[np.lexsort((recs["time"], recs["track"]))]  # the three are one after the other
        changed = {SKY: self.sequence(seq, recs, None, {}, {}, Counter())}
        for bank, lo, hi in blocks:
            part = block(d, bank, lo, hi, changed)
            require_plain_block(d, lo, hi, part, 0, len(part), self.sc.c.sample_key)
            new += part
            ends.append(len(new))
        new += d[blocks[-1][2]:]
        table = archive("TRICMN").read(0)
        ends += [q + len(new) - len(d) for q in words(table, 0, 5)[3:]]
        return struct.pack("<5I", *ends) + table[20:], new
