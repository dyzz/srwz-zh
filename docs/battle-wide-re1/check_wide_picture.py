"""Whether the 16:9 picture of every battle frame is whole, without a picture:
the baked frames are composed in memory and judged by numbers.

    SRWZ_BAKED=DIR|SRWZ_DISC=ISO [SRWZ_EDITION=original|best]
        check_wide_picture.py [--only TWP:52 TCI] [--base ISO] [--also CSV] [--seen FILE] [--workers 8] [--csv FILE]

DIR is what bake_wide_library.py --files wrote, ISO a finished disc. Of a main
edition only what SP has not the same is looked at, and what CSV lists, a
table of bake_wide_library.py: the members of a Chinese disc that are other
than the Japanese; the others are seen with SP's TRICMN alone. --base: the disc
before anything was baked, the Japanese unless given. FILE keeps what was found, by the bytes of the member and of
this program; what it has already is not looked at again. check_wide_discs.py
runs this for all three. Both unreviewed findings and known faults fail the
check. Only reviewed art is accepted.

It sees what the margins past 4:3 show, over black and over grey, and knows none
of the rules that made it (tests/wide_check.c). A line per fault:

  end     a picture stops in the margin, straight and in plain sight, or
          a seam beside a piece shows, or a picture however busy stops
          against the bare ground. Not one that 4:3 shows as well, at another
          clock, nor a line that goes on inside 4:3.
  border  what 4:3 shows stops at its border.
  bar     an upright bar from top to bottom, lighter or darker than its sides.
  part    a piece of an upright end or of the border, 20 rows or more: a limb
          that stops at it, though most of the line shows nothing.
  front   an upright edge almost from top to bottom: what is on one side of it
          is missing on the other, and that side is plain.
  lower   a cut-in ends abruptly behind the translucent dialogue window,
          leaving a strong upright line at the foot of a margin.
  gap     a sloping backdrop leaves a bottom corner exposed. Compare two
          ground colours to distinguish open ground from glow and smoke.
  wrap    a bright streak outside the view crosses the screen through GS
          coordinate wrap. For a TRI camera compare the same layer in
          4:3. Keep new crossings and streaks visible only in the wings.
  flash   an abrupt, high-contrast cut in a single pose. Checked every clock,
          including the clocks between the usual samples.
  pulse   a broad block appears in a margin between adjacent clocks while
          the original drawing in that margin barely changes. Compare both
          poses at the baked camera so a moving view alone cannot cause it.
  outgoing  a previously extended picture stops short as a child continues
          under the wipe at the end of a group. The clock is the child's,
          after the camera stops.
  waits   a picture of the disc's own stays put in the margin for WAIT clocks or
          more, and never shows inside 4:3 meanwhile: parked there, for all that
          the disc could know unseen (scan_wide_waits.py). A drawing that is out
          there whole is told sooner, and however small if it stays long.
  sliver  a narrow, stationary edge fragment remains after a group has
          moved offscreen. Measured on the final composed pixels.
  streak  a speed line waits in the margin before a fast entry.
  carry   pieces from the preceding pose jump together into a margin
          and remain there during a new shot.
  peek    a tip, however small, stands by itself at the rim for a few clocks
          before the drawing leaps in, or after it has leapt out.
  arrival a large object appears early, or a stationary tip in the
          margin marks a fast entry before the rest of the group.
  loop    an effect loops in the margin after the unit it belongs to has left.
  remnant parts leave together in a cut-in or a fast object comes to
          rest at the edge after it has left the original view.
  beam    a long additive ray has a bright core ending in the margin.
  slim    a chain, a rope or a rod ends in the margin and stays there: too few
          rows for an end.
  flat    a vertical strip of a cut-in has lost shaded detail at the rim.
  inside  the middle of the 16:9 picture is not what the disc shows there.
  spread  a plain fill with an end on the screen that the disc's program, not its
          script, shows 4/3 as wide as the pictures it belongs to. The frames
          that all the others are told from have it so as well.
  raw     the disc's own drawing has paint right up to an upright end of its
          texture, 4:3 never shows that end, and in a margin nothing takes it
          up. Told from the texture and not from the colours about it: a dark
          figure cut off in smoke of its own colour is no `end`.
  cut     the same where the picture lies askew, where the drawing stops a few
          lines before the end of its texture, or just within the 4:3 border.
  seam    the same inside a texture: the drawing stops along an upright line
          of it, and another part of the sheet or nothing comes next.
  leap    a firm picture hangs in the margin for some clocks, less than `waits`
          asks for, before it leaps into the picture or after it leapt out of it:
          scan_wide_leaps.py. Also checks a single-clock return from a hold
          before entry, measuring exposed pixels instead of coarse cells.
  stump   a limb, a chain or a hull crosses the 4:3 border and ends before the
          16:9 one, where 4:3 never shows that end and nothing goes on from it:
          scan_wide_stumps.py.
  loose   a chain or a limb ends in the margin where the disc has the hand that
          holds it: that was pushed out (wide-parked.csv) and left it behind.
  stray   something else on the sheet, which 4:3 never shows, lies within the
          frame of a picture: scan_wide_strays.py.
  idle    a whole machine stands by past the border for a good while with only a
          corner in 4:3: scan_wide_idles.py.
  aside   a cut-in was moved to a side although its drawing is broad and lies
          about the middle: the other side is left empty.
  close   a shot was enlarged more than the ends of the disc's drawings ask for.
          Length is the zoom and contrast the one that would do, in hundredths.

wide-picture-known.csv lists what was looked at, by SP's numbers: `art` is as
drawn, or as only this drawing has it, and passes; `fault` is one still to be
mended, and is counted apart. A row passes what lies at its place, x, and at its
clock and is no larger than it was, not all of its kind in that sequence: else
what breaks beside a drawn line passes with the line. One-clock leaps
require an exact match in reviewed-edges.csv, including the layer, camera,
size, position and timing. Not seen: units,
backgrounds, HUD and dialogue. A short, low-contrast cut can still be missed.
"""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
import ctypes as ct
from functools import lru_cache
from hashlib import sha256
import json
import multiprocessing
from pathlib import Path
import subprocess
import sys
import time
from tempfile import TemporaryDirectory

import numpy as np

from script_assets import (ARCHIVES, Archive, BAKED, DISC, DOC, EDITION, JP, ROOT, read_table, fills_kept, resource,
                           sp_number, sp_numbers, tracks)
from wide_player import BG, Player, archive, instances, media, shot, tops
from wide_tracks import HIDDEN, compiled, native, read_track
from reviewed_returns import reviews
from scan_wide_idles import idles
from scan_wide_leaps import leaps
from scan_wide_strays import strays
from scan_wide_stumps import let_go, stumps
from scan_wide_waits import SEEN, streaks, waits

before = JP  # the disc that nothing was baked into
KNOWN = DOC / "wide-picture-known.csv"
BREAK = np.dtype([(k, "<i4") for k in "handle track side part disc up right rows steps ridges both other on".split()]
                 + [(k, "<f4") for k in "x y much thin bare score beside bulk".split()] + [("oblique", "<i4")])
SLIM = np.dtype([("handle", "<i4"), ("track", "<i4"), ("x", "<f4"), ("y", "<f4"), ("much", "<f4"),
                 ("links", "<i4"), ("beam", "<i4")])
RAW = np.dtype([(k, "<i4") for k in "handle track end inside outside".split()] + [(k, "<f4") for k in "much x rows".split()])
SEAM = np.dtype([(k, "<i4") for k in "handle track right column".split()] + [(k, "<f4") for k in "rows x".split()])
SIDES = "left", "right", "top", "bottom", "border", "bar", "front", "gap", "lower"
EVERY = 2       # clocks; the triple attacks, whose pictures are mostly shared, EVERY * 3
LEAST = 20      # rows or columns an end is broken for
ALL = 2**64 - 1
RAW_CLOCKS = 12  # that an end has to show
CUT = 16, 30, 40  # clocks, rows and step of one that is only a cut when looked at closely
ABOUT, BROAD = 60, 250  # units, of 853 across: aside
CLOSER = 0.12    # than the disc's drawings need: close
WAIT = 24       # clocks that a picture has to wait to be told
AGAIN, POPS, SOON, LONG = (3, 10), (8, 10), (12, 10), (36, 2)  # clocks and cells of one whose whole drawing is out there; the first if it is pushed from just there on other clocks, the second if it comes or goes there at once
PEEK, RIM = (3, 3), (426, 53)  # clocks and cells of a tip that has the rim to itself; the picture it is looked for in, and its margin
HELD, SWAY = 8, 32  # clocks a slim end stays, within so many units, to be told
CELLS = 107, 23  # frame_cells: 8 by 8 units each
WING = 13       # whole cells outside 4:3 on each side
INSET = 3       # neighbours just inside the 4:3 edge
AREA, RISE = 96, 65  # cells and contrast of a sudden block in a wing
MIDDLE = slice(16, 91)  # of the columns: what is safely inside 4:3
UNLIKE, MOST = 20, 4    # of 255: how much a cell has to differ; how many have to
PLACE, CLOCKS, GROWN = 16, 12, 1.25  # how far from what was looked at, in units and clocks, and how much larger, one may be


def margins(pic):
    width = WING + INSET
    return np.stack((pic[:, :width], pic[:, -width:][:, ::-1])).astype(np.int16)


def visits(frames):
    """A parent clock can stay put while a child runs. Pair the same
    occurrence on the two discs, not the last pose with the first."""
    last, repeat = None, 0
    for top, clock, frame, only in frames:
        repeat = repeat + 1 if last == (top, clock) else 0
        last = top, clock
        yield (top, clock, repeat), frame, only


def pulses(previous, current):
    """Two pairs of (baked, original) views. A changed camera, a flash in
    the source, or a whole layer sliding across the edge is common. Only
    report a large new discrepancy over an almost stationary drawing."""
    wide, source = previous
    now, base = current
    original = base - source
    applied = (now - wide)[:, :, :WING]
    motion = np.abs(original[:, :, :WING]).max(3)
    change = np.abs(applied).max(3)
    rise = (np.abs(now - base).max(3) - np.abs(wide - source).max(3))[:, :, :WING]
    for side, hit in enumerate((motion <= 12) & (change >= RISE) & (rise >= RISE)):
        area = int(hit.sum())
        if area < AREA or (motion[side] > 12).sum() * 3 > area:
            continue
        if (hit.sum(1) >= 6).sum() < 10 or (hit.sum(0) >= 8).sum() < 6:
            continue
        # A full-screen flash stops at the source's own border. Correctly
        # extending it makes the outer cells change in the *same direction*
        # as the adjacent original cells on the same line.
        along = original[side, :, WING:]
        matches = np.abs(applied[side, :, :, None] - along[:, None]).max(3) <= 40
        strong = np.abs(along).max(2) >= 50
        if (hit & (matches & strong[:, None]).any(2)).sum() * 2 >= area:
            continue
        col = np.nonzero(hit)[1].mean()
        if side:
            col = CELLS[0] - 1 - col
        yield SIDES[side], area, round(float(rise[side][hit].mean())), round(float(col - CELLS[0] // 2) * 8)


def outgoing_cameras(lib):
    """Only the last camera in a group can be held through a wipe.

    In particular, if the target reaction has two shots, the first
    hands control directly to the second. A shot shared by several
    groups can still be the last shot in one of them.
    """
    if 2 not in lib.res:
        return
    r = lib.res[2][0]
    last = {r.items[b - 1][0] for a, b in zip(r.groups, r.groups[1:]) if a < b}
    for bank, seq in tops(lib):
        if bank == 2 and seq in last:
            yield bank, seq


def flattened(picture, source):
    """A held column in a cut-in can cover the real, curved outline of a
    visor. Look for a band of horizontal runs in place of shaded detail.
    Require vertical contrast too: a plain backdrop is often correct."""
    for side, a, b in zip(SIDES, margins(picture), margins(source)):
        p = a[:, :4]
        q = b[:, :4]
        flat = np.ptp(p, axis=1).max(1) <= 3
        detail = np.ptp(q, axis=1).max(1) >= 36
        difference = np.abs(p - q).max(2)
        hit = flat & detail & (difference.max(1) >= 40)
        if hit.sum() < 4 or not (hit[:-3] & hit[1:-2] & hit[2:-1] & hit[3:]).any():
            continue
        if np.ptp(p[hit, 0], axis=0).max() >= 60:
            yield side, int((difference[hit] > UNLIKE).sum()), int(difference[hit].max()), (-1 if side == "left" else 1) * 408


def held_columns(hits):
    """One report per run on each side. A changing pose can briefly
    lower the contrast. Preserve the worst sample and count only hits."""
    for (top, side), rows in hits.items():
        start = 0
        for i in range(1, len(rows) + 1):
            if i == len(rows) or rows[i][0] - rows[i - 1][0] > 2:
                clock, size, contrast, x = max(rows[start:i], key=lambda r: r[1])
                yield ("flat", *top[:2], -1, "", side, *top[:2], clock, i - start, size, contrast, x)
                start = i


def portrait_span(view):
    """Centre plus the interior of 4:3 after moving the portrait. An odd
    clock can be the only one that shows a bad expansion on a camera cut."""
    zoom, shift, _ = view
    mid = CELLS[0] // 2
    radius = (mid - MIDDLE.start) * 8 * zoom
    a = mid + int(np.ceil((shift - radius) / 8))
    z = mid + int(np.floor((shift + radius) / 8)) + 1
    return slice(max(0, min(a, MIDDLE.start)), min(CELLS[0], max(z, MIDDLE.stop)))


def copies(name, n):
    """A split adds one final sequence per affected bank, possibly shared."""
    from wide_cases import CASES
    case = CASES.get((name, sp_number(name, n)))
    return {bank: child for _, (bank, child) in case.split} if case else {}


class Checker(Player):
    code = "wide_check"

    def __init__(self, tmp):
        super().__init__(tmp)
        c = self.c = self.sc.c
        from wide_cases import picture_pushes  # here: program() is no hash of the tables, whose rows change the bytes
        self.parked = picture_pushes()
        p, i, u = ct.c_void_p, ct.c_int, ct.c_uint64
        c.check_frame.argtypes = c.check_portrait.argtypes = [p, i, u, i, p, i]
        c.may_flash.argtypes = [p, i, u]
        c.spread_fills.argtypes = [p, i, p, i]
        c.raw_ends.argtypes = [p, i, p, i, i]
        keeps = (ct.c_int * 4).in_dll(c, "play_keeps")
        keeps[:] = [*fills_kept(), 0, 0, 0, 0][:4]
        c.frame_key.argtypes, c.frame_key.restype = [p, i], u
        c.check_inside.argtypes = [p, i, i, i, i, i, p]
        c.seam_ends.argtypes = [p, i, p, i]
        c.slim_ends.argtypes = [p, i, p, i]
        c.frame_cells.argtypes = [p, i, i, p, p]
        c.sample_cells.argtypes = [p, i, i, p, p, i]

    def start(self, name):
        super().start(name)
        self.place = self.cutin  # see waits
        self.original = None

    def original_data(self, name, n):
        # Each script can have hundreds of fitted tracks. Mapping each
        # back to 4:3 must not decompress the same member once per sequence.
        if self.original is None or self.original[:2] != (name, n):
            self.original = name, n, base(name).read(n, own=True)
        return self.original[2]

    def play(self, lib, key):
        for clock, frame in self.timeline(lib).play(lib.seq(*key)):
            yield clock, frame, None

    def frames(self, lib, every, triple_step=None):
        """(top sequence, clock, frame, the instances to look at)."""
        for key in tops(lib, self.cutin):
            for clock, frame in self.timeline(lib).play(lib.seq(*key)):
                if clock % every == 0:
                    yield key, clock, frame, ALL
        for key, frames in self.triples(lib):
            for clock, frame in frames:
                own = sum(1 << i for i, q in enumerate(frame) if q[5]["data"] is lib.data)
                if own and clock % (triple_step or 3 * every) == 0:
                    yield key, clock, frame, own

    def breaks(self, lib, flashes=None, *, screen=True):
        """{(top sequence or None, handle, track, side, part, margin, place): [(top, clock, BREAK)]}"""
        out, past, buf = defaultdict(list), {}, np.zeros(1024, BREAK)
        lower = {}
        for top, clock, frame, only in self.frames(lib, 1, 1):
            at = instances(frame)
            key = self.c.frame_key(*at), only
            regular = clock % (EVERY if only == ALL else 3 * EVERY) == 0
            # Consecutive clocks and different cameras can share a pose.
            # An odd clock must not consume its even sample.
            # None means the prefilter skipped the pose. It has not yet
            # had a full edge test. False means only flashes were checked.
            if key in past and (past[key] or not regular):
                continue
            if not regular and (flashes is None or (screen and not self.c.may_flash(*at, only))):
                past[key] = None
                continue
            check = self.c.check_portrait if top[0] == 7 else self.c.check_frame
            count = check(*at, only, LEAST, buf.ctypes.data, len(buf))
            if count == len(buf):
                raise ValueError("too many edges to check in a single pose")
            if flashes is not None and count and past.get(key) is None:
                for r in flash_edges(buf[:count]):
                    flashes.append((top, clock, r))
            past[key] = regular
            if not regular:
                continue
            for r in buf[:count].copy():
                if r["oblique"] < 0:  # short corner or wrapped strip, already checked
                    continue
                shared = r["side"] < 4
                # What no one picture is told from: each place by itself, or the largest hides the rest.
                place = 0 if shared else int(r["x"] // (2 * PLACE))
                if r["side"] == 8:
                    # A cut-in slides while the sleeve ends abruptly. Follow
                    # that edge across bins, without joining different shots.
                    location = top, int(r["right"])
                    x = float(r["x"])
                    last, at, start = lower.get(location, (clock, x, clock))
                    place = start if clock - last <= 2 * EVERY and abs(x - at) <= 2 * PLACE else clock
                    lower[location] = clock, x, place
                out[None if shared else top, int(r["handle"]), int(r["track"]), int(r["side"]), int(r["part"]), int(r["right"]), place].append((top, clock, r))
        return out

    def spread(self, lib):
        """A fault for each fill and margin, where it is furthest off."""
        found, buf = defaultdict(list), np.zeros((64, 4), "<f4")
        if not fills_kept():
            return
        for top, clock, frame, _ in self.frames(lib, EVERY):
            for handle, track, x, was in buf[:self.c.spread_fills(*instances(frame), buf.ctypes.data, len(buf))].tolist():
                found[int(handle), int(track), x > 0].append((abs(x - was), clock, top, x))
        seqs = {s["handle"]: s for s in lib.seqs.values()}
        told = set()
        for (handle, track, right), seen in found.items():
            off, clock, top, x = max(seen, key=lambda s: s[0])
            own = seqs.get(handle)
            where = handle, right, clock, round(x / 8)
            if where in told:  # the layers of one panel, and its mirrored other half
                continue
            told.add(where)
            yield ("spread", *((own["bank"], own["index"], self.script_track(own, track)) if own else (*top[:2], -1)), "",
                   "right" if right else "left", *top[:2], clock, len(seen) * EVERY, round(off), 0, round(x))

    def raw(self, lib, deep=False):
        """deep: the cuts that lie askew, short of the texture's end or just within 4:3."""
        kind, least, large, step = ("cut", *CUT) if deep else ("raw", RAW_CLOCKS, 12, 6)
        ends, buf = defaultdict(list), np.zeros(8192, RAW)
        for top, clock, frame, only in self.frames(lib, EVERY):
            own = {q[0] for i, q in enumerate(frame) if only >> i & 1 and q[5]["data"] is lib.data}
            for r in buf[:self.c.raw_ends(*instances(frame), buf.ctypes.data, len(buf), deep)].copy():
                if r["end"] >= 0 and int(r["handle"]) in own:
                    ends[top, int(r["handle"]), int(r["track"]), int(r["end"])].append((clock, r))
        seqs, worst = {s["handle"]: s for s in lib.seqs.values()}, {}
        for (top, handle, track, end), seen in ends.items():
            shows = int(np.bitwise_or.reduce([r["inside"] for _, r in seen]))  # in 4:3, at any clock
            bad = [((int(r["outside"]) & ~shows).bit_count() * float(r["rows"]), clock, r) for clock, r in seen if r["much"] >= step]
            bad = [b for b in bad if b[0] >= large]
            if len(bad) * EVERY < least:
                continue
            size, clock, r = max(bad, key=lambda b: b[0])
            own = seqs[handle]
            row = (kind, own["bank"], own["index"], self.script_track(own, track), SIDES[end], "right" if r["x"] > 0 else "left",
                   *top[:2], clock, len(bad) * EVERY, round(size), round(float(r["much"])), round(float(r["x"])))
            if size > worst.get(row[:6], (0,) * 13)[10]:  # the same child under several tops is one
                worst[row[:6]] = row
        yield from worst.values()

    def seam(self, lib):
        """The longest of each line, where no clock has it inside 4:3."""
        buf, worst = np.zeros(1024, SEAM), defaultdict(list)
        for top, clock, frame, only in self.frames(lib, EVERY):
            own = {q[0] for i, q in enumerate(frame) if only >> i & 1 and q[5]["data"] is lib.data}
            for r in buf[:self.c.seam_ends(*instances(frame), buf.ctypes.data, len(buf))].copy():
                if int(r["handle"]) in own:
                    worst[int(r["handle"]), int(r["track"]), bool(r["right"])].append((float(r["rows"]), top, clock, float(r["x"])))
        seqs = {s["handle"]: s for s in lib.seqs.values()}
        for (handle, track, right), seen in worst.items():
            if len(seen) * EVERY < RAW_CLOCKS:
                continue
            rows, top, clock, x = max(seen, key=lambda q: q[0])
            own = seqs[handle]
            yield ("seam", own["bank"], own["index"], self.script_track(own, track), "", "right" if right else "left",
                   *top[:2], clock, len(seen) * EVERY, round(rows), 0, round(x))

    def framing(self, name, n, lib):
        """aside and close: what the 16:9 view of a shot was for. Asks the disc's own data, seen as they are."""
        moved, zoomed = defaultdict(list), defaultdict(list)
        at, few = np.zeros(3, "<f4"), np.empty((CELLS[1], CELLS[0], 3), "u1")
        for top, clock, frame, only in self.frames(lib, 2 * EVERY):
            self.c.sample_cells(*instances(frame), 0, at.ctypes.data, few.ctypes.data, 1)
            if self.cutin and abs(at[1]) > 40:
                moved[top, bool(at[1] > 0)].append(clock)
            elif at[0] > 1.15:
                zoomed[top].append((clock, float(at[0])))
        if not moved and not zoomed:
            return
        data = self.original_data(name, n)
        if data == lib.data:
            return
        original = self.library(data, list(archive(name).resources(n, data)))
        asked = defaultdict(dict)
        for (top, right), clocks in moved.items():
            for clock in clocks:
                asked[top][clock] = "aside", right, 0
        for top, clocks in zoomed.items():
            for clock, zoom in clocks:
                asked[top][clock] = "close", None, zoom
        buf, edges = np.zeros(8192, RAW), np.zeros(1024, BREAK)
        lies, ok = defaultdict(list), defaultdict(list)
        for top, clock, frame, only in self.frames(original, 2 * EVERY):
            kind, right, zoom = asked.get(top, {}).get(clock, (None,) * 3)
            if kind == "aside":
                q = buf[:self.c.raw_ends(*instances(frame), buf.ctypes.data, len(buf), 0)]
                area = (q["inside"] + q["outside"]) * q["rows"]
                q, area = (a[(q["end"] < 0) & (area < 60000)] for a in (q, area))  # no backdrop
                if len(q) > 1 and area.sum() >= 8000:
                    order = np.argsort(q["x"])
                    x, sums = q["x"][order], np.cumsum(area[order]) / area.sum()
                    lies[top, right].append((clock, float((q["x"] * area).sum() / area.sum()),
                                             float(x[np.searchsorted(sums, 0.92).clip(max=len(x) - 1)] - x[np.searchsorted(sums, 0.08)])))
            elif kind == "close":
                e = edges[:self.c.check_frame(*instances(frame), only, LEAST, edges.ctypes.data, len(edges))]
                broken = e[judge(e) & (e["oblique"] >= 0) & (e["side"] != 5)]
                need = max([1.0, *(1280 / 3 / np.abs(broken["x"]).clip(320))])  # the zoom that what ends at x asks for
                ok[top].append((clock, zoom, zoom - need >= CLOSER, need))
        for (top, right), seen in lies.items():
            middle, width = np.median([q[1:] for q in seen], 0)
            if len(seen) >= 3 and abs(middle) <= ABOUT and width >= BROAD:
                yield ("aside", *top[:2], -1, "", "right" if right else "left", *top[:2], seen[len(seen) // 2][0],
                       len(seen) * 2 * EVERY, round(float(width)), 0, round(float(middle)))
        for top, seen in ok.items():
            runs = []
            for q in seen:
                if q[2] and runs and runs[-1][-1][0] == q[0] - 2 * EVERY:
                    runs[-1].append(q)
                elif q[2]:
                    runs.append([q])
            for run in runs:
                if len(run) * 2 * EVERY >= WAIT:
                    clock, zoom, _, need = run[len(run) // 2]
                    yield ("close", *top[:2], -1, "", "", *top[:2], clock, len(run) * 2 * EVERY, round(100 * zoom), round(100 * need), 0)

    def slim(self, lib):
        """{(top sequence, handle, track, margin): [(clock, SLIM)]} of slim pictures that end there."""
        out, buf = defaultdict(list), np.zeros(64, SLIM)
        for top, clock, frame, _ in self.frames(lib, EVERY):
            for r in buf[:self.c.slim_ends(*instances(frame), buf.ctypes.data, len(buf))].copy():
                out[top, int(r["handle"]), int(r["track"]), "right" if r["x"] > 0 else "left"].append((clock, r))
        return out

    def outgoing(self, lib):
        """Test a six-tick wipe even if the baker never asked for it.
        Only a new break in a wide child that was already running counts.
        Ignore still poses and edges already present in the last normal shot.
        """
        if self.name != "TWP":
            return
        buf = np.zeros(1024, BREAK)

        def edges(frame):
            n = self.c.check_frame(*instances(frame), ALL, LEAST, buf.ctypes.data, len(buf))
            if n == len(buf):
                raise ValueError("too many edges during a wipe")
            r = buf[:n]
            for q in r[judge(r) & (r["disc"] == 0) & (r["up"] == 1) &
                       (r["steps"] >= 40) & (r["side"] < 4)]:
                yield (int(q["handle"]), int(q["track"]), int(q["right"])), q.copy()

        for top in outgoing_cameras(lib):
            scene = lib.seq(*top)
            if not scene["length"] or not scene["live"]:
                continue
            timeline = self.timeline(lib)
            for _, frame in timeline.play(scene):
                last = frame
            poses = [(last, self.c.frame_key(*instances(last)))]
            for _, frame in timeline.outgoing(6):
                key = self.c.frame_key(*instances(frame))
                if key != poses[-1][1]:
                    poses.append((frame, key))
            if len(poses) < 3:
                continue
            active = {q[0] for q in last[1:] if q[5]["data"] is lib.data}
            if not active:
                continue
            initial = {k for k, _ in edges(last)}
            seen = defaultdict(dict)
            for frame, _ in poses[1:]:
                child = {q[0]: (q[1], q[5]) for q in frame[1:] if q[0] in active}
                for key, q in edges(frame):
                    if key in initial or key[0] not in child:
                        continue
                    clock, seq = child[key[0]]
                    where = seq["bank"], seq["index"], key[2]
                    if clock not in seen[where] or q["steps"] > seen[where][clock][1]["steps"]:
                        seen[where][clock] = self.script_track(seq, key[1]), q
            for (bank, index, right), by_clock in seen.items():
                if len(by_clock) < 2:
                    continue
                t, (track, q) = max(by_clock.items(), key=lambda a: a[1][1]["steps"])
                yield ("outgoing", bank, index, track, SIDES[q["side"]], SIDES[right],
                       *top, t, len(by_clock), int(q["steps"]), round(float(q["much"])), round(float(q["x"])))

    def cells(self, frame, view=None, *, middle=True):
        out = np.empty((CELLS[1], CELLS[0], 3), "u1")
        at = np.zeros(3, "<f4") if view is None else view.copy()
        # Reframe a stock portrait after applying its original GS boundary.
        # Applying the zoom first can make a remote light wrap over the face.
        given = 0 if view is None else 2 if self.cutin else 1
        self.c.sample_cells(*instances(frame), given, at.ctypes.data, out.ctypes.data, 0 if middle else WING + INSET)
        return at, out

    def inside(self, name, n, lib, sudden):
        """(top, clock, clocks seen, cells, most, x) of where the middle of the picture is not the disc's: the worst
        frame of every time that goes on."""
        data = self.original_data(name, n)
        if data == lib.data:
            return
        past, middle, baked, found = set(), set(), {}, defaultdict(list)
        poses, pairs, previous = {}, {}, None
        flat = defaultdict(list)
        for at, frame, only in visits(self.frames(lib, 1, 1)):
            key = self.c.frame_key(*instances(frame))
            top, clock, _ = at
            if (self.cutin or clock % (EVERY if only == ALL else EVERY * 3) == 0) and key not in past:
                # An earlier odd clock may have cached the margins only.
                poses[key] = self.cells(frame)
                past.add(key)
                middle.add(at)
                baked[at] = key
            elif key not in poses:
                poses[key] = self.cells(frame, middle=False)
            # Limit the second render to the usual middle samples and
            # *both* neighbours of a large change. Keep repeated poses
            # at their actual times, even if seen in another sequence.
            wing = previous[2] if previous and key == previous[1] else margins(poses[key][1])
            if previous and previous[0][0] == top and clock - previous[0][1] in (0, 1) and key != previous[1]:
                if (np.abs(wing - previous[2]).max(3) >= RISE).sum((1, 2)).max() >= AREA:
                    pairs[at] = previous[0]
                    baked[previous[0]], baked[at] = previous[1], key
            previous = at, key, wing
        previous = None
        original = self.library(data, list(archive(name).resources(n, data)))
        wings = set(pairs) | set(pairs.values())
        for at, frame, _ in visits(self.frames(original, 1, 1)):
            if at not in baked:
                continue
            top, clock, _ = at
            key = baked.pop(at)
            view, picture = poses[key]
            source = self.cells(frame, view, middle=at in middle)[1]
            if at in wings:
                current = margins(picture), margins(source)
                if previous and previous[0] == pairs.get(at):
                    for side, size, contrast, x in pulses(previous[1], current):
                        sudden.append(("pulse", *top[:2], -1, "", side, *top[:2], clock, 1, size, contrast, x))
                previous = at, current
            if at in middle:
                if self.cutin:
                    for side, size, contrast, x in flattened(picture, source):
                        flat[top, side].append((clock, size, contrast, x))
                # Framing a cut-in on a side moves the original field of view
                # with it. Keep the centre check and include its shifted part.
                span = portrait_span(view) if self.cutin else MIDDLE
                far = np.abs(np.subtract(picture[:, span], source[:, span], dtype=np.int16)).max(2)
                on = far > UNLIKE
                if on.sum() >= MOST:
                    found[top].append((clock, int(on.sum()), int(far.max()), round(float(np.nonzero(on)[1].mean() - CELLS[0] / 2 + span.start) * 8)))
        sudden.extend(held_columns(flat))
        for top, rows in found.items():
            at = 0
            for i in range(1, len(rows) + 1):
                if i == len(rows) or rows[i][0] - rows[i - 1][0] > CLOCKS:
                    worst = max(rows[at:i], key=lambda r: r[1])
                    yield top, worst[0], (i - at) * (1 if self.cutin else EVERY), *worst[1:]
                    at = i

    def script_track(self, seq, track):
        """The number that a baked track, or the one it goes on from, has on the disc: those that 4:3 shows at
        all are the same ones in both, in the same order, and nothing else tells an added one for sure."""
        def shows(d, seq, end):
            return [i < 0 or any(not k & HIDDEN for k in read_track(d, i, p, last)["s"]["b"].tolist()) for i, p, last in tracks(d, seq, end)]
        where = seq["bank"], seq["index"]
        if where not in self.numbers:
            for bank, lo, hi in archive(self.name).resources(self.member, disc := self.original_data(self.name, self.member)):
                table = resource(disc, lo, hi).table
                if bank != where[0]:
                    continue
                source = where[1]
                if source == len(table) - 1:
                    source = copies(self.name, self.member).get(bank, source)
                if source + 1 < len(table):
                    old = np.flatnonzero(shows(disc, *table[source:source + 2]))
                    new = np.cumsum(shows(seq["data"], seq["seq"], seq["end"]))
                    self.numbers[where] = np.append(-1, old)[new]
                    self.places[where] = {k: (disc, *at) for k, at in enumerate(tracks(disc, *table[source:source + 2]))}
        return int(self.numbers[where][track]) if where in self.numbers else track

    def pushed_there(self, seq, track, first, last, far):
        """Does the disc's track lie on these clocks where it does on some that it is pushed on, {clock: push},
        and not on its way there or back?"""
        track = self.script_track(seq, track)
        keys = read_track(*self.places[seq["bank"], seq["index"]][track])
        def place(t):
            return tuple(keys["s"][max(0, np.searchsorted(keys["time"], t, "right") - 1)][["x", "y", "cx", "cy", "sx", "sy", "rot"]].tolist())
        out = {t for t, by in far.items() if np.any(by)}
        return not out & {first - 1, last + 1} and place((first + last) // 2) in {place(t) for t in out}

    def usual(self, lib, want):
        """Those of these ends, (handle, track, side, part), that 4:3 shows too."""
        found, looks, past, rows = set(), defaultdict(int), set(), ct.c_int()
        for _, _, frame, _ in self.frames(lib, 3 * EVERY) if want else ():
            here = {q[0] for q in frame}
            asked = [w for w in want - found if w[0] in here and looks[w] < 16]
            at = instances(frame)
            if not asked or (key := self.c.frame_key(*at)) in past:
                continue
            past.add(key)
            for w in asked:
                n = self.c.check_inside(*at, *w, ct.byref(rows))
                looks[w] += n >= 0
                if n >= (LEAST // 2 if w[3] else max(LEAST, 0.3 * rows.value)):
                    found.add(w)
        return found

    def check_waits(self, lib):
        """Pictures that stay put in an added margin, including short entries
        over another drawing. An overlap need not mean the two move together."""
        name, n, out = self.name, self.member, []
        def plain(clocks, seen):
            return clocks > WAIT and seen >= SEEN
        parked = self.parked.get((name, n), {})
        @lru_cache(None)
        def pushed(bank, index, track):  # its 16:9 copy is the disc's picture, not a strip
            return self.script_track(lib.seq(bank, index), track) in parked.get((bank, index), ())
        from wide_cases import CASES
        case = CASES.get((name, sp_number(name, n)))
        held = case.offstage if case else {}
        @lru_cache(None)
        def picture(bank, index, track):
            # A picture held offstage has a 16:9 copy too. Check that
            # copy on the rest of its timeline, including later exits.
            if pushed(bank, index, track):
                return True
            group = held.get((bank, index))
            return bool(group) and (None in group or self.script_track(lib.seq(bank, index), track) in group)

        poses = {}
        def last_pixels(key, frames):
            poses.clear()
            poses.update(frames)
            if name == "TWP" and key in parked:
                out.extend(exit_slivers(self, key, frames, parked[key]))

        numbered = lru_cache(None)(lambda bank, index, track: self.script_track(lib.seq(bank, index), track))
        def number(seq, track):
            return numbered(seq["bank"], seq["index"], track)
        for bank, index, track, *top, clock, clocks, side, cells, x, far, _ in leaps(self, lib, picture, number):
            out.append(("leap", bank, index, track, "", side, *top, clock, clocks, cells, far, x))
        for bank, index, track, *top, clock, clocks, side, size, x, _ in stumps(self, lib, number):
            out.append(("stump", bank, index, track, "", side, *top, clock, clocks, size, 0, x))
        for bank, index, track, *top, clock, clocks, side, size, x, _ in strays(self, lib, number):
            out.append(("stray", bank, index, track, "", side, *top, clock, clocks, size, 0, x))
        for bank, index, *top, clock, clocks, side, size, x in idles(self, lib):
            out.append(("idle", bank, index, -1, "", side, *top, clock, clocks, size, 0, x))

        exits = defaultdict(list)
        for kind, bank, index, track, *top, first, last, side, _, seen, x0, x1, y0, y1, before, after in waits(
                self, lib, own=picture, least=LONG[1], shortest=AGAIN[0], cycles=True,
                alone=lambda *q: not plain(*q), keep=short_arrival, tips=name == "TWP", inspect=last_pixels):
            some = SOON, LONG, *[POPS] * ("pops" in (before, after)), *[AGAIN] * (pushed(bank, index, track) and self.pushed_there(
                lib.seq(bank, index), track, first, last, parked[bank, index][self.script_track(lib.seq(bank, index), track)]))
            size = last - first + 1, seen
            arrival = kind == "picture" and short_arrival(size, (x0, x1, y0, y1), before, after)
            ends = (first + 1, last - 1) if size[0] > PEEK[0] else (first, last)  # the first and last may be half drawn
            # A tip can be too small or wait too briefly for all of these.
            # It is still seen when it has the rim to itself and then leaps.
            if (not arrival and kind == "picture" and "goes" in (before, after) and size[0] >= PEEK[0] and seen >= PEEK[1]
                    and not plain(*size) and not any(size[0] >= clocks and seen >= cells for clocks, cells in some)
                    and peeks([shot(self.sc, poses[t], 1, width=RIM[0]).clip(0, 255) for t in ends if t in poses], side)):
                own = lib.seq(bank, index)
                out.append(("peek", bank, index, self.script_track(own, track), "", side, *top, (first + last) // 2,
                            size[0], seen, 0, round(((x0 + x1) / 160 - 1) * 1280 / 3)))
                continue
            if arrival or kind in ("arrival", "remnant", "carry") or (kind in ("picture", "loop") and
                           (plain(*size) or any(size[0] >= clocks and seen >= cells for clocks, cells in some))):
                own = lib.seq(bank, index)
                problem = "arrival" if arrival else "waits" if kind == "picture" else kind
                out.append((problem, bank, index, self.script_track(own, track), "", side, *top, (first + last) // 2,
                            last - first + 1, seen, 0, round(((x0 + x1) / 160 - 1) * 1280 / 3)))
                if self.cutin and kind == "picture" and (before, after) == ("goes", "cut") and plain(*size):
                    exits[bank, index, *top, first, last, side].append((len(out) - 1, (x0, x1, y0, y1)))
        if name == "TCI":
            out.extend(streaks(self, lib))
        for group in exits.values():
            for at in remnants(group):
                out[at] = ("remnant", *out[at][1:])
        return out

    def check(self, name, n, data=None, original=None):
        """[(kind, sequence, track, side, margin, top, clock, clocks seen, length, contrast, x)]"""
        self.start(name)
        self.member, self.numbers, self.places = n, {}, {}
        if original is not None:
            self.original = name, n, original
        self.c.check_start()
        lib = self.library(data, list(archive(name).resources(n, data))) if data else self.library(*media(name, n))
        faults, flashes = {}, []
        for where, seen in self.breaks(lib, flashes).items():
            r = np.array([q for _, _, q in seen], BREAK)
            on = judge(r)
            whole = on & (r["rows"] >= 120) & (r["steps"] + r["ridges"] >= 0.8 * r["rows"])
            if on.sum() >= 2 or whole.any():  # nearly from top to bottom shows even for a clock or two
                faults[where] = seen, r, on
        usual = self.usual(lib, {w[1:5] for w, (_, r, _) in faults.items() if w[3] < 4 and r["disc"][0]})
        seqs, out = {s["handle"]: s for s in lib.seqs.values()}, []
        for (_, handle, track, side, part, right, _), (seen, r, on) in faults.items():
            if (handle, track, side, part) in usual and r["disc"][0]:
                continue
            size = (r["steps"] + r["ridges"]) * on
            top, clock, q = seen[int(size.argmax())]
            own = seqs.get(handle)
            out.append(("part" if part else SIDES[side] if side > 3 else "end", *((own["bank"], own["index"]) if own else top[:2]),
                        self.script_track(own, track) if own else -1, SIDES[side], "right" if right else "left",
                        *top[:2], clock, int(on.sum()) * EVERY, int(size.max()), round(float(max(q["much"], q["thin"]))), round(float(q["x"]))))
        # A piece of an end, or of what a front saw, is no second fault.
        long = [(r[1:3], r[5], r[-1]) for r in out if r[0] in ("end", "border", "front")]
        out = [r for r in out if r[0] != "part" or not any(r[1:3] == k and r[5] == m and abs(r[-1] - x) < 12 for k, m, x in long)]
        out.extend(flash_reports(flashes))
        out.extend(self.spread(lib))
        raw = list(self.raw(lib))
        out += raw + [q for q in self.raw(lib, True) if not any(q[1:4] == r[1:4] and q[5] == r[5] for r in raw)]
        out.extend(self.seam(lib))
        out.extend(self.outgoing(lib))
        out.extend(self.check_waits(lib))
        slim = defaultdict(list)
        for (top, handle, track, margin), seen in self.slim(lib).items():
            own = seqs.get(handle)
            seen = held_tip(seen)
            if own and seen:
                slim[own["bank"], own["index"], self.script_track(own, track), margin].append((len(seen) * EVERY, top, *seen[len(seen) // 2]))
        for (bank, index, track, margin), seen in slim.items():
            held, top, clock, q = max(seen, key=lambda s: s[0])
            out.append(("beam" if q["beam"] else "slim", bank, index, track, "", margin, *top[:2], clock,
                        held, held, round(float(q["much"])), round(float(q["x"]))))
        sudden = []
        out += [("inside", *top[:2], -1, "", "", *top[:2], *r) for top, *r in self.inside(name, n, lib, sudden)]  # it leaves another library
        out.extend(sudden)
        lib = self.library(data, list(archive(name).resources(n, data))) if data else self.library(*media(name, n))
        out.extend(self.framing(name, n, lib))
        if parked := self.parked.get((name, n)):
            lib = self.library(data, list(archive(name).resources(n, data))) if data else self.library(*media(name, n))
            own = self.original_data(name, n)
            for bank, index, track, *top, clock, clocks, side, size, x, _ in let_go(
                    self, lib, lambda: self.library(own, list(archive(name).resources(n, own))), set(parked), self.script_track):
                out.append(("loose", bank, index, track, "", side, *top, clock, clocks, size, 0, x))
        return out


def sliver_track(checker, key, poses, sign, common):
    """Name a single camera layer only if omitting it restores the background
    at the persistent mark in all three poses. Ambiguity keeps the alert.
    """
    c = checker.c
    p, i = ct.c_void_p, ct.c_int
    c.edge_without.argtypes = [p, i, i, i, p, p]
    corners = np.empty((4096, 11), np.float32)
    rgb = np.empty((224, 640, 3), np.float32)
    y, x = np.where(common)
    if sign > 0:
        x = 639 - x
    common_tracks = None
    for frame in poses:
        at = instances(frame)
        count = c.shot_corners(*at, 1., corners.ctypes.data, len(corners))
        if count < 0 or count >= len(corners):
            return -1
        hits = set()
        for which, track in {(int(row[8]), int(row[9])) for row in corners[:count]}:
            seq = frame[which][5]
            if (seq["bank"], seq["index"]) != key:
                continue
            if c.edge_without(*at, which, track, (ct.c_float * 3)(*BG), rgb.ctypes.data) < 0:
                return -1
            if (np.abs(rgb[y, x].clip(0, 255) - BG).max(axis=1) <= 8).all():
                hits.add(checker.script_track(seq, track))
        common_tracks = hits if common_tracks is None else common_tracks & hits
        if not common_tracks:
            return -1
    return next(iter(common_tracks)) if len(common_tracks) == 1 else -1


def exit_slivers(checker, key, frames, moves):
    """Look for an overlooked tip on a pushed camera's otherwise clear edge.

    Two parts can cover the same coarse cells or have little contrast
    individually. Compare the final raster at three different clocks.
    Only ask about an isolated mark in the outermost half of the margin.
    """
    if not frames:
        return
    last = frames[-1][0]
    times = (last - 12, last - 6, last)
    sides = set()
    for offsets in moves.values():
        for sign in (-1, 1):
            if all(t in offsets and sign * offsets[t][0] >= 16 for t in times):
                sides.add(sign)
    if not sides:
        return
    poses = {t: f for t, f in frames if t in times}
    if len(poses) != len(times):
        return
    ground = np.array(BG, np.float32)
    masks = [np.abs(shot(checker.sc, poses[t], 1).clip(0, 255) - ground).max(2) > 8 for t in times]
    for sign in sorted(sides):
        edge = [m[:, :80] if sign < 0 else m[:, :-81:-1] for m in masks]
        if any(a[:, 40:].any() for a in edge):
            continue
        common = np.logical_and.reduce(edge)
        count = int(common.sum())
        if 12 <= count <= 512 and 4 * count >= 3 * max(a.sum() for a in edge):
            _, x = np.where(edge[1])
            track = sliver_track(checker, key, [poses[t] for t in times], sign, common)
            yield ("sliver", *key, track, "", "left" if sign < 0 else "right", *key,
                   times[1], 13, count, 0, round(sign * (320 - x.mean()) * 4 / 3))


def alone_at_rim(picture, side):
    """Where the margin shows something that nothing joins to the 4:3 picture."""
    wide, rim = RIM
    ground = np.median(picture[:, rim:wide - rim].reshape(-1, 3), 0)
    drawn = np.abs(picture - ground).max(2) > 24
    if drawn.mean() > .45:  # a backdrop, smoke: no plain ground to stand out from
        return np.zeros((len(drawn), rim), bool)
    joined = np.zeros_like(drawn)
    joined[:, rim:wide - rim] = drawn[:, rim:wide - rim]
    while True:
        more = joined.copy()
        more[1:] |= joined[:-1]
        more[:-1] |= joined[1:]
        more[:, 1:] |= joined[:, :-1]
        more[:, :-1] |= joined[:, 1:]
        more &= drawn
        if (more == joined).all():
            break
        joined = more
    rest = drawn & ~joined
    return rest[:, :rim] if side == "left" else rest[:, wide - rim:]


def peeks(pictures, side):
    """Does the same small piece stand by itself in the margin at both ends of a short wait?"""
    if len(pictures) < 2:
        return False
    a, b = (alone_at_rim(p, side) for p in pictures)
    return min(a.sum(), b.sum()) >= 8 and (a & b).sum() >= .6 * max(a.sum(), b.sum())


def short_arrival(size, box, before, after):
    """A large motionless nose already visible before its entry. The
    ordinary pops test covers longer waits and accepts smaller objects.
    The grid is 160 columns, the 4:3 view spans [20, 140).
    """
    clocks, seen = size
    x0, x1, y0, y1 = box
    return (before == "pops" and after == "goes" and 4 <= clocks < POPS[0] and seen >= 48
            and x1 - x0 >= 7 and y1 - y0 >= 5 and (x0 <= 3 and x1 <= 20 or x0 >= 140 and x1 >= 157))


def remnants(group):
    """Parts of a cut-in that move out together but remain in the same
    margin until the cut. Keep this distinct from a lone parked texture
    even if the old review marked a single part as art."""
    for at, (l, r, t, b) in group:
        if any(i != at and max(l, x0) <= min(r, x1) + 1 and max(t, y0) <= min(b, y1) + 1
               for i, (x0, x1, y0, y1) in group):
            yield at


def held_tip(seen):
    """An ordinary rod waits in one place. A segmented one may bend after
    the exposed end has already been visible for a run of adjacent clocks.
    An additive beam pulses: one intervening sample may lose contrast.
    Only count actual detections, and require at least two in three."""
    if len(seen) * EVERY < HELD:
        return []
    if not any(q["links"] or q["beam"] for _, q in seen):
        return seen if np.ptp([q["x"] for _, q in seen]) <= SWAY else []
    run, best = [], []
    for clock, q in seen:
        pulse = q["beam"] and run and run[-1][1]["beam"]
        if not (q["links"] or q["beam"]) or (run and clock - run[-1][0] not in
                                             ((EVERY, 2 * EVERY) if pulse else (EVERY,))):
            run = []
        if q["links"] or q["beam"]:
            run.append((clock, q))
            axes = ("x", "y") if q["beam"] else ("x",)
            while any(max(r[k] for _, r in run) - min(r[k] for _, r in run) > SWAY for k in axes):
                run.pop(0)
            if len(run) > len(best) and 3 * len(run) * EVERY >= 2 * (clock - run[0][0] + EVERY):
                best = list(run)
    return best if len(best) * EVERY >= HELD else []


def flash_edges(r):
    """A drawn end against a plain field, even when the next pose rotates it.

    A short shape needs both a run along the old border and the absence
    of similar parallel edges. Full-height cuts can also be further out.
    """
    upright = (r["up"] == 1) & (r["part"] == 0) & (r["on"] == 0)
    clear = (r["steps"] >= 36) & (2 * r["other"] < r["steps"]) & (4 * r["both"] >= 3 * r["steps"])
    border = (r["side"] == 4) & (r["much"] >= 100)
    wall = (r["side"] < 4) & (r["rows"] >= 150) & (r["steps"] >= 0.92 * r["rows"]) & (r["much"] >= 80)
    # A two-sided burst may stop inside its own transparent padding on
    # both edges. Look for the *same* picture on the left and right.
    stops = ((r["part"] == 1) & (r["side"] < 4) & (r["thin"] >= 0.95)
             & (r["steps"] >= 48) & (r["bulk"] >= 140) & (r["score"] >= 4 * r["beside"]))
    # A rotated stroke can be clipped by either half of a stencil. A step
    # high in the frame can be short. Elsewhere require a much longer cut.
    corner = ((r["oblique"] != 0) & (r["on"] == 0) & (np.abs(r["x"]) >= 320)
              & (r["much"] >= 110) & (5 * r["both"] >= 4 * r["steps"])
              & (3 * r["other"] <= 2 * r["steps"])
              & ((r["steps"] >= 48) | ((r["steps"] >= 12) & (r["y"] <= -72))))
    keep = (upright & clear & (border | wall)) | corner | (r["oblique"] == -2)
    if stops.sum() >= 2:
        left, right = ({(q["handle"], q["track"]) for q in r[stops & (r["right"] == side)]} for side in (0, 1))
        for handle, track in left & right:
            keep |= stops & (r["handle"] == handle) & (r["track"] == track)
    # The caller reuses the native buffer.
    return r[keep]


def flash_reports(flashes):
    """Group neighbouring clocks of the same cut, retaining the strongest pose."""
    groups = defaultdict(list)
    for top, clock, q in flashes:
        groups[tuple(top[:2]), int(q["right"]), int(q["side"] == 4), q["oblique"] == -2].append((clock, q))
    for (top, right, _, wrap), poses in groups.items():
        runs = []
        for tick, r in sorted(poses, key=lambda a: a[0]):
            for run in reversed(runs):
                t, old = run[-1]
                if tick <= t + 1 and abs(float(old["x"] - r["x"])) < PLACE:
                    run.append((tick, r))
                    break
            else:
                runs.append([(tick, r)])
        for run in runs:
            clock, q = max(run, key=lambda a: a[1]["steps"] * a[1]["much"])
            yield ("wrap" if wrap else "flash", *top, -1, "" if wrap else SIDES[q["side"]], "right" if right else "left",
                   *top, clock, run[-1][0] - run[0][0] + 1, int(q["steps"]), round(float(q["much"])), round(float(q["x"])))


def judge(r):
    """Which of these breaks are faults."""
    size = r["steps"] + np.where(r["up"] == 1, r["ridges"], 0)  # a level line is a thin ray, whole as it is
    border = (r["steps"] >= 30) & (r["much"] >= 20) & (2 * r["other"] < size)
    end = ((size >= np.maximum(LEAST, 0.35 * r["rows"])) & (2 * r["other"] < size) & (r["on"] == 0)
           & (2 * (r["both"] + r["ridges"]) >= size) & ((r["up"] == 1) | (r["disc"] == 0)))
    part = (r["score"] >= 300) & (r["score"] >= 2 * r["beside"]) & (r["thin"] >= 0.8) & (r["bulk"] >= np.maximum(12, 0.5 * r["much"]))
    end |= r["bare"] >= np.where(r["up"] == 1, np.maximum(LEAST, 0.7 * r["rows"]), np.maximum(2 * LEAST, 0.9 * r["rows"]))
    # A cropped close-up can move through the last few pixels of
    # the screen. The dense speed lines behind it also have many
    # steps. Require a strong edge with paint on both sides.
    rim = ((r["disc"] == 1) & (r["up"] == 1) & (r["on"] == 0) & (np.abs(r["x"]) > 395)
           & (r["much"] >= 65) & (size >= np.maximum(LEAST, 0.4 * r["rows"]))
           & (2 * r["both"] >= size) & (4 * r["other"] <= 3 * size))
    front = (r["steps"] >= 0.7 * r["rows"]) & ((r["thin"] < 0.3) | (r["bare"] > 0.25))
    return np.select([r["part"] == 1, r["side"] == 4, r["side"] == 5, r["side"] == 6, (r["side"] == 7) | (r["side"] == 8)],
                     [part, end | border, r["steps"] >= 0.8 * r["rows"], front, True], end | rim)


@lru_cache(None)
def base(name):
    return Archive(name, before)


def listed():
    """{(archive, member of SP, kind, bank, sequence, margin): [(x, clock, size, verdict)]}"""
    out = defaultdict(list)
    with KNOWN.open() as f:
        for r in csv.DictReader(f):
            out[r["archive"], int(r["member"]), r["kind"], int(r["bank"]), int(r["sequence"]), r["margin"]].append(
                (int(r["x"]), int(r["clock"]), int(r["size"]), r["verdict"]))
    return out


@lru_cache(None)
def reviewed_motion():
    """Exact comparisons for the displacement of an assembled figure.
    Use no position, timing or area tolerance for these changes. A new
    fragment at either edge is a separate observation.
    """
    result = {}
    with (DOC / "inside-motion.csv").open() as f:
        for r in csv.DictReader(f):
            n, j, first, duration, size, peak, x = (
                int(r[k]) for k in ("sp", "scene", "first", "duration", "size", "peak", "x"))
            key = (n, "inside", 2, j, -1, "", "", 2, j, first, duration, size, peak, x)
            if key in result or not r["why"].strip():
                raise ValueError(f"invalid motion review: {key}")
            result[key] = r["why"]
    return result


@lru_cache(None)
def reviewed_edges():
    """Exact reviews, including the child track and the parent shot."""
    result = {}
    with (DOC / "reviewed-edges.csv").open() as f:
        for r in csv.DictReader(f):
            key = tuple(r[k] if k in ("kind", "side", "margin") else int(r[k])
                        for k in r if k != "why")
            if key in result or key[1] not in ("leap", "stump") or not r["why"].strip():
                raise ValueError(f"invalid edge review: {key}")
            result[key] = r["why"]
    return result


def verdict(known, name, n, found):
    kind, bank, index, _, _, margin, _, _, clock, _, size, _, x = found
    matches = {v for x_, clock_, size_, v in known.get((name, n, kind, bank, index, margin), ())
               if abs(x - x_) <= PLACE and abs(clock - clock_) <= CLOCKS and size <= GROWN * size_ + MOST}
    if "fault" in matches:
        return "fault"
    if kind == "leap" and found[9] == 1:
        # A previously reviewed spark in the same place can hide a new
        # one-clock tip on a different layer. Never use the coarse match.
        return "art" if name == "TWP" and (n, *found) in reviewed_edges() else "new"
    if name == "TWP" and kind == "stump" and (n, *found) in reviewed_edges():
        return "art"
    value = "art" if "art" in matches else "new"
    if value == "new" and kind == "inside" and name == "TWP" and (n, *found) in reviewed_motion():
        return "art"
    return value


def program(names=("wide_check", "wide_keys")):
    """Hash of the code that decides what is found in given bytes: what this
    imports and compiles. The baker is not among it."""
    tests, only_views = ROOT / "decomp/sp/matching", ("shot_keys.h", "write_wide_shots.py")
    made_of = [w for name in names for w in subprocess.run(
        ["clang", "-std=c11", "-MM", "-I.", "-Ibattle", f"tests/{name}.c"], cwd=tests, check=True, capture_output=True, text=True).stdout.split()]
    files = {(tests / w).resolve() for w in made_of if w.endswith((".c", ".h"))}
    files |= {Path(m.__file__).resolve() for m in list(sys.modules.values()) if getattr(m, "__file__", None)} | {Path(__file__).resolve()}
    ours = {f for f in files if f.is_relative_to(DOC) or f.is_relative_to(ROOT / "decomp")}
    return sha256(repr([(f.name, f.read_bytes()) for f in sorted(ours) if f.name not in only_views]).encode()).hexdigest()


def begin(folder, code, past, disc):
    global checker, known_code, seen, before
    native(folder)
    before = disc
    checker, known_code, seen = Checker(folder), code, past


def work(file):
    """(file, what identifies its bytes, what is found, the time it took)"""
    began, (name, n) = time.process_time(), file
    # A script shows pictures of TRICMN too, and a triple attack plays on its stages.
    shared = [archive("TRICMN").read(k) for k in range(ARCHIVES["TRICMN"])] if name == "TWP" else []
    # Mapping a split and recognizing an incomplete push use these inputs
    # in addition to the two members. Include the effective edition's rows.
    parked = checker.parked.get(file, {})
    shifts = [(seq, track, t, tuple(map(float, by))) for seq, group in parked.items()
              for track, moves in group.items() for t, by in moves.items()]
    from wide_cases import CASES
    mapped = sp_number(name, n)
    case = CASES.get((name, mapped))
    offstage = case.offstage if case else {}
    key = sha256(repr((known_code, name, mapped, sorted(copies(name, n).items()), sorted(shifts), offstage, fills_kept())).encode())
    baked = archive(name).read(n)
    original = base(name).read(n, own=True)
    for data in (baked, original, *shared):
        key.update(sha256(data).digest())
    key = key.hexdigest()
    return file, key, seen[key] if key in seen else checker.check(name, n, baked, original), time.process_time() - began


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--only", nargs="+", metavar="ARCHIVE[:N]")
    p.add_argument("--base", type=Path, default=JP, metavar="ISO")
    p.add_argument("--also", type=Path, metavar="CSV")
    p.add_argument("--seen", type=Path, metavar="FILE")
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--csv")
    args = p.parse_args()
    if DISC == JP and not BAKED:
        p.error("what is to be checked? SRWZ_BAKED or SRWZ_DISC")
    also = read_table(args.also) if args.also else ()
    files = [(name, n) for name in ("TWP", "TCI") for n in range(ARCHIVES[name])
             if (name in args.only or f"{name}:{n}" in args.only if args.only
                 else sp_numbers()[name, n][1] != "same" or EDITION == "sp" or (name, n) in also)]
    code = program()
    past = json.loads(args.seen.read_text()) if args.seen and args.seen.exists() else {}
    past = past["found"] if past.get("program") == code else {}
    rows, slow, looked = [], (0,), 0
    with TemporaryDirectory() as tmp:
        for name in ("wide_check", "wide_keys"):
            compiled(tmp, name)
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), begin, (tmp, code, dict(past), args.base)) as pool:
            for i, job in enumerate(as_completed([pool.submit(work, f) for f in files]), 1):
                file, key, found, spent = job.result()
                rows += [(*file, *r) for r in found]
                looked += key not in past
                past[key] = found
                slow = max(slow, (spent, *file))
                if i % 100 == 0:
                    print(i, "of", len(files), "slowest", slow, file=sys.stderr, flush=True)
    if args.seen:
        args.seen.parent.mkdir(parents=True, exist_ok=True)
        args.seen.write_text(json.dumps({"program": code, "found": past}))
    rows.sort()
    known = listed()
    def checked(name, n, found):
        status = verdict(known, name, sp_numbers()[name, n][0], found)
        if status == "new" and name == "TWP" and found[0] == "waits":
            for row in reviews(EDITION, n):
                if row.entering(found) and row.matches(Archive(name, args.base).read(n, own=True),
                                                       archive(name).read(n)):
                    return "art"
        return status

    verdicts = [checked(name, n, found) for name, n, *found in rows]
    if args.csv:
        with open(args.csv, "w") as f:
            csv.writer(f, lineterminator="\n").writerows(rows)
    for r, v in zip(rows, verdicts):
        if v != "art":
            print(v, *r)
    print(f"{len(files)} files, {looked} looked at: {verdicts.count('new')} new, {verdicts.count('fault')} known faults, {verdicts.count('art')} passed as art")
    return "new" in verdicts or "fault" in verdicts


if __name__ == "__main__":
    sys.exit(main())
