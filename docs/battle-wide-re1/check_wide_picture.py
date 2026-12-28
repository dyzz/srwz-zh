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
runs this for all three.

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
  waits   a picture of the disc's own stays put in the margin for WAIT clocks or
          more, and never shows inside 4:3 meanwhile: parked there, for all that
          the disc could know unseen (scan_wide_waits.py). A drawing that is out
          there whole is told sooner, and however small if it stays long.
  slim    a chain, a rope or a rod ends in the margin and stays there: too few
          rows for an end.
  inside  the middle of the 16:9 picture is not what the disc shows there.

wide-picture-known.csv lists what was looked at, by SP's numbers: `art` is as
drawn, or as only this drawing has it, and passes; `fault` is one still to be
mended, and is counted apart. A row passes what lies at its place, x, and at its
clock and is no larger than it was, not all of its kind in that sequence: else
what breaks beside a drawn line passes with the line. Not seen: units,
backgrounds, HUD and dialogue, and what lasts one clock.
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

from script_assets import (ARCHIVES, Archive, BAKED, DISC, DOC, EDITION, JP, ROOT, read_table, resource, sp_number,
                           sp_numbers, tracks)
from wide_player import Player, archive, instances, media, tops
from wide_tracks import HIDDEN, compiled, native, read_track
from scan_wide_waits import SEEN, waits

before = JP  # the disc that nothing was baked into
KNOWN = DOC / "wide-picture-known.csv"
BREAK = np.dtype([(k, "<i4") for k in "handle track side part disc up right rows steps ridges both other on".split()]
                 + [(k, "<f4") for k in "x y much thin bare score beside bulk".split()])
SLIM = np.dtype([("handle", "<i4"), ("track", "<i4"), ("x", "<f4"), ("y", "<f4"), ("much", "<f4")])
SIDES = "left", "right", "top", "bottom", "border", "bar", "front"
EVERY = 2       # clocks; the triple attacks, whose pictures are mostly shared, EVERY * 3
LEAST = 20      # rows or columns an end is broken for
ALL = 2**64 - 1
WAIT = 24       # clocks that a picture has to wait to be told
AGAIN, POPS, SOON, LONG = (3, 10), (8, 10), (12, 10), (36, 2)  # clocks and cells of one whose whole drawing is out there; the first if it is pushed from just there on other clocks, the second if it comes or goes there at once
HELD, SWAY = 8, 32  # clocks a slim end stays, within so many units, to be told
CELLS = 107, 23  # frame_cells: 8 by 8 units each
MIDDLE = slice(16, 91)  # of the columns: what is safely inside 4:3
UNLIKE, MOST = 20, 4    # of 255: how much a cell has to differ; how many have to
PLACE, CLOCKS, GROWN = 16, 12, 1.25  # how far from what was looked at, in units and clocks, and how much larger, one may be


class Checker(Player):
    code = "wide_check"

    def __init__(self, tmp):
        super().__init__(tmp)
        c = self.c = self.sc.c
        from wide_cases import picture_pushes  # here: program() is no hash of the tables, whose rows change the bytes
        self.parked = picture_pushes()
        p, i, u = ct.c_void_p, ct.c_int, ct.c_uint64
        c.check_frame.argtypes = [p, i, u, i, p, i]
        c.frame_key.argtypes, c.frame_key.restype = [p, i], u
        c.check_inside.argtypes = [p, i, i, i, i, i, p]
        c.slim_ends.argtypes = [p, i, p, i]
        c.frame_cells.argtypes = [p, i, i, p, p]

    def start(self, name):
        super().start(name)
        self.place = self.cutin  # see waits

    def play(self, lib, key):
        for clock, frame in self.timeline(lib).play(lib.seq(*key)):
            yield clock, frame, None

    def frames(self, lib, every):
        """(top sequence, clock, frame, the instances to look at)."""
        for key in tops(lib, self.cutin):
            for clock, frame in self.timeline(lib).play(lib.seq(*key)):
                if clock % every == 0:
                    yield key, clock, frame, ALL
        for key, frames in self.triples(lib):
            for clock, frame in frames:
                own = sum(1 << i for i, q in enumerate(frame) if q[5]["data"] is lib.data)
                if own and clock % (3 * every) == 0:
                    yield key, clock, frame, own

    def breaks(self, lib):
        """{(top sequence or None, handle, track, side, part, margin, place): [(top, clock, BREAK)]}"""
        out, past, buf = defaultdict(list), set(), np.zeros(1024, BREAK)
        for top, clock, frame, only in self.frames(lib, EVERY):
            at = instances(frame)
            key = self.c.frame_key(*at), only
            if key in past:
                continue
            past.add(key)
            for r in buf[:self.c.check_frame(*at, only, LEAST, buf.ctypes.data, len(buf))].copy():
                shared = r["side"] < 4
                # What no one picture is told from: each place by itself, or the largest hides the rest.
                place = 0 if shared else int(r["x"] // (2 * PLACE))
                out[None if shared else top, int(r["handle"]), int(r["track"]), int(r["side"]), int(r["part"]), int(r["right"]), place].append((top, clock, r))
        return out

    def slim(self, lib):
        """{(top sequence, handle, track, margin): [(clock, SLIM)]} of slim pictures that end there."""
        out, buf = defaultdict(list), np.zeros(64, SLIM)
        for top, clock, frame, _ in self.frames(lib, EVERY):
            for r in buf[:self.c.slim_ends(*instances(frame), buf.ctypes.data, len(buf))].copy():
                out[top, int(r["handle"]), int(r["track"]), "right" if r["x"] > 0 else "left"].append((clock, r))
        return out

    def inside(self, name, n, lib):
        """(top, clock, clocks seen, cells, most, x) of where the middle of the picture is not the disc's: the worst
        frame of every time that goes on."""
        def cells(frame, view=None):
            out, at = np.zeros((CELLS[1], CELLS[0], 3), "u1"), np.zeros(3, "<f4") if view is None else view
            self.c.frame_cells(*instances(frame), view is not None, at.ctypes.data, out.ctypes.data)
            return at, out[:, MIDDLE].astype("<i2")

        data = base(name).read(n, own=True)
        if data == lib.data:
            return
        past, baked, found = set(), {}, defaultdict(list)
        for top, clock, frame, _ in self.frames(lib, EVERY):
            key = self.c.frame_key(*instances(frame))
            if key not in past:
                past.add(key)
                baked[top, clock] = cells(frame)
        for top, clock, frame, _ in self.frames(self.library(data, list(archive(name).resources(n, data))), EVERY):
            if (top, clock) in baked:
                view, picture = baked.pop((top, clock))
                far = np.abs(picture - cells(frame, view)[1]).max(2)
                on = far > UNLIKE
                if on.sum() >= MOST:
                    found[top].append((clock, int(on.sum()), int(far.max()), round(float(np.nonzero(on)[1].mean() - CELLS[0] / 2 + MIDDLE.start) * 8)))
        for top, rows in found.items():
            at = 0
            for i in range(1, len(rows) + 1):
                if i == len(rows) or rows[i][0] - rows[i - 1][0] > CLOCKS:
                    worst = max(rows[at:i], key=lambda r: r[1])
                    yield top, worst[0], (i - at) * EVERY, *worst[1:]
                    at = i

    def script_track(self, seq, track):
        """The number that a baked track, or the one it goes on from, has on the disc: those that 4:3 shows at
        all are the same ones in both, in the same order, and nothing else tells an added one for sure."""
        def shows(d, seq, end):
            return [i < 0 or any(not k & HIDDEN for k in read_track(d, i, p, last)["s"]["b"].tolist()) for i, p, last in tracks(d, seq, end)]
        where = seq["bank"], seq["index"]
        if where not in self.numbers:
            for bank, lo, hi in archive(self.name).resources(self.member, disc := base(self.name).read(self.member, own=True)):
                table = resource(disc, lo, hi).table
                if bank == where[0] and where[1] + 1 < len(table):
                    old = np.flatnonzero(shows(disc, *table[where[1]:where[1] + 2]))
                    new = np.cumsum(shows(seq["data"], seq["seq"], seq["end"]))
                    self.numbers[where] = np.append(-1, old)[new]
                    self.places[where] = {i: (disc, i, p, last) for i, p, last in tracks(disc, *table[where[1]:where[1] + 2])}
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

    def check(self, name, n, data=None):
        """[(kind, sequence, track, side, margin, top, clock, clocks seen, length, contrast, x)]"""
        self.start(name)
        self.member, self.numbers, self.places = n, {}, {}
        self.c.check_start()
        lib = self.library(data, list(archive(name).resources(n, data))) if data else self.library(*media(name, n))
        faults = {}
        for where, seen in self.breaks(lib).items():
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
        def plain(clocks, seen):
            return clocks > WAIT and seen >= SEEN
        parked = self.parked.get((name, n), {})
        @lru_cache(None)
        def pushed(bank, index, track):  # its 16:9 copy is the disc's picture, not a strip
            return self.script_track(lib.seq(bank, index), track) in parked.get((bank, index), ())
        for kind, bank, index, track, *top, first, last, side, _, seen, x0, x1, _, _, before, after in waits(
                self, lib, own=pushed, least=LONG[1], shortest=AGAIN[0], alone=lambda *q: not plain(*q)):
            some = SOON, LONG, *[POPS] * ("pops" in (before, after)), *[AGAIN] * (pushed(bank, index, track) and self.pushed_there(
                lib.seq(bank, index), track, first, last, parked[bank, index][self.script_track(lib.seq(bank, index), track)]))
            size = last - first + 1, seen
            if kind == "picture" and (plain(*size) or any(size[0] >= clocks and seen >= cells for clocks, cells in some)):
                own = lib.seq(bank, index)
                out.append(("waits", bank, index, self.script_track(own, track), "", side, *top, (first + last) // 2,
                            last - first + 1, seen, 0, round(((x0 + x1) / 160 - 1) * 1280 / 3)))
        slim = defaultdict(list)
        for (top, handle, track, margin), seen in self.slim(lib).items():
            own = seqs.get(handle)
            if own and len(seen) * EVERY >= HELD and np.ptp([q["x"] for _, q in seen]) <= SWAY:
                slim[own["bank"], own["index"], self.script_track(own, track), margin].append((len(seen) * EVERY, top, *seen[len(seen) // 2]))
        for (bank, index, track, margin), seen in slim.items():
            held, top, clock, q = max(seen, key=lambda s: s[0])
            out.append(("slim", bank, index, track, "", margin, *top[:2], clock, held, held, round(float(q["much"])), round(float(q["x"]))))
        out += [("inside", *top[:2], -1, "", "", *top[:2], *r) for top, *r in self.inside(name, n, lib)]  # it leaves another library
        return out


def judge(r):
    """Which of these breaks are faults."""
    size = r["steps"] + np.where(r["up"] == 1, r["ridges"], 0)  # a level line is a thin ray, whole as it is
    border = (r["steps"] >= 30) & (r["much"] >= 20) & (2 * r["other"] < size)
    end = ((size >= np.maximum(LEAST, 0.35 * r["rows"])) & (2 * r["other"] < size) & (r["on"] == 0)
           & (2 * (r["both"] + r["ridges"]) >= size) & ((r["up"] == 1) | (r["disc"] == 0)))
    part = (r["score"] >= 300) & (r["score"] >= 2 * r["beside"]) & (r["thin"] >= 0.8) & (r["bulk"] >= np.maximum(12, 0.5 * r["much"]))
    end |= r["bare"] >= np.where(r["up"] == 1, np.maximum(LEAST, 0.7 * r["rows"]), np.maximum(2 * LEAST, 0.9 * r["rows"]))
    return np.select([r["part"] == 1, r["side"] == 4, r["side"] == 5, r["side"] == 6], [part, end | border, r["steps"] >= 0.8 * r["rows"], (r["steps"] >= 0.7 * r["rows"]) & ((r["thin"] < 0.3) | (r["bare"] > 0.25))], end)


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


def verdict(known, name, n, found):
    kind, bank, index, _, _, margin, _, _, clock, _, size, _, x = found
    return next((v for x_, clock_, size_, v in known.get((name, n, kind, bank, index, margin), ())
                 if abs(x - x_) <= PLACE and abs(clock - clock_) <= CLOCKS and size <= GROWN * size_ + MOST), "new")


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
    key = sha256(repr((known_code, name, sp_number(name, n))).encode())
    for data in (archive(name).read(n), base(name).read(n, own=True), *shared):
        key.update(sha256(data).digest())
    key = key.hexdigest()
    return file, key, seen[key] if key in seen else checker.check(name, n), time.process_time() - began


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
    verdicts = [verdict(known, name, sp_numbers()[name, n][0], found) for name, n, *found in rows]
    if args.csv:
        with open(args.csv, "w") as f:
            csv.writer(f, lineterminator="\n").writerows(rows)
    for r, v in zip(rows, verdicts):
        if v != "art":
            print(v, *r)
    print(f"{len(files)} files, {looked} looked at: {verdicts.count('new')} new, {verdicts.count('fault')} known faults, {verdicts.count('art')} passed as art")
    return "new" in verdicts


if __name__ == "__main__":
    sys.exit(main())
