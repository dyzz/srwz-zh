"""Do the 16:9 pieces of one attacker cover the others in a triple attack of
different weapons?

check_wide_picture.py plays each weapon for triple attacks in each of the
three places, alone or beside itself. Here three different ones play at once,
as a mixed squad does, with their own units: every such weapon is once in each
place, each time with other partners (STEPS through the list). A frame counts
when at least two of them have pictures in it. The finished disc and the
source disc are played side by side:

- inside: within 4:3 and above the text box both show the same. What differs
  there beside itself as well (a seam that was painted, a shade) is no matter
  of the mix: the same weapon is played in all three places for that.
- line: no upright cut lies on a 4:3 line, RUN rows long, that the source disc
  (just inside) and the three alone do not have.

The renderer's nodes need no run of their own: the stage counts once and each
place its own, so a mix takes the mean of what its three weapons take as three
of a kind, never more than wide_nodes.py allows each of those.

    SRWZ_DISC=DISC [SRWZ_EDITION=original] check_wide_mixed.py --base SOURCE
        [--workers 2] [--only TWP...] [--every 30] [--csv FILE] [--pictures DIR]
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from replay_wide import Battle, Lineup, Replay
from script_assets import ARCHIVES, EDITION, JP
from wide_player import TRIPLE, media, shot

TOPS = 0, 1, 8            # of each stage; in the others the same pictures have another camera
STEPS = 37, 101          # from one partner to the next in the list of weapons
WIDTH, HEIGHT = 853, 240  # of a render: a dot a column, every other row
LOW = 197                # the row of the text box
TOLD, AREA = 40, 300     # of 255; dots that differ
RUN, CUT = 14, 48        # rows; of 255
PARTS = 6                # of the list, each a process of its own pair of players
WORST = 4                # frames of a team that are held against its three alone


def weapons():
    """The TWP of triple attacks: those with pictures and no camera."""
    for n in range(ARCHIVES["TWP"]):
        banks = {k for k, _, _ in media("TWP", n)[1] or ()}
        if 3 in banks and 2 not in banks:
            yield n


def teams(some):
    return [tuple(some[(i + d) % len(some)] for d in (0, *STEPS)) for i in range(len(some))]


def slots(frame):
    """Which attackers have pictures of their weapon in it."""
    return {q[5]["bank"] // 16 for q in frame if q[5]["bank"] < TRIPLE and 2 <= q[5]["bank"] % 16 <= 6}


def draw(player, frame):
    return np.clip(shot(player.sc, frame, 1, width=WIDTH, height=HEIGHT), 0, 255)[:LOW]


def frames(player, team, every, only=None):
    """{(stage, top, clock): picture}. only: these keys."""
    units = tuple(max(w, key=w.get) if (w := player.cast.owners.get(n)) else None for n in team)
    lib = player.load(Lineup(team, units, (None,) * 3))
    out = {}
    for stage in range(len(player.stages)):
        for top in TOPS:
            if only is not None and not any(key[:2] == (stage, top) for key in only):
                continue
            for clock, frame in Battle(lib).play(lib.seq(TRIPLE + stage, top)):
                key = stage, top, clock
                if clock % every or key in out or len(slots(frame)) < 2 or only is not None and key not in only:
                    continue
                out[key] = draw(player, frame)
    return out


def differs(a, b):
    """Dots within 4:3 that are not the same."""
    left = (WIDTH - 640) // 2
    return np.abs(a[:, left + 2:-left - 2] - b[:, left + 2:-left - 2]).max(2) > TOLD


def cuts(picture):
    """(rows, rows) with an upright edge on the left and on the right 4:3 line."""
    left = (WIDTH - 640) / 2
    out = []
    for x in (left, WIDTH - left):
        x = round(x)
        strip = picture[:, x - 8:x + 8]
        step = np.abs(np.diff(strip, axis=1)).max(2)
        here = step[:, 6:9].max(1)
        out.append((here > CUT) & (here > 2 * np.delete(step, (6, 7, 8), 1).max(1) + 8))
    return out


def longest(rows):
    best = now = 0
    for on in rows:
        now = now + 1 if on else 0
        best = max(best, now)
    return best


def play(job):
    """[(team, kind, size, stage, top, clock)] of a few teams."""
    some, base, every, pictures = job
    out = []
    with TemporaryDirectory() as one, TemporaryDirectory() as two:
        finished, source = Replay(one), Replay(two, base)
        for team in some:
            new, old = frames(finished, team, every), frames(source, team, every)
            first = {}
            for key, a in new.items():
                b = old.get(key)
                if b is None:
                    out.append((team, "clock", 0, *key))
                    continue
                inside = differs(a, b)
                if inside.sum() >= AREA:
                    first.setdefault("inside", []).append((int(inside.sum()), key))
                for side, rows in zip(("left", "right"), cuts(a)):
                    if longest(rows) >= RUN:
                        first.setdefault(side, []).append((longest(rows), key))
            if not first:
                continue
            first = {kind: sorted(found, reverse=True)[:WORST] for kind, found in first.items()}
            keys = {key for found in first.values() for _, key in found}
            alone = [[frames(p, (n,) * 3, every, keys) for p in (finished, source)] for n in team]
            for kind, found in first.items():
                kept = []
                for size, key in found:
                    if kind == "inside":
                        own = sum(int(differs(x[key], y[key]).sum()) for x, y in alone if key in x and key in y)
                        if size > 1.5 * own + AREA / 2:
                            kept.append((size, key))
                    else:
                        side = kind == "right"
                        if size > 1.5 * max((longest(cuts(x[key])[side]) for x, _ in alone if key in x), default=0):
                            kept.append((size, key))
                if kept:
                    size, key = max(kept)
                    out.append((team, kind, size, *key))
                    if pictures:
                        both = np.concatenate([new[key], old[key]], 0).repeat(2, 0).astype("u1")
                        Image.fromarray(both).save(pictures / f"{EDITION}-{'-'.join(map(str, team))}-{kind}-{'.'.join(map(str, key))}.png")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--base", type=Path, default=JP)
    p.add_argument("--workers", type=int, choices=range(1, 9), default=2)
    p.add_argument("--only", type=int, nargs="+", help="teams with one of these")
    p.add_argument("--every", type=int, default=30)
    p.add_argument("--csv", type=Path)
    p.add_argument("--pictures", type=Path)
    args = p.parse_args()
    if args.pictures:
        args.pictures.mkdir(parents=True, exist_ok=True)
    some = list(weapons())
    squads = [t for t in teams(some) if not args.only or set(t) & set(args.only)]
    parts = [(squads[i::PARTS], args.base, args.every, args.pictures) for i in range(PARTS) if squads[i::PARTS]]
    with ProcessPoolExecutor(args.workers) as pool:
        found = sorted(q for got in pool.map(play, parts) for q in got)
    for q in found:
        print(EDITION, "TWP", *q[0], q[1], q[2], "stage {} top {} clock {}".format(*q[3:]), flush=True)
    if args.csv:
        with args.csv.open("w") as f:
            csv.writer(f, lineterminator="\n").writerows(
                [("first", "second", "third", "kind", "size", "stage", "top", "clock"), *((*q[0], *q[1:]) for q in found)])
    print(EDITION, len(some), "weapons,", len(squads), "mixed teams,", len({q[0] for q in found}), "with findings")
    raise SystemExit(int(bool(found)))


if __name__ == "__main__":
    main()
