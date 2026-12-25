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
            wide-strips.csv (wide_strips.py). Their files need no note.

wide_cases.py lists what is different in single files.

    bake_wide_pieces.py TWP:N|TCI:N|TICI:N|TRICMN:N ... [--out DIR]
"""

import argparse
from collections import Counter, defaultdict
import ctypes as ct
import math
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

import numpy as np

from script_assets import HEAD, ROOT, parent, require, tracks, words
from wide_cases import CASES, LEAVE, MASKED, OVER, STRETCH, SURE, VEIL, VIEWS, Case, cutin_views, push_at, unit_pushes
from wide_files import block, rebuild, require_plain, require_plain_block, require_split, split
from wide_player import HALF169, TRIPLE, Inst, Library, Scanner, Timeline, archive, common, instances, media, tops
from wide_tracks import (ALONGX, BOX_SLIDES, DEFAULT, FLIP, HIDDEN, MODE, SOLID, SPRITE, UPRIGHT, WIDE,
                         for_43, is_note, keys_of, note, write_sequence, write_track)
import wide_strips

SIDE = np.dtype([("need", "<i2"), ("state", "i1"), ("kind", "i1"), ("inset", "<i2"), ("bottom", "<i2"), ("sight", "<i2")])
DRAW = np.dtype([(n, "<i4") for n in ("handle", "track", "time", "crosses", "bin", "inst", "order", "moved")]
                + [("m", "<f4", 6), ("side", SIDE, 4), ("row", "<f4", (2, 2)), ("seen", "<f4", 2),
                   ("alpha", "<f4")])
# A frame's draws as asks() keeps them: with what the same frame asks at 0.8.
ASKED = np.dtype(DRAW.descr + [("far_side", SIDE, 4), ("far_row", "<f4", (2, 2)), ("far_seen", "<f4", 2)])
SMALL = 0.8         # paired and split turns draw their scene at this size (scene_windows)
PIECE = np.dtype([("p", SPRITE), ("chain", "<i4"), ("along", "<i4")])
FREE, SHOWN, JOINED, CLEAR, KEEP, WANT, AWAY = range(7)
HOLD, MIRROR, RAYS = 0, 1, 3
CHAIN = 7           # what one node of a chain scales by
MOST_COPIES = 12    # mirrored copies of one picture on one side
MOST_ROW = 6
FOLDS = 4  # clocks that are worth a second set of pieces
FEW = 8  # uses of a picture that go on, for each that shows its edge
PLACES = (0, -1), (1, -1), (-1, 0), (-1, 1), (0, 0), (0, 1), (1, 0), (1, 1)  # out at which end of X and Y
# TRICMN 2-4: 16 cameras each, four stages with four outcomes of the hits. The
# attackers' pictures are the same for every outcome that has any.
TRIPLE_TOPS = 0, 1, 4, 5, 8, 9, 12, 13
SKY = 11, 7  # the common pictures' sequence that no TWP plays
# What configure_store gives one script, by how many are loaded together, and
# cutin_buffer a cut-in.
ROOMS = {"TWP": (0xBC000, 0x116000, 0x1B9000, 0x261000), "TCI": (0xB3000,), "TICI": (0x14400,)}
ROOMS["TRICMN"] = ROOMS["TWP"]
PLAIN = 1, 0, 0


class View(ct.Structure):
    """WideShot"""
    _fields_ = [(k, ct.c_float) for k in ("zoom", "shift", "lift", "half")] + \
        [("layer", ct.c_int), ("bin", ct.c_void_p)]


def scanner(tmp, name="wide_bake"):
    """Scanner over tests/wide_bake.c."""
    sc = Scanner(tmp, name)
    c = sc.c
    require((c.bake_draw_size(), c.bake_piece_size(), c.shot_view_size()) ==
            (DRAW.itemsize, PIECE.itemsize, ct.sizeof(View)), "layouts")
    p, i, f, h = ct.c_void_p, ct.c_int, ct.c_float, ct.c_uint16
    c.bake_frame.argtypes = [p, i, f, p, i]
    c.bake_pieces.argtypes = [p, i, p, p, p, p, p, p, i]
    c.bake_touch.argtypes = [p, p, f, f, f, f]
    c.bake_sample.argtypes = [i, i, i, p]
    c.bake_copy.argtypes = [p]
    c.step_view.argtypes = [p, i, f, i]
    c.node_matrix.argtypes = [i, i, p]
    c.sample_key.argtypes = [p, p, h, h, h, p]
    return sc


class Sequence:
    """What is known of one sequence while its pieces are made."""

    def __init__(self, c, seq):
        self.c, self.seq, self.length = c, seq, seq["length"]
        self.samples = {}

    def sample(self, track):
        """The track's sprite at every clock."""
        if track not in self.samples:
            s = np.zeros(self.length, SPRITE)
            for t in range(self.length):
                self.bank = self.c.bake_sample(self.seq["handle"], track, t, s[t:].ctypes.data)
            self.samples[track] = s
        return self.samples[track]

    def times(self, track):
        return [t for t, _ in self.seq["cmds"][track]]

    def place(self, track):
        """(its number without the camera, where it begins and ends)"""
        q, cam = self.seq, self.seq["cam"]
        return next(at for at in tracks(q["data"], q["seq"], q["end"]) if at[0] + cam == track)

    def child(self, track):
        """The same as a child of the picture's own node."""
        s = self.sample(track).copy()
        for t in range(self.length):
            require(self.c.bake_copy(s[t:].ctypes.data), "a tint no child can have")
        return s

    def copy(self, track, edit):
        """(keys of a copy of a picture that only 16:9 shows, the track itself
        for 4:3 only). edit(copy, show) changes the copy, clock by clock."""
        s = self.sample(track)
        want, show = self.child(track), np.where(s["b"] & np.uint32(HIDDEN), 0, 1)
        edit(want, show)
        return keys_of(want, show, self.times(track)), for_43(self.seq["data"], *self.place(track))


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


def shorter(cuts):
    """The same for a picture that 16:9 shows without the lines its drawn sides
    have too. cuts: {clock: (at the left of its texels, at the right)}."""
    def edit(want, show):
        for t, (left, right) in cuts.items():
            want["du"][t] += left
            want["cx"][t] += right if int(want["b"][t]) & FLIP[0] else left
            want["u"][t] -= left + right
    return edit


def decide(recs, sign, sure=False):
    """{signature: [side answer or None]} by majority of the frames that ask;
    sure: whatever the other frames say."""
    out = {}
    for g in np.unique(sign):
        r = recs[sign[recs["time"]] == g]
        sides = []
        for k in range(4):
            s = r["side"][:, k]
            want = s[s["state"] == WANT]
            # A ray's end is a cut one wherever it hangs, seen as such or not.
            rays = len(want) and 2 * (want["kind"] == RAYS).sum() > len(want)
            keep = 0 if rays or sure else int((s["state"] == KEEP).sum())
            if not len(want) or keep > len(want):
                sides.append(None)
                continue
            votes = Counter(zip(want["kind"].tolist(), want["inset"].tolist()))
            kind, inset = votes.most_common(1)[0][0]
            other = [(n, q) for q, n in votes.items() if q[0] == MIRROR and q[1] <= inset + 2]
            # An uneven line is held only while it is too dim to tell.
            if kind == HOLD and 20 * sum(n for n, _ in other) >= len(want):
                _, (kind, inset) = max(other)
            sides.append((kind, inset))
        if any(sides):
            out[int(g)] = sides
    return out


def signatures(s, times):
    """One number per clock for the picture shown: its source and blend, or
    just the key where those slide."""
    keyed = np.searchsorted(times, np.arange(len(s)), "right") - 1
    seen, out = {}, np.zeros(len(s), int)
    source = [tuple(int(q[n]) for n in ("u", "v", "du", "dv")) for q in s]
    for t in range(len(s)):
        q, b, k = s[t], int(s[t]["b"]), keyed[t]
        slides = b & 32 and k + 1 < len(times) and times[k + 1] < len(s) and \
            source[times[k]] != source[times[k + 1]]
        what = (k,) if slides else source[t]
        out[t] = seen.setdefault((slides, what, bytes(q["m"][[0, 2, 3]]), b & 0x103F4F03), len(seen))
    return out


def widen(recs, sign, sure):
    """The records with what a paired or split turn needs besides: it shows a
    quarter more on every side. A full-screen picture's answers hold for it,
    they only reach further out; a side that is wide enough there, but not at
    0.8, gets the answers of 0.8. When a piece shows in the full screen goes by
    what that asked itself (Picture.plain)."""
    recs, first = recs.copy(), decide(recs, sign, sure)
    side, far, group = recs["side"], recs["far_side"], sign[recs["time"]]
    for g in np.unique(group):
        for k in range(4):
            mine = np.flatnonzero(group == g)
            free = np.isin(side["state"][mine, k], (FREE, SHOWN))
            if free.all():
                side[mine, k] = far[mine, k]
                continue
            side["need"][mine, k] = far["need"][mine, k]
            answer = first.get(int(g), [None] * 4)[k]
            more = mine[(side["state"][mine, k] == FREE) & (far["state"][mine, k] == WANT)]
            if answer:
                side["state"][more, k] = WANT
                side["kind"][more, k], side["inset"][more, k] = answer
                side["sight"][more, k] = 0  # rays keep their steps
    for k in (0, 1):
        if not recs["row"][:, k].any():
            recs["row"][:, k] = recs["far_row"][:, k]
    return recs


def ends(place):
    """The sides that a place is out of."""
    return [2 * k + o for k, o in enumerate(place) if o >= 0]


class Picture:
    """How one picture goes on: `tracks`, as (keys, index of the parent in this
    list or -1). recs: what the frames ask of it. how: see wide_cases.py."""

    def __init__(self, c, sq, track, recs, how, stats):
        self.c, self.stats, self.over = c, stats, how == OVER
        self.tracks, self.made, self.touched = [], {}, {}
        self.s, self.n, self.times = sq.sample(track), sq.length, sq.times(track)
        self.bank = sq.bank
        recs = recs[recs["time"] < self.n].copy()
        if self.over:
            left = recs["side"]["state"][:, 0]
            left[(left == SHOWN) | (left == AWAY)] = WANT
        if how == MASKED:
            recs["side"]["inset"][recs["side"]["kind"] == MIRROR] = 0
        self.sign = sign = signatures(self.s, self.times)
        self.plain = recs["side"].copy()  # what the full screen asks
        # The clocks where 0.8 asks nothing of a side: there pieces are no longer than the full screen needs.
        self.near = np.zeros((self.n, 4), bool)
        self.asks = WANT, CLEAR, KEEP, AWAY
        if recs["far_seen"].any():
            recs = widen(recs, sign, how == SURE)
            self.near[:] = True
            np.logical_and.at(self.near, recs["time"], ~np.isin(recs["far_side"]["state"], self.asks))
        self.recs, self.by_time = recs, defaultdict(list)
        for j, t in enumerate(recs["time"].tolist()):
            self.by_time[t].append(j)
        form = self.s.copy()  # what a picture's pieces go by
        for f in ("x", "y", "sx", "sy", "rot"):
            form[f] = 0
        self.form = np.unique(np.frombuffer(form.tobytes(), f"V{SPRITE.itemsize}"), return_inverse=True)[1].ravel().tolist()
        answers = decide(recs, sign, how == SURE)
        if answers:
            self.lay_sides(answers)
        for k in (0, 1):
            row = recs["row"][:, k]
            if row.any():
                self.lay_row(sq.child(track), *np.median(row[np.abs(row).sum(1) > 0], axis=0))

    def lay_sides(self, answers):
        every, ways, shut = np.ones(self.n, bool), self.reaches(answers), {}
        for place in PLACES:
            if min(place) >= 0:
                # Where a side had to go, so does the corner beside it.
                both = [shut[k] for k in ends(place) if shut.get(k) is not None]
                self.lay(place, answers, ways, every, None, np.logical_or.reduce(both) if both else None)
                continue
            k, = ends(place)
            side, time = self.recs["side"][:, k], self.recs["time"]
            # A picture that turns opaque folds further in, or its dim last line shows as a seam.
            now = np.array([a[k][1] if (a := answers.get(int(g))) and a[k] and a[k][0] == MIRROR else 999 for g in self.sign])
            want = side["state"] == WANT
            deep = want & (side["kind"] == MIRROR) & (side["inset"] > now[time])
            fold = np.zeros(self.n, bool)
            fold[time[deep]] = True
            fold[time[want & ~deep]] = False
            if fold.sum() < FOLDS:
                fold[:] = False
            lost = np.zeros(self.n, bool)
            shut[k] = self.lay(place, answers, ways, ~fold, lost)
            # Where one way for the whole picture would show, what those clocks ask for themselves.
            for clocks in (lost, fold):
                second = self.own_way(k, answers, clocks, clocks[time] & want)
                if second:
                    self.lay(place, second, self.reaches(second, clocks), clocks)
                    if shut[k] is not None:
                        shut[k] &= ~clocks

    def own_way(self, k, answers, clocks, asks):
        """{signature: sides}: what those clocks ask most for side k, if not the answer."""
        second = {}
        for g in np.unique(self.sign[clocks]).tolist():
            votes = Counter((int(a["kind"]), int(a["inset"]))
                            for a in self.recs["side"][:, k][asks & (self.sign[self.recs["time"]] == g)])
            votes.pop(answers[g][k] if g in answers else None, None)
            if votes:
                second[g] = [votes.most_common(1)[0][0] if e == k else None for e in range(4)]
        return second

    def reaches(self, answers, clocks=None):
        """How far each answer has to go, and in how many copies: at any size,
        and for the full screen alone."""
        return [{g: self.reach(g, sides, clocks, asked) for g, sides in answers.items()}
                for asked in (self.recs["side"], self.plain)]

    def reach(self, g, sides, clocks, asked):
        time, side = self.recs["time"], self.recs["side"]
        inside = self.sign[time] == g
        if clocks is not None:
            inside &= clocks[time]
        q = self.s[np.argmax(self.sign == g)]
        flags, reach, copies = int(q["b"]), [0] * 4, [0] * 4
        for k, a in enumerate(sides):
            if not a:
                continue
            axis = k >> 1
            # Rays go in a set number of steps: no longer than has to be.
            far, those = (side["sight"], side["state"] == WANT) if a[0] == RAYS else \
                (asked["need"], np.isin(asked["state"], self.asks))
            need = far[:, k][inside & those[:, k]].max(initial=0) + a[1]
            reach[k] = int(min(need, 2040))
            if flags & MODE == 0x100 and flags & ALONGX << axis and not flags & SOLID:  # it repeats
                self.stats["repeats cut short"] += need > 500
                reach[k] = min(reach[k], 500)
            if a[0] == MIRROR:
                unit = int(q[("u", "v")[axis]]) - sum(b[1] for b in sides[2 * axis:2 * axis + 2] if b) - 1
                n = math.ceil(need / unit) if unit > 0 else 0
                self.stats["copies cut short"] += n > MOST_COPIES
                copies[k] = min(n, MOST_COPIES)
        return reach, copies

    def pieces(self, q, place, answer, reach, copies):
        """The pieces of sprite q past the sides of `place`."""
        key = q.tobytes(), place, tuple(answer), tuple(reach), tuple(copies)
        if key not in self.made:
            i2, i4 = ct.c_int * 2, ct.c_int * 4
            kind, inset = zip(*(a or (HOLD, 0) for a in answer))
            buf = np.zeros(64, PIECE)
            n = self.c.bake_pieces(key[0], self.bank, i2(*place), i4(*kind), i4(*inset),
                                   *(i2(*(q[2 * k + o] if o >= 0 else 0 for k, o in enumerate(place)))
                                     for q in (reach, copies)), buf.ctypes.data, len(buf))
            if n < 0:
                self.stats[{-2: "tinted ramps", -3: "too many pieces"}[n]] += 1
            self.made[key] = buf[:max(n, 0)]
        return self.made[key]

    def lay(self, place, answers, ways, clocks, lost=None, cut=None):
        """All pieces past the sides of `place` at the clocks given. ways: see
        reaches. lost, cut: see add; returns the clocks where the first had to
        go, if there was one."""
        sides, found = ends(place), {}
        for g, answer in answers.items():
            if all(answer[k] for k in sides) and (len(sides) == 1 or all(answer[k][0] != RAYS for k in sides)):
                q = self.s[np.argmax(self.sign == g)].copy()
                found[g] = len(self.pieces(self.formed(q), place, answer, *ways[0][g]))
        if cut is None:
            cut = np.zeros(self.n, bool)  # they come nearest first
        ready, shut = {}, None
        for i in range(max(found.values(), default=0)):
            def find(t):
                g = int(self.sign[t])
                if not clocks[t] or i >= found.get(g, 0):
                    return None
                way = int(self.near[t, sides].any() and all(ways[1][g][0][k] for k in sides))
                key = self.form[t], g, way
                if key not in ready:
                    ready[key] = self.pieces(self.formed(self.s[t].copy()), place, answers[g], *ways[way][g])
                return ready[key][i] if i < len(ready[key]) else None
            self.add(find, sides, answers, cut if len(sides) == 1 or cut.any() else None, lost if not i else None)
            if not i:
                shut = cut.copy()
        return shut

    @staticmethod
    def formed(q):
        for f in ("x", "y", "sx", "sy", "rot"):
            q[f] = 0
        return q

    def lay_row(self, like, dx, dy):
        """The picture is the last of a row, which goes on in steps."""
        for i in range(1, MOST_ROW + 1):
            def find(t):
                w = np.zeros((), PIECE)
                w["p"] = like[t]
                w["p"]["x"], w["p"]["y"] = round(i * dx), round(i * dy)
                return w
            if not self.add(find, []):
                break

    def add(self, find, sides, answers=None, cut=None, lost=None):
        """One role: find(t) gives its piece at clock t, or None. cut: clocks
        where a nearer piece had to go, and so must this. lost: clocks where a
        side goes on, but this piece would show in 4:3's part. False: it never
        shows."""
        n, along = self.n, 0
        want, show, chain = np.zeros(n, SPRITE), np.full(n, -1), np.zeros(n, int)
        for t in range(n):
            w = find(t)
            if w is None:
                want[t], show[t] = want[t - 1] if t else DEFAULT, 0
                continue
            want[t], chain[t], along = w["p"], w["chain"], int(w["along"])
            goes, stays = self.uses(t, w.tobytes(), sides, answers, lost)
            # The few parts that show this edge in 4:3 as well must not
            # leave the many others without it.
            if cut is not None and cut[t]:
                show[t] = 0
            elif goes > FEW * stays:
                show[t] = 1
            elif stays:
                show[t] = 0
                if cut is not None:
                    cut[t] = True
        show[self.s["b"] & np.uint32(HIDDEN) > 0] = 0
        parent, links = -1, []
        for link in range(chain.max()):  # nodes that only scale stand between
            h = np.full(n, DEFAULT)
            h["b"] = HIDDEN
            h["sx" if not along else "sy"] = np.where(chain > link, 4096 * CHAIN, 4096)
            if not link:
                h["x"], h["y"] = want["x"], want["y"]
            links.append(keys_of(h, np.ones(n, int), [0]))
            for _, q in links[-1]:
                q["b"] &= ~np.uint32(WIDE)
        if links:
            want["x"] = want["y"] = 0
        keys = keys_of(want, show, self.times)
        if keys is None:
            return False
        for q in links + [keys]:
            self.tracks.append((q, parent))
            parent = len(self.tracks) - 1
        self.stats["pieces"] += 1
        return True

    def uses(self, t, piece, sides, answers, lost):
        """In how many frames a piece may show at clock t, and in how many not:
        of the full screen, else of those that only 0.8 shows."""
        told = [[0, 0], [0, 0]]
        for j in self.by_time.get(t, ()):
            r = self.recs[j]
            low = min((int(r["side"]["bottom"][k]) for k in sides), default=112)
            for small, window, state in ((0, r["seen"], self.plain[j]["state"]), (1, r["far_seen"], r["side"]["state"])):
                if small and not window.any():
                    continue
                m = r["m"].tobytes()
                key = piece, m, window.tobytes(), low
                if key not in self.touched:
                    self.touched[key] = self.c.bake_touch(m, piece, 16.0, low, *window.tolist())
                hit = self.touched[key]
                if not hit:
                    continue  # nothing of it is in sight here
                states = {int(state[k]) for k in sides}
                answer = [answers[int(self.sign[t])][k] for k in sides]
                if any(a[0] == RAYS for a in answer):
                    states -= {KEEP, AWAY}
                if self.over and 0 in sides:
                    hit &= ~1
                if hit & 1 and lost is not None and WANT in states:
                    lost[t] = True
                # One that starts within the picture shows there unasked.
                idle = any(a[1] for a in answer) and WANT not in states
                told[small][bool(hit & 1 or {SHOWN, JOINED, AWAY, KEEP} & states or idle)] += 1
        return told[0] if any(told[0]) else told[1]


class Baker:
    timeline = Timeline

    def __init__(self, tmp, name="wide_bake"):
        self.sc = scanner(tmp, name)
        self.common = common()
        self.stages = [media("TRICMN", n)[0] for n in (2, 3, 4)]
        self.buf, self.pushes = np.zeros(4096, DRAW), unit_pushes()
        self.drawn, self.views = wide_strips.listed(), cutin_views()
        self.seen = View.in_dll(self.sc.c, "play_view")  # what the next frame is seen by
        self.start("TWP")

    def start(self, name, n=None, small=False):
        """What holds for one file, so that none is left over from the last.
        small: it may play at SMALL, too."""
        self.name, self.case = name, CASES.get((name, n), Case())
        self.rows, self.parts = self.drawn.get((name, n), ()), {}  # what is drawn by hand
        # The one view of a cut-in, which has no camera.
        self.place = None if name in ("TWP", "TRICMN") else VIEWS["right"] if name == "TICI" else \
            VIEWS["centre"] if self.rows else self.views[name, n]
        self.still = bool(self.rows) and not self.place  # no shot is enlarged
        # Triple attacks fill the screen; what is drawn by hand reaches no further than that.
        self.small = small and name == "TWP" and not self.rows
        self.faint = {}  # {(handle, track): the clocks it is half clear}
        for flag, on in (("bake_still", self.still), ("bake_low", self.case.low),
                         ("play_cutin", self.place and self.place[0] > 1)):
            ct.c_int.in_dll(self.sc.c, flag).value = bool(on)

    def library(self, d, blocks):
        self.sc.c.clear_seqs()
        sources = [(d, blocks)] + ([] if self.place else [self.common])
        if self.name == "TWP":
            sources += [(s, [(TRIPLE + n, 0, len(s))]) for n, s in enumerate(self.stages)]
        return Library(self.sc, sources)

    def triples(self, lib):
        """((stage bank, sequence, attacker), its frames) of the triple attacks
        that play this TWP, for each place it can have among the three: TRICMN
        2 to 4 mount groups 0 to 5 of its bank 3, and it has no camera of its
        own. The weapons flagged for triple attacks (COMPDATA) name just these
        files."""
        if self.name != "TWP" or 3 not in lib.res or tops(lib):
            return
        for stage in range(len(self.stages)):
            for index in TRIPLE_TOPS:
                for member in range(3):
                    frames = self.timeline(lib)
                    frames.member = member
                    yield (TRIPLE + stage, index, member), frames.play(lib.seq(TRIPLE + stage, index))

    def frame(self, frame):
        half, new = ct.c_float.in_dll(self.sc.c, "bake_half"), None
        for small in (1, SMALL) if self.small else (1,):
            half.value = HALF169 / 2 / small
            n = self.sc.c.bake_frame(*instances(frame), 1.0, self.buf.ctypes.data, len(self.buf))
            require(n >= 0, "draws")
            if new is None:
                new = np.zeros(n, ASKED)
                for f in DRAW.names:
                    new[f] = self.buf[f][:n]
            else:
                require(n == len(new) and (self.buf["track"][:n] == new["track"]).all(), "the same draws at 0.8")
                for f in ("side", "row", "seen"):
                    new["far_" + f] = self.buf[f][:n]
        half.value = HALF169 / 2
        if self.rows:
            for r in new[(new["alpha"] > 0) & (new["alpha"] < 0.99)]:
                self.faint.setdefault((int(r["handle"]), int(r["track"])), set()).add(int(r["time"]))
        # Says nothing about where a picture ends, nor does which part plays it.
        new["alpha"] = new["inst"] = new["order"] = 0
        return new

    def look(self, view=PLAIN):
        self.seen.zoom, self.seen.shift, self.seen.lift = view
        self.seen.half, self.seen.layer = HALF169, 0

    def view(self):
        return self.seen.zoom, self.seen.shift, self.seen.lift

    def play(self, lib, key):
        """(clock, frame, view) of one top sequence; self.seen is set to it."""
        for k, (clock, frame) in enumerate(self.timeline(lib).play(lib.seq(*key))):
            if self.place and self.place[0] == 1:  # shots.txt frames an enlarged one
                self.look(self.place)
            elif self.still:
                self.look()
            else:
                self.sc.c.step_view(*instances(frame), 1.0, not k)
            yield clock, frame, self.view()

    def asks(self, lib):
        """What the frames of a script ask, each once: records that name a clock
        of a sequence, whatever part plays it. And the views that are not
        plain: {top sequence: {clock: view}}."""
        found, views = [np.zeros(0, ASKED)], {}
        self.faint.clear()
        for key in tops(lib, self.place):
            seen = {}
            for clock, frame, view in self.play(lib, key):
                found.append(self.frame(frame))
                seen[clock] = view
            if any(v != PLAIN for v in seen.values()):
                views[key] = seen
        self.look()
        for _, frames in self.triples(lib):
            found += [self.frame(frame) for _, frame in frames if any(q[5]["data"] is lib.data for q in frame)]
        return np.unique(np.concatenate(found)), views

    def seen_strips(self, lib, recs):
        """{(name, side): which drawn texels some frame shows}, and the names
        whose keys shade them from end to end."""
        out, ramps = {}, set()  # to the last row: behind a cut-in the message window is half clear
        for seq in lib.seqs.values():
            if seq["data"] is not lib.data:
                continue
            sq = Sequence(self.sc.c, seq)
            for r in recs[recs["handle"] == seq["handle"]]:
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

    def strips(self, sq, track, recs):
        """(keys of each strip that hangs on one picture, the clocks it has some,
        shorter's cuts or {}). recs: what the frames ask of the track. A picture
        that is half clear at some time may neither lie under its strips there nor
        end in its last line, which the art often has darker."""
        s = sq.sample(track)
        faint = self.faint.get((int(recs["handle"][0]), track), ())
        at, cuts = {int(r["time"]): r["m"] for r in recs}, {}
        cut = any((t in faint or wide_strips.soft(s[t])) and set(wide_strips.shows(row, s[t], m)) & {"left", "right"}
                  for t, m in at.items() for row in self.rows)
        roles = []  # [(want, show)]: the first strip of each clock, the second, ...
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
                laid = [wide_strips.sprite(row, q, p, self.sc.c.bake_copy, k, t in faint, joint.get(k, 0) > 0) for k, p in of]
                laid = [q for q in laid if q is not None]
            for i, strip in enumerate(laid):
                if i == len(roles):
                    roles.append((np.zeros(sq.length, SPRITE), np.zeros(sq.length, int)))
                roles[i][0][t], roles[i][1][t] = strip, 1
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

    @staticmethod
    def laid(roles, times):
        return [(keys, -1) for keys in (keys_of(*role, times) for role in roles) if keys]

    def pushed(self, sq, track, rows):
        """The track of a unit with the pushes in cx and cy (push_mounted in
        wide_units.c). Its keys and commands stay. Where a push lies between two
        keys, every clock there gets the key the game would work out; or, when
        that has a scale or turn no key can hold, the push slides from the one to
        the other (BOX_SLIDES), which 4:3 does not read."""
        seq, cam, d, c, m = sq.seq, sq.seq["cam"], sq.seq["data"], self.sc.c, (ct.c_float * 6)()
        require(cam, "a unit in a scene")
        s, frame = sq.sample(track).copy(), (Inst * 1)()
        i, p, _ = sq.place(track)
        kind, up = d[p + 1], parent(d, seq["seq"], i, p) + cam
        require(kind in (128, 129), "a unit's track")
        told = dict(seq["cmds"][track])
        times, marks = sorted(told), set(told)
        far = np.array([push_at(rows, t) for t in range(sq.length)] + [0.0])

        def write(t, far):
            frame[0].handle, frame[0].time, frame[0].owner = seq["handle"], t, -1
            c.bake_frame(frame, 1, 1.0, self.buf.ctypes.data, len(self.buf))
            c.node_matrix(0, up, m)
            xx, xy, yx, yy = (2, 0, 0, 1) if int(s["b"][t]) & UPRIGHT else m[:4]
            area = xx * yy - xy * yx
            s["cx"][t], s["cy"][t] = round(far * yy / area), round(-far * xy / area)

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
        return write_track([(t, s[t]) for t in sorted(marks)], kind, d[p + 4:p + 4 + HEAD[kind]], told)

    def sequence(self, seq, recs, views, pushes, stats):
        """New bytes for one sequence, or None. views: of its frames, where
        they are not plain. pushes: {track: rows} of its units."""
        c, cam, key = self.sc.c, seq["cam"], (seq["bank"], seq["index"])
        sq, added, own = Sequence(c, seq), {}, {}

        def replace(track, edit):
            require(track not in own, "a picture copied twice")
            keys, own[track] = sq.copy(track, edit)
            return [(keys, -1)]

        hows, strips = {t: how for (*at, t), how in self.case.tracks.items() if tuple(at) == key}, {}
        for track in np.unique(recs["track"]).tolist() if self.rows else ():
            # Such a picture goes on by its drawing and nothing else.
            mine = recs["track"] == track
            strips[track], clocks, cuts = self.strips(sq, track, recs[mine])
            if cuts:
                strips[track] = replace(track, shorter(cuts)) + strips[track]
            if hows.get(track) == VEIL:
                strips[track] = self.veil(sq, track, recs[mine])
            recs = recs[~mine | ~clocks[recs["time"]]]
        asks = recs["moved"] > 0
        for f in ("", "far_"):
            asks |= (recs[f + "side"]["state"] == WANT).any(1) | recs[f + "row"].any((1, 2))
        for track in np.unique(recs["track"][asks | np.isin(recs["track"], [t for t in hows if hows[t] == STRETCH])]).tolist():
            how, mine = hows.get(track), recs[recs["track"] == track].copy()
            if how == LEAVE:
                continue
            if how == STRETCH:
                mine["moved"] = 1
            side = mine["side"]
            if self.case.longer and (side["kind"][side["state"] == WANT] == RAYS).any():
                added[track] = replace(track, longer(mine))
                continue
            copy = replace(track, moved(mine)) if mine["moved"].any() else []
            # What goes on from a copy hangs on it.
            added[track] = copy + [(keys, up + len(copy)) for keys, up in Picture(c, sq, track, mine, how, stats).tracks]
        for track, new in strips.items():
            added[track] = added.get(track, []) + new
            stats["strips"] += len(new)
        require(not any(is_note(q) for new in added.values() for keys, _ in new for _, q in keys),
                "a piece that reads as a note")
        if views and self.name != "TICI":  # see cutin_views
            added[cam] = added.get(cam, []) + [(note(views), -1)]
            stats["notes"] += 1
        for track, rows in pushes.items() if cam else ():
            own[track] = self.pushed(sq, track, rows)
            stats["units pushed"] += 1
        if any(added.values()) or own:
            return write_sequence(seq["data"], seq, added, own)

    def bake(self, name, n, small=True):
        """(new bytes, what was done) for a member of TWP, TCI or TICI, or a
        stage of TRICMN (2 to 4). TRICMN's common pictures stay as they are
        there: most edges that go on in one script show in 4:3 in another.
        small: with what it needs at SMALL, if there is room."""
        stats = Counter()
        disc, blocks = d, _ = media(name, n)
        if not blocks:  # 64 bytes that say there is nothing
            return d, stats
        self.start(name, n, small)
        if self.case.split:
            d = split(disc, blocks, self.case.split)
            old, blocks = blocks, list(archive(name).resources(n, d))
            require_split(disc, old, d, blocks)
        lib = self.library(d, blocks)
        recs, views = self.asks(lib)
        if self.rows:
            d, self.parts = wide_strips.paint(d, blocks, self.rows, *self.seen_strips(lib, recs))
            lib = self.library(d, blocks)  # the scripts are as before
            recs, views = self.asks(lib)
        pushes, changed = self.pushes.get((name, n), {}), {}
        for key in pushes:
            lib.seq(*key)
        for key, seq in list(lib.seqs.items()):
            if seq["data"] is d:
                new = self.sequence(seq, recs[recs["handle"] == seq["handle"]], views.get(key), pushes.get(key, {}), stats)
                if new:
                    changed[key] = new
        room = min(q for q in ROOMS[name] if q >= len(disc))
        for less in (0, 1, 2):
            new = rebuild(d, blocks, changed, less)
            if len(new) <= room:
                break
        if len(new) > room and self.small:  # then at least the full screen
            new, stats = self.bake(name, n, False)
            stats["full screen only"] = 1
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
        changed = {SKY: self.sequence(seq, recs, None, {}, Counter())}
        for bank, lo, hi in blocks:
            part = block(d, bank, lo, hi, changed)
            require_plain_block(d, lo, hi, part, 0, len(part), self.sc.c.sample_key)
            new += part
            ends.append(len(new))
        new += d[blocks[-1][2]:]
        table = archive("TRICMN").read(0)
        ends += [q + len(new) - len(d) for q in words(table, 0, 5)[3:]]
        return struct.pack("<5I", *ends) + table[20:], new


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+", metavar="ARCHIVE:N")
    p.add_argument("--out", type=Path, default=ROOT / "work/analysis/wide-bake")
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        b = Baker(tmp)
        for file in args.files:
            name, n = file.split(":")
            new, stats = b.bake(name, int(n))
            (args.out / f"{name}{int(n):04d}.dat").write_bytes(new)
            print(file, len(media(name, int(n))[0]), "->", len(new), {k: v for k, v in stats.items() if v})


if __name__ == "__main__":
    sys.exit(main())
