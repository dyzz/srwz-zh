"""Whether the 16:9 picture of every battle frame is whole, without a picture:
the baked frames are composed in memory and judged by numbers.

    SRWZ_BAKED=DIR|SRWZ_DISC=ISO [SRWZ_EDITION=original|best]
        check_wide_picture.py [--only TWP:52 TCI] [--also CSV] [--seen FILE] [--workers 8] [--csv FILE]

DIR is what bake_wide_library.py --files wrote, ISO a finished disc. Of a main
edition only what SP has not the same is looked at, and what CSV lists, a
table of bake_wide_library.py: the members of a Chinese disc that are other
than the Japanese; the others are seen with SP's TRICMN alone. FILE keeps what was found, by the bytes of the member and of
this program; what it has already is not looked at again. make_packs.py runs
this before it packs.

It sees what the margins past 4:3 show, over black and over grey, and knows none
of the rules that made it (tests/wide_check.c). A line per fault:

  end     a picture stops in the margin, straight and in plain sight, or
          a seam beside a piece shows. Not one that 4:3 shows as well, at another
          clock, nor a line that goes on inside 4:3.
  border  what 4:3 shows stops at its border.
  bar     an upright bar from top to bottom, lighter or darker than its sides.
  part    a piece of an upright end or of the border, 20 rows or more: a limb
          that stops at it, though most of the line shows nothing.
  front   an upright edge almost from top to bottom: what is on one side of it
          is missing on the other, and that side is plain.

wide-picture-known.csv lists what was looked at, by SP's numbers: `art` is as
drawn, or as only this drawing has it, and passes; `fault` is one still to be
mended, and is counted apart. Not seen: units, backgrounds, HUD and dialogue,
pictures masked by the alpha of the ground, and what lasts one clock.
"""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
import ctypes as ct
from hashlib import sha256
import json
import multiprocessing
from pathlib import Path
import sys
import time
from tempfile import TemporaryDirectory

import numpy as np

from bake_wide_library import read_table
from bake_wide_pieces import Baker, Sequence
from script_assets import ARCHIVES, BAKED, DISC, DOC, EDITION, JP, ROOT, sp_number, sp_numbers
from wide_player import archive, instances, media, tops
from wide_tracks import HIDDEN, WIDE, compiled, native

KNOWN = DOC / "wide-picture-known.csv"
BREAK = np.dtype([(k, "<i4") for k in "handle track side part disc up right rows steps ridges both other on".split()]
                 + [(k, "<f4") for k in "x y much thin bare score beside bulk".split()])
SIDES = "left", "right", "top", "bottom", "border", "bar", "front"
EVERY = 2       # clocks; the triple attacks, whose pictures are mostly shared, EVERY * 3
LEAST = 20      # rows or columns an end is broken for
ALL = 2**64 - 1


class Checker(Baker):
    code = "wide_check"

    def __init__(self, tmp):
        super().__init__(tmp)
        c = self.c = self.sc.c
        p, i, u = ct.c_void_p, ct.c_int, ct.c_uint64
        c.check_frame.argtypes = [p, i, u, i, p, i]
        c.frame_key.argtypes, c.frame_key.restype = [p, i], u
        c.check_inside.argtypes = [p, i, i, i, i, i, p]

    def frames(self, lib, every):
        """(top sequence, clock, frame, the instances to look at)."""
        for key in tops(lib, self.place):
            for clock, frame in self.timeline(lib).play(lib.seq(*key)):
                if clock % every == 0:
                    yield key, clock, frame, ALL
        for key, frames in self.triples(lib):
            for clock, frame in frames:
                own = sum(1 << i for i, q in enumerate(frame) if q[5]["data"] is lib.data)
                if own and clock % (3 * every) == 0:
                    yield key, clock, frame, own

    def breaks(self, lib):
        """{(top sequence or None, handle, track, side, part, margin): [(top, clock, BREAK)]}"""
        out, past, buf = defaultdict(list), set(), np.zeros(1024, BREAK)
        for top, clock, frame, only in self.frames(lib, EVERY):
            at = instances(frame)
            key = self.c.frame_key(*at), only
            if key in past:
                continue
            past.add(key)
            for r in buf[:self.c.check_frame(*at, only, LEAST, buf.ctypes.data, len(buf))].copy():
                shared = r["side"] < 4
                out[None if shared else top, int(r["handle"]), int(r["track"]), int(r["side"]), int(r["part"]), int(r["right"])].append((top, clock, r))
        return out

    def script_track(self, seq, track):
        """The number that a baked track, or the one it goes on from, has on the disc."""
        c, before = Sequence(self.sc.c, seq), -1
        for k in range(track + 1):
            b = c.sample(k)["b"] if seq["cmds"][k] else np.zeros(0, "<u4")
            b = b[[t for t in c.times(k) if t < len(b)]] if len(b) else b
            before += not (len(b) and (b & np.uint32(HIDDEN)).all() and (b & np.uint32(WIDE)).any())
        return before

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
        self.start(name, n)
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
        for (_, handle, track, side, part, right), (seen, r, on) in faults.items():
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
        return [r for r in out if r[0] != "part" or not any(r[1:3] == k and r[5] == m and abs(r[-1] - x) < 12 for k, m, x in long)]


def judge(r):
    """Which of these breaks are faults."""
    size = r["steps"] + np.where(r["up"] == 1, r["ridges"], 0)  # a level line is a thin ray, whole as it is
    border = (r["steps"] >= 30) & (r["much"] >= 20) & (2 * r["other"] < size)
    end = ((size >= np.maximum(LEAST, 0.35 * r["rows"])) & (2 * r["other"] < size) & (r["on"] == 0)
           & (2 * (r["both"] + r["ridges"]) >= size) & ((r["up"] == 1) | (r["disc"] == 0)))
    part = (r["score"] >= 300) & (r["score"] >= 2 * r["beside"]) & (r["thin"] >= 0.8) & (r["bulk"] >= np.maximum(12, 0.5 * r["much"]))
    return np.select([r["part"] == 1, r["side"] == 4, r["side"] == 5, r["side"] == 6], [part, end | border, r["steps"] >= 0.8 * r["rows"], (r["steps"] >= 0.7 * r["rows"]) & ((r["thin"] < 0.3) | (r["bare"] > 0.25))], end)


def listed():
    """{(archive, member of SP, kind, bank, sequence, margin): verdict}"""
    with KNOWN.open() as f:
        return {(r["archive"], int(r["member"]), r["kind"], int(r["bank"]), int(r["sequence"]), r["margin"]): r["verdict"]
                for r in csv.DictReader(f)}


def program():
    """Hash of all that decides what is found in given bytes. Not of the tables
    and drawings, wide_cases.py among them, that only decide what is baked."""
    sys.path.insert(0, str(ROOT / "tools/widescreen"))
    from battle_data import DRAWINGS, sources
    only_baked = "wide_cases.py", "scan_wide_units.py", "wide_nodes.py", "wide_strips.py", "shot_keys.h", "write_wide_shots.py", ".csv", ".txt"
    code = {k: v for k, v in sources().items() if not k.startswith(DRAWINGS) and not k.endswith(only_baked)}
    own = [Path(__file__).resolve(), ROOT / "decomp/sp/matching/tests/wide_check.c"]
    return sha256(repr((sorted(code.items()), [p.read_bytes() for p in own])).encode()).hexdigest()


def begin(folder, code, past):
    global checker, known_code, seen
    native(folder)
    checker, known_code, seen = Checker(folder), code, past


def work(file):
    """(file, what identifies its bytes, what is found, the time it took)"""
    began, (name, n) = time.process_time(), file
    # A script shows pictures of TRICMN too, and a triple attack plays on its stages.
    shared = [archive("TRICMN").read(k) for k in range(ARCHIVES["TRICMN"])] if name == "TWP" else []
    key = sha256(repr((known_code, name, sp_number(name, n))).encode())
    for data in (archive(name).read(n), *shared):
        key.update(sha256(data).digest())
    key = key.hexdigest()
    return file, key, seen[key] if key in seen else checker.check(name, n), time.process_time() - began


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--only", nargs="+", metavar="ARCHIVE[:N]")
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
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), begin, (tmp, code, dict(past))) as pool:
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
    verdict = [known.get((name, sp_numbers()[name, n][0], kind, bank, index, margin), "new")
               for name, n, kind, bank, index, _, _, margin, *_ in rows]
    if args.csv:
        with open(args.csv, "w") as f:
            csv.writer(f, lineterminator="\n").writerows(rows)
    for r, v in zip(rows, verdict):
        if v != "art":
            print(v, *r)
    print(f"{len(files)} files, {looked} looked at: {verdict.count('new')} new, {verdict.count('fault')} known faults, {verdict.count('art')} passed as art")
    return "new" in verdict


if __name__ == "__main__":
    sys.exit(main())
