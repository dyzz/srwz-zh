"""Do the two scripts of a split turn fit into the renderer's nodes together?

    [SRWZ_EDITION=original|best] SRWZ_BAKED=DIR[:DIR] check_split_turns.py [--workers 8] [--all]

In a split turn two members of a squad fire at once, each its own script at its
own target. The second starts DELAY frames after the first, but has the nodes
of its first frame from the start; the one that ends first keeps those of its
last. wide_nodes.py counts one script, this adds up two, frame by frame: for
every two units that a stage of the edition puts into one squad
(DATA/STAGE.BIN), with all their weapons.

Listed: the pairs with too many nodes where the disc's own scripts have not;
with --all also those that are too many on the disc. Exit code 1 if there is
one of the first. Not looked at: the squads that a player makes.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import permutations
import multiprocessing
import struct
import sys
from tempfile import TemporaryDirectory

import numpy as np

import scan_wide_units as scan
from script_assets import BAKED, EDITION, JP, ROOT
from wide_nodes import NODES, TARGETS, tracks
from wide_player import TRIPLE, archive
from wide_tracks import compiled, native

sys.path.insert(0, str(ROOT / "tools"))
from srwz import stage_events  # noqa: E402
from srwz.codec import decode_production  # noqa: E402
from srwz.iso9660 import member_map, scan_iso9660  # noqa: E402

DELAY = 30
ROOM = 0x116000     # a larger script is not loaded beside another
# Where the edition loads a stage, and how far the slots of its deployment tables lie from the original's.
STAGE_AT, SLOTS_ON = {"original": (stage_events.BASE, 0), "best": (0x756EF0, 0x800), "sp": (0x8045F0, 0x88F00)}[EDITION]
SLOTS = [f"DEPLOYMENT_{k}_SLOT" for k in ("GROUP", "RECORD", "SQUAD", "COUNT")] + ["GLOBAL_STORE_START", "GLOBAL_STORE_END"]


def read(name):
    """From the Japanese disc: the Chinese one has the same squads."""
    with JP.open("rb") as f:
        member = member_map(scan_iso9660(JP))[name]
        f.seek(member.extent_lba * 2048)
        return f.read(member.size)


def stages():
    """The stages, decoded. Their offsets are the longest table in HB.BIN that starts at 0 and ends with the size."""
    blob, table = read("DATA/STAGE.BIN"), np.frombuffer(read("HEDBDY/HB.BIN"), "<u4")
    best = ()
    for end in np.flatnonzero(table == len(blob)):
        at = end
        while at and table[at - 1] < table[at]:
            at -= 1
        if table[at] == 0 and end - at >= len(best):
            best = table[at : end + 1].tolist()
    if not best:
        raise SystemExit("no table of the stages in HB.BIN")
    for a, b in zip(best, best[1:]):
        yield decode_production(blob[a:b]).output


def deployed(data):
    """The squads of the stage's deployment tables, which its entry function installs."""
    for at in range(0, min(len(data), 0x40000), 4):
        if data[at + 2 : at + 4] != b"\xbd\x27":  # addiu sp, sp
            continue
        try:
            slots = stage_events.installed_globals(data, at)
        except (ValueError, struct.error):
            continue
        if stage_events.DEPLOYMENT_GROUP_SLOT in slots:
            for group in stage_events.deployment_placements(data, slots):
                squads = defaultdict(list)
                for m in group:
                    squads[m["squad"]].append(m["unit"])
                yield from squads.values()
            return


def recorded(data):
    """Those of its records of three pilots and three units, of two kinds: with 0, -1 behind them, or with the
    address of a name and three words, the last 0."""
    h = np.frombuffer(data[: len(data) // 2 * 2], "<u2")
    w = np.frombuffer(data[: len(data) // 4 * 4], "<u4")
    name, a, b, c = w[:-3], w[1:-2], w[2:-1], w[3:]
    found = np.r_[np.flatnonzero((h[:-2] == 0) & (h[1:-1] == 0xFFFF) & (h[2:] == 0xFFFF)),
                  2 * np.flatnonzero((name > STAGE_AT) & (name < STAGE_AT + len(data)) & (c == 0)
                                     & ((a == 0xFF) & (b == 0) | (a >> 16 == 0xFF) & (b == 0xFFFFFFFF)))]
    for at in found[found >= 6]:
        pilots, units = ([v for v in h[k : k + 3].tolist() if v != 0xFFFF] for k in (at - 6, at - 3))
        if len(pilots) == len(units) and all(0 < v < 1100 for v in pilots) and all(0 < v < 853 for v in units):
            yield units


def squads():
    stage_events.BASE = STAGE_AT
    for slot in SLOTS:
        setattr(stage_events, slot, getattr(stage_events, slot) + SLOTS_ON)
    return {tuple(units) for data in stages() for how in (deployed, recorded) for units in how(data) if len(units) > 1}


def pairs():
    """{(TWP, TWP): the first two units found that can fire them at once}"""
    weapons = np.frombuffer(read("BTL/SIWP.BIN"), np.uint8).reshape(-1, 21, 8)
    of = {}
    out = {}
    for units in sorted(squads()):
        for u in units:
            if u not in of:
                of[u] = {int(w[0]) | int(w[1]) << 8 for w in weapons[u] if w.any()} if u < len(weapons) else set()
        for a, b in permutations(units, 2):
            for p in of[a]:
                for q in of[b]:
                    out.setdefault((p, q), (a, b))
    return out


def begin(folder):
    native(folder)
    scan.start(scan.attackers(), folder)


def curves(job):
    """(n, own, {(target, whether it lives): [the nodes of each frame of a sequence]}). None for a triple attack
    and for what is too large: neither is in a split turn. own: the disc's script."""
    n, own = job
    data = archive("TWP").read(n, own)
    if len(archive("TWP").read(n, True)) > ROOM:
        return n, own, None
    out = {}
    for target, *_ in TARGETS:
        for scan.Units.lives in (True, False):
            lib, plays = scan.library(n, target, data), []
            if lib is None:
                return n, own, None
            for key, frames in scan.shots(lib):
                if key[0] >= TRIPLE:
                    return n, own, None
                plays.append(np.array([alone(frame) for _, frame in frames], np.int32))
            out[target, scan.Units.lives] = plays
    return n, own, out


def alone(frame):
    """Its nodes with one target: what hangs on the places of others is not there."""
    top, gone = 0, []
    for *_, owner, track, _, s in frame:
        gone.append(owner >= 0 and (gone[owner] or s["bank"] == 1 and frame[owner][5]["slots"][track] != 0))
        top += 0 if gone[-1] else tracks(s)
    return top


def most(first, second):
    """In one frame of any two sequences. A target of the two stands for a unit that two of can be there; those
    that are always alone are not destroyed twice."""
    top, squad = 0, {t: s for t, _, s in TARGETS}
    for (target, lives), plays in first.items():
        for (other, _), more in second.items():
            if target != other or not (squad[target] or lives):
                continue
            for a in plays:
                for b in more:
                    if a.max() + b.max() > top:
                        n = max(len(a), len(b) + DELAY)
                        top = max(top, int((np.pad(a, (0, n - len(a)), "edge")
                                            + np.pad(b, (DELAY, n - DELAY - len(b)), "edge")).max()))
    return top


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--all", action="store_true")
    args = p.parse_args()
    if not BAKED:
        p.error("what is to be checked? SRWZ_BAKED")
    fired = pairs()
    with TemporaryDirectory() as folder:
        for name in ("wide_bake", "wide_keys"):
            compiled(folder, name)
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), begin, (folder,)) as pool:
            def look(files, own):
                return {n: c for n, _, c in pool.map(curves, [(n, own) for n in sorted(files)]) if c}
            new = look({n for pair in fired for n in pair}, False)
            top = {n: max(int(a.max()) for plays in c.values() for a in plays) for n, c in new.items()}
            over = {(a, b): m for a, b in fired if a in top and b in top and top[a] + top[b] > NODES
                    and (m := most(new[a], new[b])) > NODES}
            old = look({n for pair in over for n in pair}, True)
    worse = 0
    for (a, b), m in sorted(over.items(), key=lambda q: -q[1]):
        disc = most(old[a], old[b])
        worse += disc <= NODES
        if args.all or disc <= NODES:
            print(f"TWP {a} with {b}: {m}, on the disc {disc} (units {' and '.join(map(str, fired[a, b]))})")
    print(f"{len(fired)} pairs, {len(over)} with more than {NODES} nodes, {worse} of them only in 16:9")
    return worse > 0


if __name__ == "__main__":
    sys.exit(main())
