"""Units of the SP battle animations that come from nowhere, or go nowhere,
where only 16:9 sees it.

Offline. Every script is played as wide_player plays it, with the real
unit files mounted: as the attacker the unit whose weapon the script is
(BTL/SIWP.BIN and BTL/SIRB.BIN), as the target each of TARGETS. Each unit is
drawn alone on its continuous path to estimate motion. When confirming a
pop we draw the actual frame, including GS coordinate wrap. Played twice
where the ending differs: the target lives, or is destroyed.

A unit is listed when it appears or goes while it stands wholly outside the
4:3 picture and inside the 16:9 one, and its own speed would still have it in
sight one frame before or after. Not listed: what other pictures cover, what
goes with a cut to another shot, a unit that just walks on, and fewer than
LEAST frames, too short to see, unless 4:3 never shows it in that run at all.

Writes unit-pushes.csv, which bake_wide_pieces.py puts into the scripts: from
clock `first` to `last` 16:9 has the unit further out by up to `push` GS
units, so that it comes in or goes out past the wider border. `out` grows to
the whole of it at `last`, `in` shrinks from the whole of it at `first`,
`all` has it all the time: 4:3 never shows the unit there.

For the original Z or The Best (SRWZ_EDITION) it plays the files that are not
the same elsewhere, and writes a table of its own (wide_cases.unit_pushes).
"""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
import ctypes as ct
import pickle
from tempfile import TemporaryDirectory
import time

import numpy as np

from bake_wide_pieces import Baker
from script_assets import ARCHIVES, DISC, EDITION, ROOT, commands, members, resource, sp_numbers, tracks
from wide_cases import push_at, push_table
from wide_files import mounts
from wide_stops import add_mounts, reviewed
from wide_mount_holds import COMMON_HOLDS, held, with_holds
from wide_player import BG, HALF169, TRIPLE, Library, Timeline, archive, instances, media, tops

RAW = ROOT / f"work/analysis/wide-scan/units{'' if EDITION == 'sp' else '-' + EDITION}.pkl"
# Targets: the median width (116 units), the widest (321), the tallest, which is
# lopsided too (303 x 301), the smallest (55), and one between (209).
TARGETS, LEAST = tuple(next(n for (name, n), (sp, _) in sp_numbers().items() if (name, sp) == ("TRB", number))
                       for number in (28, 331, 142, 84, 296)), 3  # by SP's numbers
W, H, FINE = 160, 28, 56  # a cell of the first look is 5.3 x 8 GS units
SIDE = np.r_[0:20, 140:160]
SEEN, CUT = 6, .25  # cells it must show; the part of the picture a cut changes
HALF_UNIT, SPARE = 60, 15  # half a wide unit, and what one has over TRB 28 there
EASE, END, STEPS = 8, 9999, 5
# GS units: as far as the 16:9 border is from the 4:3 one; and the most a corner
# is worth in one frame, since small units, which just walk by, go as fast.
CORNER, STRIDE = 107, 30
RARE = 27  # of the 532 plays of a common script: what fewer units do there is left
ENDS = {7: True, 8: False}  # groups of a target that lives, or is destroyed


class Units(Timeline):
    """attach_actor_part: which motions of a target play."""
    banks = 0, 1, *Timeline.banks
    lives = True

    def command(self, node, t, q, path, depth):
        if node.seq["kinds"][t] in (128, 129):
            code, _, bank, _, group = (bytes(q) + bytes(8))[:5]
            if code == 2:
                bank = node.wait.get(("bank", t), bank)
            if code in (0, 1, 2) and bank == 1:
                if node.wait.get(("dead", t)):
                    return
                if ENDS.get(group, self.lives) != self.lives or 9 <= group <= 14:
                    if code != 2:
                        node.wait["bank", t] = bank
                    return
                if group == 8:
                    node.wait["dead", t] = 1
        return super().command(node, t, q, path, depth)


def attackers():
    """{TWP: the TRB of the unit whose weapon it is}."""
    with open(DISC, "rb") as f:
        def read(name):
            f.seek(members()[name].extent_lba * 2048)
            return np.frombuffer(f.read(members()[name].size), np.uint8)
        weapons = read("BTL/SIWP.BIN").reshape(-1, 21, 8)
        units = read("BTL/SIRB.BIN").reshape(-1, 12)
    found = defaultdict(Counter)
    for u, s in np.argwhere(weapons.any(2)):
        found[int(weapons[u, s, 0]) | int(weapons[u, s, 1]) << 8][int(units[u, 0]) | int(units[u, 1]) << 8] += 1
    return {n: c.most_common(1)[0][0] for n, c in found.items()}


def start(owners, folder=None):
    global B, ONLY, OWNERS, TRB, TMP
    TMP = TemporaryDirectory()
    B, OWNERS, TRB = Baker(folder or TMP.name), owners, archive("TRB")
    B.timeline = Units
    ONLY = ct.c_ulonglong.in_dll(B.sc.c, "shot_only")
    B.sc.c.unit_footprint.argtypes = B.sc.c.shot_frame.argtypes


def library(n, target=TARGETS[0], data=None):
    """The script with its units. data: in place of the disc's."""
    d, blocks = media("TWP", n) if data is None else (data, list(archive("TWP").resources(n, data)))
    if not blocks:
        return None
    B.start("TWP", n)
    B.sc.c.clear_seqs()
    sources = [(d, blocks), B.common] + [(s, [(TRIPLE + k, 0, len(s))]) for k, s in enumerate(B.stages)]
    for member, bank in ((OWNERS.get(n, TARGETS[0]), 0), (target, 1)):
        e = bytes(bytearray(TRB.read(member)))  # the same unit may fight itself
        sources += [(e, [(bank, lo, hi)]) for _, lo, hi in TRB.resources(member, e)]
    return Library(B.sc, sources)


def shots(lib):
    """(key, its frames as (clock, frame)). Among three attackers the first
    place is enough: the three fire the same units."""
    for key in tops(lib):
        yield key, ((c, f) for c, f, _ in B.play(lib, key))
    B.look()
    for key, frames in B.triples(lib):
        if key[2] == 0:
            yield key, frames


def units(frame):
    """{instance: the instances of the unit it is the root of}"""
    top, out = {}, {}
    for i, q in enumerate(frame):
        if q[5]["bank"] in (0, 1):
            top[i] = top.get(q[2], i)
            out.setdefault(top[i], []).append(i)
    return out


def who(frame, r):
    """Bank, track, path and which attacker or target."""
    q = frame[r]
    return q[5]["bank"], q[3], q[4][:-1], frame[q[2]][5]["slots"][q[3]]


def paint(frame, keep, height, *, footprint=False):
    render = B.sc.c.unit_footprint if footprint else B.sc.c.shot_frame
    rgb = np.zeros((height, W, 3), np.float32)
    ONLY.value = sum(1 << i for i in keep) or 1 << 63
    try:
        render(*instances(frame), 1.0, 1, HALF169, W, height, (ct.c_float * 3)(*BG), rgb.ctypes.data)
    finally:
        ONLY.value = 0
    return np.clip(rgb, 0, 255)


def boxes(frame, cache, banks):
    """{unit: (its instance, cells in 4:3, cells in all, x0, x1, y0, y1, its node
    is right of the middle)}"""
    out = {}
    for r, mine in units(frame).items():
        if frame[r][5]["bank"] not in banks:
            continue
        need = set()
        for i in mine:
            while i >= 0 and i not in need:
                need.add(i)
                i = frame[i][2]
        what = tuple(frame[i][:4] for i in sorted(need)) + B.view()
        if what not in cache:
            m = np.abs(paint(frame, mine, H, footprint=True) - BG) > 24
            m = m[..., 0] | m[..., 1] | m[..., 2]
            x, y = np.flatnonzero(m.any(0)), np.flatnonzero(m.any(1))
            cache[what] = (int(m[:, 20:140].sum()), int(m.sum()),
                           *((int(x[0]), int(x[-1]) + 1, int(y[0]), int(y[-1]) + 1) if len(x) else (0,) * 4),
                           node(frame, r)[4] > 0)
        out[who(frame, r)] = (r, *cache[what])
    return out


def in_sight(box):
    x, y = (min(box[1], W) - max(box[0], 0)), (min(box[3], H) - max(box[2], 0))
    return x * y if x >= 2 and y > 0 else 0


def stays(end, before):
    """Would the unit of the box `end` still show, going on as it came?"""
    box = end[3:]
    if before and before[2]:
        box = [2 * a - b for a, b in zip(box, before[3:])]
    return in_sight(box) >= 4


def runs(rows):
    """(the run's frames, which of them open and close it outside 4:3)."""
    seen = sorted(k for k, q in rows.items() if q[2])
    for part in np.split(seen, np.flatnonzero(np.diff(seen) > 1) + 1) if seen else ():
        part = part.tolist()
        within = [k for k in part if rows[k][1]]
        lead = part[:part.index(within[0])] if within else part
        tail = part[part.index(within[-1]) + 1:] if within else part
        if lead and stays(rows[lead[0]], rows.get(part[0] + 1) if len(part) > 1 else None):
            yield "in", lead, not within
        if tail and stays(rows[tail[-1]], rows.get(part[-1] - 1) if len(part) > 1 else None):
            yield "out", tail, not within


def look(frame, other, r):
    """Cells the unit shows in the sides of the whole picture, and how much of
    the picture beside the units changes with the frame it is missing from."""
    mine, all_units = units(frame)[r], [i for q in units(frame).values() for i in q]
    rest = [i for q in units(other).values() for i in q]
    ids, others = range(len(frame)), range(len(other))
    gone = np.abs(paint(frame, ids, FINE) - paint(frame, [i for i in ids if i not in mine], FINE)).max(2) > 24
    change = np.abs(paint(frame, [i for i in ids if i not in all_units], FINE) -
                    paint(other, [i for i in others if i not in rest], FINE)).max(2) > 40
    return int(gone[:, SIDE].sum()), float(change.mean())


def node(frame, r):
    m = (ct.c_float * 6)()
    B.sc.c.node_matrix(*instances(frame), 1.0, *frame[r][2:4], m)
    return m


def walks(beside, end, before, name):
    """Does the unit just move on, in the same motion, to where it is not
    seen? Then nothing pops; its picture only got narrower. Its step is held
    against those of `before`, since many motions stand still for up to four
    frames and then move at once."""
    at = []
    for frame in (beside, end, *before):
        r = next((r for r in units(frame) if who(frame, r) == name), None)
        if r is None:
            break
        handle, clock = frame[r][:2]
        # The actor can change pose immediately *after* entering, as in
        # TWP 838. Do not bridge a change across the missing frame itself.
        if at and handle != at[-1][0]:
            if len(at) != 2 or min(clock, at[-1][1]) != 0:
                break
        elif at and abs(clock - at[-1][1]) > 1:
            break
        at.append((handle, clock, np.array(node(frame, r)[4:6])))
    steps = [a[2] - b[2] for a, b in zip(at, at[1:])]
    if len(at) >= 3 and at[1][0] != at[2][0]:
        # Require a fast, steady crossing, including at least one more
        # step in the new pose. A stationary swap is still a candidate.
        return (len(steps) >= 3 and abs(steps[0][0]) >= STRIDE
                and all(np.abs(steps[0] - s).max() <= STRIDE / 2 for s in steps[1:3]))
    return any(np.abs(steps[0] - s).max() <= .5 * np.abs(s).max() + 8 for s in steps[1:])


def push(frame, r, box):
    """How far a wide unit has to go to be past the 16:9 border: from where its
    node stands, or, when this one's motion reaches further in than that, from
    its own inner edge."""
    m = node(frame, r)
    side = 1 if box[3] + box[4] > W else -1
    unit, half = float(np.hypot(m[0], m[1])), HALF169 / B.seen.zoom
    reach = (W - box[3] if side > 0 else box[4]) * 2 * half / W
    return side * max(half + HALF_UNIT * unit + 5 - side * m[4], reach + SPARE * unit)


def turns(frame, view, shown, other, how):
    """The units of `shown` that `other`, the frame beside, has not: how, the
    clock, how far each has to go to be past the 16:9 border, and how far to be
    past the 4:3 one."""
    was = B.view()
    B.look(view)
    for name, q in shown.items():
        if q[2] and not name[2] and not (name in other and other[name][2]):
            far, cell = push(frame, q[0], q), 2 * HALF169 / B.seen.zoom / W
            inner = 140 - q[3] if far > 0 else q[4] - 20
            yield name, (how, frame[frame[q[0]][2]][1], round(far), round(max(inner, 0) * cell))
    B.look(was)


def one(n):
    frames, found, plays = 0, [], {}
    for target in TARGETS:
        lib = library(n, target)
        if not lib:
            break
        # The attacker is the same each time.
        count, got, met = against(n, lib, (0, 1) if target == TARGETS[0] else (1,),
                                  plays.setdefault(target, defaultdict(lambda: tuple(set() for _ in range(6)))))
        frames += count
        found += [(*q, target) for q in got]
        if not met:
            break  # no target in this script
    # Of TRICMN's tracks all, since other files may list them.
    listed = {q[:5] for q in found}
    return frames, found, {(t, *k): v for t, mine in plays.items() for k, v in mine.items()
                           if k in listed or k[0] == "TRICMN"}


def against(n, lib, banks, plays):
    """The frames of the script with one target, what they list of the units
    of `banks`, and whether the target is in them. Adds to `plays`."""
    splits = any(bank == 1 and g in ENDS for b, (r, _, dd) in lib.res.items()
                 if b not in (0, 1) and (b < TRIPLE or not tops(lib))
                 for lo, hi in zip(r.table, r.table[1:]) for _, bank, g in mounts(dd, lo, hi))
    frames, found, caches, met = 0, [], defaultdict(dict), False
    for Units.lives in (True, False) if splits else (True,):
        asked = {}
        for key, play in shots(lib):
            rows, clocks, places, tips, last = defaultdict(dict), [], {}, defaultdict(set), None
            for k, (clock, frame) in enumerate(play):
                clocks.append(clock)
                now = frame, B.view(), boxes(frame, caches[key], banks)
                if last:
                    for name, tip in (*turns(*last, now[2], "out"), *turns(*now, last[2], "in")):
                        tips[name].add(tip)
                last = now
                for name, q in now[2].items():
                    met |= name[0] == 1
                    rows[name][k] = q
                    if not name[2]:
                        places[name] = place(frame[frame[q[0]][2]][5], n, name[1])
            frames += len(clocks)
            asked[key] = []
            for name, where in places.items():
                begins, ends, inside, *sides, ways = plays[where]
                ways |= tips[name]
                shown = {k for k, q in rows[name].items() if q[2]}
                begins |= {clocks[k] for k in shown if k - 1 not in shown}
                ends |= {clocks[k] for k in shown if k + 1 not in shown}
                inside |= {clocks[k] for k in shown if rows[name][k][1]}
                for k, q in rows[name].items():
                    sides[q[7]].add(clocks[k])
            for name, r in rows.items():
                # A clock can stand still while the unit's own motion goes on.
                within = {clocks[k] for k, q in r.items() if q[1]}
                for how, part, whole in runs(r):
                    part = [k for k in part if clocks[k] not in within]
                    if part and (whole or len(part) >= LEAST):
                        asked[key].append((name, how, part, whole, {k: r[k] for k in part}))
        for key, play in shots(lib):
            if asked[key]:
                found += list(confirm(play, asked[key], n))
    return frames, found, met


def place(seq, n, track):
    """Archive, file, bank, sequence and track, as the table names them."""
    if seq["bank"] < TRIPLE:
        return "TWP", n, seq["bank"], seq["index"], track
    return "TRICMN", seq["bank"] - TRIPLE + 2, 2, seq["index"], track


def confirm(play, asked, n):
    need = {k + e for _, _, part, _, _ in asked for k in part for e in range(-STEPS, STEPS + 1)}
    kept = {k: (c, f, B.view()) for k, (c, f) in enumerate(play) if k in need}
    for name, how, part, whole, box in asked:
        end, beside = (part[0], part[0] - 1) if how == "in" else (part[-1], part[-1] + 1)
        if beside not in kept or name[2]:
            continue  # the shot begins or ends with it; or it hangs in a part, as in 595, where the picture turns black
        _, frame, view = kept[end]
        B.look(view)
        back = [end + k * (end - beside) for k in range(1, STEPS + 1)]
        if walks(kept[beside][1], frame, [kept[k][1] for k in back if k in kept], name):
            continue
        shows, change = look(frame, kept[beside][1], box[end][0])
        if shows < SEEN or change >= CUT:
            continue
        o = frame[frame[box[end][0]][2]]
        far = [push(kept[k][1], box[k][0], box[k]) for k in (part if whole else [end])]
        clocks = [kept[k][1][kept[k][1][box[k][0]][2]][1] for k in (part[0], part[-1])]
        yield (*place(o[5], n, name[1]), *clocks,
               "all" if whole else how, round(max(far, key=abs)))


FIELDS = "archive", "file", "bank", "sequence", "track", "first", "last", "how", "push"


def table(found, plays):
    """What several plays list, as rows: each target's own, since a wide one
    can be in the picture where a small one is still outside. They may overlap;
    the furthest of them counts (push_at). A wide target of which 4:3 still
    shows a corner is not listed, but goes the same way: where the listed ones'
    rows already take it past the 4:3 border, it gets rows past the 16:9 one."""
    tracks = defaultdict(lambda: defaultdict(list))
    often = Counter((*q[:5], q[7], q[9]) for q in found)
    for *where, first, last, how, far, target in sorted(set(found)):
        if where[0] == "TWP" or often[*where, how, target] >= RARE:
            tracks[tuple(where)][target, how].append((first, last, far))
    rows = []
    for where, spans in tracks.items():
        def lines():
            return sorted({q for (target, how), group in spans.items()
                           for q in stretch(group, how, plays[target, *where])})
        listed = lines()
        for target in TARGETS:
            for how, clock, far, clear in sorted(plays[target, *where][5]) if (target, *where) in plays else ():
                at = push_at(listed, clock)
                if at * far > 0 and abs(far) > abs(at) + 8 and clear <= min(abs(at), CORNER):
                    step, end = (-1 if how == "out" else 1), clock
                    while abs(end + step - clock) < 2 * EASE and push_at(listed, end + step) * far > 0:
                        end += step
                    if abs(far) <= STRIDE * (abs(end - clock) + 1):
                        spans[target, how].append((*sorted((clock, end)), far))
        mine = lines()
        rows += [(*where, *q) for q in mine]
    return sorted(part for row in rows for part in stop_at_launch(row))


def stop_at_launch(row):
    """The actor scan follows TRB (banks 0/1). On returning to a TRI
    camera the unit can instead be part of a weapon (bank 3). Continuing
    to displace its mount moves the shot too, even after it reaches the
    centre of the screen. Keep the entry pose, then ease back into place.
    """
    name, n, bank, scene, track, first, last, how, far = row
    if name == "TRICMN" and bank == 2 and how == "all" and last == END - 1:
        data = archive(name).read(n)
        table = resource(data, 0, len(data)).table
        i, pos, end = list(tracks(data, table[scene], table[scene + 1]))[track]
        if i > 0 and data[pos + 1] in (128, 129):
            detached, current = False, None
            for clock, instructions in commands(data, i, pos, end):
                for q in instructions:
                    if q[0] == 3:
                        detached = True
                    if q[0] in (0, 1):
                        current = q[2]
                    if first < clock and detached and q[0] in (0, 1, 2) and current == 3:
                        return [(*row[:6], clock - 1, how, far),
                                (*row[:5], clock, clock + EASE - 1, "in", far)]
    return [row]


def stretch(spans, how, play):
    """The rows of one target's spans. Once out a unit stays out, for wider
    ones than those played here, until it comes again; then it is let in
    during the EASE clocks before. The same the other way before it comes in."""
    rows, groups, (begins, ends, inside, *sides, _) = [], [], play
    for first, last, far in sorted(spans):
        if groups and first <= max(q[1] for q in groups[-1]):
            groups[-1].append((first, last, far))
        else:
            groups.append([(first, last, far)])
    for g in groups:
        lo, hi, far = min(q[0] for q in g), max(q[1] for q in g), max((q[2] for q in g), key=abs)
        outer, inner = min(q[1] for q in g), max(q[0] for q in g)
        across = sides[far < 0]  # there it would come in from the other side
        if how != "in":
            stop = min((c for c in begins | inside | across if c > hi), default=END)
            ease = 0 if stop == END else min(EASE, (stop - hi - 1) // 2)
            a = hi + 1 if how == "all" else outer + 1
            rows += [(a, stop - ease - 1, "all", far)] if a < stop - ease else []
            rows += [(stop - ease, stop - 1, "in", far)] if ease else []
        if how != "out":
            stop = max((c for c in ends | inside | across if c < lo), default=-1)
            ease = 0 if stop < 0 else min(EASE, (lo - stop - 1) // 2)
            b = lo - 1 if how == "all" else inner - 1
            rows += [(stop + 1 + ease, b, "all", far)] if b > stop + ease else []
            rows += [(stop + 1, stop + ease, "out", far)] if ease else []
        rows.append((lo if how != "in" else inner, hi if how != "out" else outer, how, far))
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--twp", type=int, nargs="*", help="only these, and write nothing")
    p.add_argument("--write", action="store_true", help="with --twp: the table all the same")
    p.add_argument("--table", action="store_true", help="only the table, from what the last run found")
    p.add_argument("--workers", type=int, default=8)
    args = p.parse_args()
    jobs = () if args.table else args.twp or [
        n for n in range(ARCHIVES["TWP"]) if EDITION == "sp" or sp_numbers()["TWP", n][1] == "other"]
    frames, found, plays, began = 0, [], {}, time.time()
    # Unlike multiprocessing.Pool this one gives up when start fails.
    with ProcessPoolExecutor(args.workers, initializer=start, initargs=(attackers(),)) as pool:
        for k, done in enumerate(as_completed([pool.submit(one, job) for job in jobs]), 1):
            count, got, seen = done.result()
            for where, sets in seen.items():
                for mine, theirs in zip(plays.setdefault(where, tuple(set() for _ in sets)), sets):
                    mine |= theirs
            frames += count
            found += got
            if not k % 250:
                print(k, "of", len(jobs), round(time.time() - began), "s", flush=True)
    if args.table:
        found, plays = pickle.loads(RAW.read_bytes())
    elif args.write or not args.twp:
        RAW.write_bytes(pickle.dumps((found, plays)))
    rows = [r for r in table(found, plays) if EDITION == "sp" or r[0] == "TWP"]
    rows = add_mounts(rows, (r for n, stops in reviewed(EDITION).items() if not args.twp or n in jobs
                             for r in stops))
    rows = with_holds(rows, (r for (_, n), holds in held(EDITION).items() if not args.twp or n in jobs
                             for r in holds))
    if EDITION == "sp":
        present = {r[1] for r in rows if r[0] == "TRICMN"}
        chosen = (h for h in COMMON_HOLDS if not args.twp or h.file in present)
        rows = with_holds(rows, chosen, "TRICMN")
    print(len({r[:2] for r in rows}), "files,", len(rows), "runs,", frames, "frames,", round(time.time() - began), "s")
    if args.twp and not args.write:
        for r in rows:
            print(*r)
        return
    with push_table(EDITION).open("w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(FIELDS)
        out.writerows(rows)


if __name__ == "__main__":
    main()
