"""Where a unit's shadow that waits past the 4:3 border has to be in 16:9.

The game draws the shadows itself, at tracks of types 130 and 131. In 4:3 such
a track often stops just past the border once the unit is gone, or waits there
for it. Listed is where it rests there for LEAST clocks or more, in the 16:9
picture, with nothing above it. A short stop at the end of a reviewed exit
also counts, since even the last clock can last for a whole line of dialogue.
From where its middle passes the 4:3 border a free shadow
goes up to FAR times as fast to clear the 16:9 border. Do not accelerate
an offscreen mark beyond the range of the GS vertex coordinates.
Wide and magnified marks can extend past that estimate during a shot.
wide-shadow-waits.csv records holds verified by isolating submitted marks.
Check their full width and original track as well as the displacement.

    [SRWZ_EDITION=original|best] SRWZ_BAKED=DIR push_wide_shadows.py [--only N ...] [--write]
    [SRWZ_EDITION=original|best] SRWZ_DISC=ISO push_wide_shadows.py --check ISO [--seen FILE]

DIR: the files as bake_wide_library.py --files wrote them, which have the units
and drawings pushed out already. Writes shadow-pushes.csv, which
bake_wide_pieces.py lays into cx and cy of the tracks: from clock `first` to
`last` 16:9 has the shadow x0 to x1 scene units further on. Offline.

--check: does the table still fit a finished disc? SRWZ_DISC is the one it was
made from. A drawing that is pushed out, or a unit that goes elsewhere, leaves a
shadow behind that had none before. FILE keeps the answers, by the bytes of the
member and of this program.
"""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import ctypes as ct
from functools import lru_cache
from hashlib import sha256
import json
import multiprocessing
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

from check_wide_picture import program
from push_wide_parked import lines
from scan_wide_parked import Parked, script
from script_assets import ARCHIVES, Archive, EDITION, sp_number, sp_numbers
from wide_cases import moving_shadows, parked, picture_pushes, push_at, shadow_table, unit_pushes
from wide_player import HALF169, archive, instances, tops
from wide_tracks import compiled, native
from wide_stops import reviewed
from reviewed_returns import reviews
from shadow_waits import add_waits, covered_motion, handled, vertically_clear, waits

EDGE, OUT = 320, HALF169 + 150  # GS units: the 4:3 border; where the middle of the widest shadow is out of sight
LEAST, SLOW, WIDTH, SMALL = 8, 4, 70, .3  # clocks; GS units a clock; half a shadow; its least scale
CLOSE, FAR = 345, 7  # nearer in than that 4:3 shows it, too; the most it may gain
TALL = 190  # lines, of 224: what is as high as the picture is a background
FIELDS = "archive", "file", "bank", "sequence", "track", "first", "last", "x0", "x1"


def free_shadow_push(x, scale, zoom, gain):
    """Return a scene-space delta for a mark beyond the 4:3 border.

    GS vertices have 12 integer bits, centered at 2048. A vertex that wraps
    can stretch the shadow right across the picture. Leave room for the
    widest submitted mark (250), line fitting and rounding. Never move a
    mark back towards the screen if the original already exceeds the limit.
    """
    if zoom <= 0 or abs(x) <= EDGE or gain <= 0:
        return 0.
    requested = (abs(x) - EDGE) * gain
    room = 2048 - 32 - abs(x) - 125 * abs(scale * zoom)
    motion = min(requested, max(0., room)) / zoom
    return motion if x > 0 else -motion


def rests(at):
    """Is it at rest there? For each frame of a stretch past the border."""
    slow = np.append(np.abs(np.diff(at)) <= SLOW, True)
    slow &= np.append(True, slow[:-1])
    seen = slow & (np.abs(at) < HALF169 + WIDTH)
    out = np.zeros(len(at), bool)
    k = np.flatnonzero(seen)
    for part in np.split(k, np.flatnonzero(np.diff(k) > 1) + 1) if len(k) else ():
        out[part] = len(part) >= LEAST
    return out


def covered(xs, above, nodes):
    """In which of these frames in a row does a unit stand above the shadow, or
    a picture that rests there with it? Smoke and streaks just go by."""
    out, stay = np.zeros(len(xs), bool), defaultdict(dict)
    for i, x in enumerate(xs):
        out[i] = any(abs(x - n) < WIDTH for n in nodes[i])
        for who, a, b in above[i]:
            if min(b, x + WIDTH, HALF169) - max(a, x - WIDTH, -HALF169) > 20:
                stay[who][i] = (a + b) / 2 - x
    for at in stay.values():
        if len(at) >= max(LEAST, .3 * len(xs)) and np.ptp(list(at.values())) < .5 * WIDTH:
            out[list(at)] = True
    return out


# A drawing that leaves on its own clock can keep its shadow until the
# end of a beam. The replacement layer has WIDE_HIDDEN, just like a strip.
# Omitting it from the test above would start moving the shadow too early.
# SP number, camera, shadow -> original picture track, start of the exit, end.
EXITS = {
    (469, 2, 4): (8, 230, 239),
    (676, 0, 3): (27, 353, 354),
    (681, 12, 3): (21, 353, 354),
    (685, 12, 3): (27, 353, 354),
    (690, 12, 3): (21, 353, 354),
}


@lru_cache(maxsize=1)
def departures():
    """The picture and its ground shadow move the same amount in scene x.
    A shadow has its own height on the ground, independent of picture y."""
    moves, linked = picture_pushes(), {}
    for (name, n), sequences in moves.items():
        if name != "TWP":
            continue
        sp = sp_number(name, n)
        for (number, j, shadow), (track, first, last) in EXITS.items():
            if sp != number:
                continue
            at = sequences.get((2, j), {}).get(track, {})
            if first in at and at[first][0] or any(t not in at for t in range(first + 1, last + 1)):
                raise ValueError(f"TWP {n} camera {j}: incomplete exit on picture {track}")
            linked[n, 2, j, shadow] = {t: float(at[t][0]) for t in range(first + 1, last + 1)}
    return linked


def follow(exit_x, proposed):
    """Constrain just the border crossing that contains this exit.
    Keep an earlier, independent crossing of the same shadow intact."""
    if not exit_x or proposed.keys().isdisjoint(exit_x):
        return proposed
    if not exit_x.keys() <= proposed.keys() or any(proposed[t] * x <= 0 for t, x in exit_x.items()):
        raise ValueError("the shadow no longer leaves with its picture")
    return exit_x


@lru_cache(maxsize=1)
def brief_exits():
    """Short exits on the drawing's own clock. Like the shadow scan, work on
    each edition's own members. Shared members take the source edition's table."""
    moves, plans = picture_pushes(), defaultdict(dict)
    for (name, n), stops in parked().items():
        if name != "TWP":
            continue
        for bank, j, picture, first, last, mode in stops:
            if mode != "exit" or not 0 < last - first < LEAST:
                continue
            at = moves.get((name, n), {}).get((bank, j), {}).get(picture, {})
            # Some sub-scenes use a parent's clock. Never reinterpret a
            # partial or offset range as movement on the local clock.
            if first in at and at[first][0] or any(t not in at for t in range(first + 1, last + 1)):
                continue
            plans[n][bank, j, picture, first] = {t: float(at[t][0]) for t in range(first + 1, last + 1)}
    return plans


def stopped_exit(plans, where, clocks, xs, ys, sizes, zooms, units):
    """A ground mark that comes to rest with an outgoing body. Require all
    the clocks, from the last original pose through the cut, in one crossing.
    Never move another unit's shadow, a moving effect, or an off-screen layer."""
    found = {}
    for (bank, j, _, first), moves in plans.items():
        if (bank, j) != where[:2]:
            continue
        at = [i for i, t in enumerate(clocks) if t == first or t in moves]
        if [clocks[i] for i in at] != [first, *moves]:
            continue
        if any(not CLOSE <= abs(xs[i]) < HALF169 + WIDTH or abs(ys[i]) >= 112 or sizes[i] < SMALL
               or any(abs(xs[i] - x) < WIDTH for x in units[i]) for i in at):
            continue
        if np.ptp(xs[at]) > SLOW or np.ptp(ys[at]) > SLOW:
            continue
        if any(xs[i] * moves[clocks[i]] <= 0 for i in at[1:]):
            continue
        # Some ground sprites reach farther into the frame than the
        # drawing itself. Preserve the timing and the fraction of travel
        # at each clock, but put the whole shadow beyond the edge.
        i = at[-1]
        if zooms[i] <= 0:
            raise ValueError(f"bad exit zoom {where}")
        distance = abs(moves[clocks[i]])
        reach = np.ceil((OUT - abs(xs[i])) / zooms[i])
        gain = max(1., float(reach) / distance)
        travel = {clock: x * gain for clock, x in moves.items()}
        if found and travel != found:
            raise ValueError(f"ambiguous shadow exit {where}")
        found = travel
    return found


def check_stop(item, seq, frame, positions, m, zoom, pushed):
    """An approved correction must fit its unmodified pose and the unit
    table in use. A native hold can outlast its last moving clock."""
    at = frame[0][1]
    if at not in (item.anchor, item.near, item.full):
        return
    for t, kinds in ((item.shadow, (130, 131)), (item.actor, (128, 129))):
        if not t:
            continue
        if t >= len(seq["kinds"]) or seq["kinds"][t] not in kinds:
            raise ValueError(f"missing edge track {item} track {t}")
        baker.sc.c.node_matrix(*positions, 1., 0, t, m)
        x = m[4] * zoom
        if at == item.anchor and t == (item.shadow or item.actor):
            item.validate(seq["length"] - 1, x, zoom)
        if x * item.push <= 0 or abs(x) < 319:
            raise ValueError(f"move crosses the original frame {item} at {at}: {x}")
        if t == item.actor:
            moves = pushed.get((2, item.sequence), {}).get(t, [])
            if push_at(moves, at) != push_at(item.legs(), at):
                raise ValueError(f"unit does not follow shadow at {at}: {item}")


def add_stops(rows, stops):
    for item in stops:
        if not item.shadow:
            continue
        key = ("TWP", item.file, 2, item.sequence, item.shadow)
        for a, b, x0, x1 in item.shadow_lines():
            if any(r[:5] == key and r[5] <= b and r[6] >= a for r in rows):
                raise ValueError(f"competing shadow displacement {item}")
            rows.append((*key, a, b, x0, x1))
    return sorted(rows)


# A ground submission can survive long after its last painted field.
# One entry per exact pair of decoded scripts. The signature covers the
# entire path past the old border, including the approach to the stop.
# SP 756: paired GS draws with all four owners, both apertures, found the
# last ground pixels at clock 102. The actor correction starts at 104.
# Accelerating the ground at 101 would remove part of the original exit.
GROUND_EXITS = {
    ("sp", 756, (2, 2), (2, 2, 6)): (
        (101, 121, 164),
        "73ddb0590f0be69d63fb9bdbd78eb8ee5e193ab88e29d0c2c264fcf31337c016",
        "e31f5fc87ed9e8bbf7f9ac4ad1025baa3718a3a381dde646d06029d3ff2d74c4",
    ),
}


def reviewed_ground_exit(edition, n, camera, track, stop, segment, original, baked):
    """Reject partial matches, including another stop on the same track."""
    record = GROUND_EXITS.get((edition, n, camera, track))
    if not record:
        return False
    (first, held, last), before, after = record
    return (tuple(stop) == tuple(range(first, held + 1))
            and tuple(segment) == tuple(range(first, last + 1))
            and sha256(original).hexdigest() == before
            and sha256(baked).hexdigest() == after)


def one(n):
    b, (d, blocks) = baker, archive("TWP").file(n, own=True)  # whose track numbers the table has
    if not blocks:
        return []
    b.start("TWP", n)
    stops = reviewed(EDITION).get(n, ())
    extra = waits(EDITION).get(n, ())
    motions = moving().get(("TWP", n), {})
    unchecked = {(item, t) for item in extra for t in range(item.start, item.end + 1)}
    seen = set()
    m, buf, plays = (ct.c_float * 6)(), np.zeros((2048, 8), "<f4"), []
    corners = np.zeros((2048, 11), "<f4")
    pushed = mounted().get(("TWP", n), {})
    lib = b.library(d, blocks)
    for key in tops(lib):
        shadows, units = defaultdict(dict), defaultdict(list)
        end_poses = [stop for stop in stops if key == (2, stop.sequence)]
        waiting = [item for item in extra if key == (2, item.sequence)]
        for k, (_, frame, view) in enumerate(b.play(lib, key)):
            at = instances(frame)
            for item in end_poses:
                check_stop(item, frame[0][5], frame, at, m, view[0], pushed)
                if frame[0][1] == item.anchor:
                    seen.add(item)
            for item in waiting:
                clock, seq = frame[0][1], frame[0][5]
                if item.start <= clock <= item.end:
                    if item.shadow >= len(seq["kinds"]) or seq["kinds"][item.shadow] not in (130, 131):
                        raise ValueError(f"missing ground mark: {item}")
                    b.sc.c.node_matrix(*at, 1., 0, item.shadow, m)
                    item.check(seq["length"] - 1, clock, m[4] * view[0], m[0] * view[0], view[0])
                    unchecked.discard((item, clock))
            for r, q in enumerate(frame):
                s = q[5]
                if s["data"] is not lib.data:
                    continue
                for t, kind in enumerate(s["kinds"]):
                    if t and 128 <= kind <= 131:
                        b.sc.c.node_matrix(*at, 1.0, r, t, m)
                        if kind > 129:
                            y = m[5] * view[0]
                            clear = vertically_clear(y, m[1] * view[0], m[3] * view[0])
                            shadows[q[4], s["bank"], s["index"], t][k] = (
                                q[1], m[4] * view[0], abs(m[0]), view[0], y, clear)
                        elif abs(m[0]) >= SMALL and any(c for _, c in s["cmds"][t]):  # something is mounted there: where 16:9 has it
                            units[k].append((m[4] + push_at(pushed.get((s["bank"], s["index"]), {}).get(t, []), q[1])) * view[0])
        if any(abs(q[1]) > CLOSE for at in shadows.values() for q in at.values()):
            plays.append((key, shadows, units))
    if unchecked:
        raise ValueError(f"missing ground clock: {next(iter(unchecked))}")
    if set(stops) - seen:
        raise ValueError(f"missing boundary poses: {set(stops) - seen}")
    if not plays:
        return add_waits(add_stops([], stops), extra)
    target = script("TWP", n) if finished is None else finished.file(n, own=True)
    returns = [r for r in reviews(EDITION, n) if r.matches(d, target[0])]
    above, new = {}, b.library(*target)
    for key, _, _ in plays:
        for k, (_, frame, view) in enumerate(b.play(new, key)):
            b.look(view)
            count = b.sc.c.all_apart(*instances(frame), buf.ctypes.data, len(buf))
            added = b.sc.c.shot_corners(*instances(frame), 1.0, corners.ctypes.data, len(corners))
            added = {(int(i), int(t)) for i, t, own in corners[:added, 8:] if not own}  # by the bake: nothing with a shadow
            above[key, k] = [((*frame[int(i)][4], frame[int(i)][5]["index"], int(t)), a, b)
                             for i, t, inner, outer, a, b, top, low in buf[:count].tolist()
                             if b - a < 500 and inner + outer and low - top < TALL and (i, t) not in added]
    b.look()
    asked, held = defaultdict(dict), defaultdict(set)
    brief = brief_exits().get(n, {})
    for key, shadows, units in plays:
        for (_, *where), at in shadows.items():
            where, ks = tuple(where), np.array(sorted(at))
            t, x, size, zoom, y, clear = (np.array([at[k][i] for k in ks]) for i in range(6))
            side = np.where(np.abs(x) > EDGE, np.sign(x), 0)
            cuts = np.flatnonzero((np.diff(ks) > 1) | (np.diff(side) != 0)) + 1
            for part in np.split(np.arange(len(ks)), cuts):
                if brief and side[part[0]]:
                    exit_x = stopped_exit(brief, where, t[part], x[part], y[part], size[part], zoom[part],
                                          [units[ks[i]] for i in part])
                    if exit_x:
                        asked[where].update(exit_x)
                        continue
                rest = part[rests(x[part]) & (size[part] >= SMALL)] if side[part[0]] else []
                alone = [i for i, no in zip(rest, covered(x[rest], [above[key, ks[i]] for i in rest],
                                                          [units[ks[i]] for i in rest])) if not no] if len(rest) else []
                past = [i for i in alone if abs(x[i]) >= CLOSE]  # the rest of them drifts in, or out
                near = min(np.abs(x[past]), default=0)
                if len(past) < LEAST or len(alone) < .7 * len(rest) or len(past) < .7 * len(alone):
                    held[where] |= set(t[part].tolist())
                    continue
                if handled(extra, where, t[past]) or any(
                        r.hidden(extra, where, t[past]) for r in returns):
                    continue
                # A diagonal camera move can bring the shadow closer
                # horizontally only after it has left vertically. Keep
                # scanning all holds with a centre inside the wide view.
                if near > HALF169 + 2 and clear[past].all() and all(
                        clear[i] or abs(x[i]) - 128 * size[i] * zoom[i] > HALF169 + 2
                        and abs(x[i]) + 128 * size[i] * zoom[i] < 2046 for i in part):
                    continue
                if covered_motion(motions.get(where[:2], ()), where[2],
                                  [(t[i], x[i], zoom[i]) for i in past]):
                    continue
                if reviewed_ground_exit(EDITION, n, key, where, t[past], t[part], d, target[0]):
                    continue
                far = min((OUT - EDGE) / (near - EDGE), FAR) - 1
                proposed = {int(t[i]): free_shadow_push(x[i], size[i], zoom[i], far) for i in part}
                for clock, push in follow(departures().get((n, *where)), proposed).items():
                    if abs(push) > abs(asked[where].get(clock, 0)):
                        asked[where][clock] = push
    rows = []
    for where, at in sorted(asked.items()):
        both = held[where] & at.keys()
        if len(both) > 2:
            print(f"TWP {n} {where}: it is not alone, or in sight, elsewhere on {len(both)} of {len(at)} clocks")
            continue
        # Moving a mounted actor may expose a new unoccupied mark. An
        # explicitly paired move already carries that mark through the
        # exit, so use its exact timing in the reviewed interval.
        for item in stops:
            if item.actor and item.shadow and where == (2, item.sequence, item.shadow):
                for a, z, _, _ in item.legs():
                    for t in range(a, z + 1):
                        at.pop(t, None)
        got = lines({t: np.array([p, 0.]) for t, p in at.items()})
        rows += [("TWP", n, where[0], where[1], where[2], first, last, x0, x1) for first, last, x0, _, x1, _ in got]
    return add_waits(add_stops(rows, stops), extra)


@lru_cache(maxsize=1)
def moving():
    return moving_shadows()


@lru_cache(maxsize=1)
def mounted():
    return unit_pushes()


def unit_key(sequences):
    """Content only. A defaultdict's repr includes the address of its
    factory function, which is different in every Python interpreter."""
    return tuple((bank, j, track, tuple(legs))
                 for (bank, j), tracks in sorted(sequences.items())
                 for track, legs in sorted(tracks.items()))


@lru_cache(maxsize=1)
def common_key():
    return b"".join(sha256(archive("TRICMN").read(k)).digest() for k in range(ARCHIVES["TRICMN"]))


def looked(n, code, past):
    """The answer for one file of a finished disc, with what identifies its bytes."""
    linked = sorted((k, v) for k, v in departures().items() if k[0] == n)
    units = unit_key(mounted().get(("TWP", n), {}))
    brief = sorted(brief_exits().get(n, {}).items())
    stops = reviewed(EDITION).get(n, ())
    motion = sorted(moving().get(("TWP", n), {}).items())
    key = sha256(repr((code, n, linked, brief, units, stops, waits(EDITION).get(n, ()), motion)).encode())
    for data in (archive("TWP").read(n), finished.read(n)):
        key.update(sha256(data).digest())
    key.update(common_key())
    if reviews(EDITION, n):
        key.update(repr(reviews(EDITION, n)).encode())
    key = key.hexdigest()
    return n, key, past[key] if key in past else one(n)


def begin(folder, disc=None):
    global baker, finished
    reviewed.cache_clear()
    waits.cache_clear()
    common_key.cache_clear()
    mounted.cache_clear()
    moving.cache_clear()
    departures.cache_clear()
    brief_exits.cache_clear()
    native(folder)
    baker, finished = Parked(folder), disc and Archive("TWP", disc)


def differs(rows, only=None):
    """Prints the shadows for which the table has something else than `rows`, and says whether there are any."""
    with shadow_table(EDITION).open() as f:
        table = defaultdict(set)
        for r in csv.DictReader(f):
            if only is not None and int(r["file"]) not in only:
                continue
            table[r["archive"], *(int(r[k]) for k in FIELDS[1:5])].add(tuple(int(r[k]) for k in FIELDS[5:]))
    now = defaultdict(set)
    for r in rows:
        now[tuple(r[:5])].add(tuple(r[5:]))
    wrong = [k for k in sorted(now.keys() | table.keys()) if now[k] != table[k]]
    for k in wrong:
        print("shadow", *k, "waits in sight" if not table[k] else "is pushed, and need not be" if not now[k] else "has to go otherwise")
    print(len(now), "shadows,", len(wrong), "not as the table has them")
    return bool(wrong)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--only", type=int, nargs="+")
    p.add_argument("--write", action="store_true")
    p.add_argument("--check", type=Path, metavar="ISO")
    p.add_argument("--seen", type=Path, metavar="FILE")
    p.add_argument("--workers", type=int, default=8)
    args = p.parse_args()
    jobs = args.only or [n for n in range(ARCHIVES["TWP"]) if EDITION == "sp" or sp_numbers()["TWP", n][1] == "other"]
    rows = []
    with TemporaryDirectory() as tmp:
        for name in ("wide_parked", "wide_bake", "wide_keys"):
            compiled(tmp, name)
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), begin, (tmp, args.check)) as pool:
            if args.check:
                code = program(("wide_parked", "wide_bake", "wide_keys"))
                past = json.loads(args.seen.read_text()) if args.seen and args.seen.exists() else {}
                past = {e: q for e, q in past.items() if q["program"] == code or e != EDITION}
                kept = past.get(EDITION, {"found": {}})["found"]
                for job in [pool.submit(looked, n, code, kept) for n in jobs]:
                    _, key, got = job.result()
                    rows += got
                    kept[key] = got
                if args.seen:
                    args.seen.parent.mkdir(parents=True, exist_ok=True)
                    args.seen.write_text(json.dumps(past | {EDITION: {"program": code, "found": kept}}))
            else:
                for got in pool.map(one, jobs):
                    rows += got
    if args.check:
        return differs(rows, set(args.only) if args.only else None)
    print(len({r[1] for r in rows}), "files,", len({r[:5] for r in rows}), "shadows,", len(rows), "rows")
    if args.write:
        if args.only:  # the others' stay
            with shadow_table(EDITION).open(newline="") as f:
                rows += [(r[0], *map(int, r[1:])) for r in list(csv.reader(f))[1:] if int(r[1]) not in args.only]
        with shadow_table(EDITION).open("w", newline="") as f:
            csv.writer(f, lineterminator="\n").writerows([FIELDS, *sorted(rows)])
    elif args.only:
        print(*sorted(rows), sep="\n")


if __name__ == "__main__":
    sys.exit(main())
