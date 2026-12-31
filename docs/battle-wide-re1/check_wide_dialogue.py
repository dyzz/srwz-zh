"""Check vertical cuts on a moving drawing while the parent waits for speech.

    SRWZ_DISC=... python3 check_wide_dialogue.py [--only 680 689]

tick_child.c, case 133 updates the dialogue without advancing the
camera. The number of fields depends on the voice and the player. For
independent drawings check an entire period, including the poses a
straight walk through the camera misses. Multi-part effects can also
be checked against the actual child clocks in offline execution traces.
"""

import argparse
from collections import defaultdict
import gzip
from hashlib import sha256
from itertools import chain, groupby
import json
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import multiprocessing
import sys
from tempfile import TemporaryDirectory

import numpy as np

from check_wide_picture import ALL, BREAK, LEAST, Checker, judge
from script_assets import ARCHIVES, BAKED, DISC, EDITION, JP
from wide_holds import held_frames
from wide_player import Node, Timeline, archive, instances, tops
from wide_tracks import compiled, native


class DialogueTimeline(Timeline):
    """Play a camera at the child clocks recorded by the offline runner."""

    def command(self, node, t, q, path, depth):
        # build_children.c copies tag 5 from the parent. Unlike commands
        # 0 and 1, attach_other_part for command 2 keeps this bank even
        # when the command's own bank byte is zero (TWP 303).
        if depth and q[0] == 2 and node.seq["bank"] in (3, 4, 5, 6):
            node.wait.setdefault(("bank", t), node.seq["bank"])
        super().command(node, t, q, path, depth)

    def scheduled(self, top, samples):
        """Advance children, not the camera, when only a child's clock
        changes. Do not execute the start-part command again at a wait.
        Keep one update for a repeated field with the same clock vector.
        """
        root = Node(top)
        previous = None
        for sample in samples:
            if sample == previous:
                continue
            clock = sample[0][-1]
            if previous is not None and clock < root.time:
                root = Node(top)
                previous = None
            if previous is None or root.time != clock:
                frame = []
                root.time = clock
                self.tick(root, frame, -1 if top["cam"] else -2, 0, (), 0)
            else:
                frame = [(top["handle"], clock, -1 if top["cam"] else -2, 0, (), top)]
                for track in top["live"]:
                    if track in root.child and self.tick_part(root.child[track], frame, 0, track, 0) == 2:
                        del root.child[track]
            previous = sample
            yield clock, frame, sample


def trace(path, n):
    """Select repeated cameras with at least three distinct local clocks
    across fields, not three concurrent instances in one field.
    """
    receipt = json.loads((path / "receipt.json").read_bytes())
    data = (path / "routes.csv.gz").read_bytes()
    if (receipt["n"] != n or receipt["edition"] != EDITION or
            sha256(data).hexdigest() != receipt["artifacts"]["routes.csv.gz"]):
        raise ValueError(f"wrong trace for {EDITION} weapon {n} in {path}")
    schedule, times = defaultdict(list), defaultdict(dict)
    rows = gzip.decompress(data).splitlines()
    if not rows or len(rows) != receipt["calls"]:
        raise ValueError(f"short trace in {path}")
    for field, group in groupby(rows, key=lambda row: row.partition(b",")[0]):
        active = None
        for line in group:
            row = line.split(b",")
            if len(row) != 11 or int(row[1]) != n:
                raise ValueError(f"wrong dispatch in {path}")
            bank, seq, length, tick = (int(row[i]) for i in (5, 8, 9, 4))
            if bank == 2:
                active = seq, tick
                schedule[seq].append([])
            elif active is not None and bank in (3, 4, 5, 6):
                times[active, bank, seq][tick] = int(field)
            if active is not None:
                schedule[active[0]][-1].append((bank, seq, length, tick))
    held = {at for (at, bank, seq), ticks in times.items()
            if len(ticks) >= 3 and max(ticks.values()) - min(ticks.values()) >= 4}
    return receipt["weapon"], schedule, held



def pauses(seq):
    """Camera clocks at which a type-133 cue can hold the sequence."""
    return {clock for kind, keys in zip(seq["kinds"], seq["cmds"]) if kind == 133
            for clock, commands in keys for q in commands
            if len(q) >= 3 and q[0] == 9 and q[2] & 128}


def independent(frame):
    # Keep a single unambiguous child. Others may transform, hide or
    # light each other. Their clocks cannot be varied in isolation.
    if len(frame) == 2:
        seq = frame[1][-1]
        if frame[1][2] == 0 and not seq["live"] and seq["length"] > 1:
            return seq["bank"], seq["index"]


class Dialogue(Checker):
    def __init__(self, folder):
        super().__init__(folder)
        self.buf = np.zeros(1024, BREAK)

    def edges(self, frame):
        """Tall breaks in the wings, after composition."""
        count = self.c.check_frame(*instances(frame), ALL, LEAST, self.buf.ctypes.data, len(self.buf))
        if count >= len(self.buf):
            raise OverflowError("short buffer for dialogue edges")
        r = self.buf[:count]
        use = judge(r) & (r["up"] == 1) & (r["oblique"] >= 0) & (r["side"] < 4) & (np.abs(r["x"]) >= 320)
        for item in r[use]:
            size = int(item["steps"] + item["ridges"])
            if size >= 60:
                yield int(item["handle"]), int(item["track"]), int(item["right"]), round(item["x"]), size

    def period(self, frame, child):
        """{(track, margin): {local clock: (x, height)}} for one live child."""
        seen = defaultdict(dict)
        for pose in chain((frame,), held_frames(frame, child)):
            for handle, track, right, x, size in self.edges(pose):
                if pose[1][0] == handle:
                    seen[track, right][pose[1][1]] = x, size
        return seen

    def measured(self, n, path):
        """Compare whole nested poses with the dispatch trace. A clock
        mismatch is a coverage gap, never a clean picture. Return a
        separate list of observed edges for review, including panel seams.
        """
        digest, schedule, held = trace(path, n)
        if not held:
            return 0, 0, []
        twp = archive("TWP")
        data = twp.read(n)
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"weapon {n} differs from {path}")
        self.start("TWP")
        self.c.check_start()
        lib = self.library(data, list(twp.resources(n, data)))
        expected, matched = set(), set()
        edges = defaultdict(set)
        for camera in sorted({key[0] for key in held}):
            scene = lib.seq(2, camera)
            for clock, frame, sample in DialogueTimeline(lib).scheduled(scene, schedule[camera]):
                if (camera, clock) not in held:
                    continue
                key = tuple(sample)
                expected.add(key)
                replay = tuple((s["bank"], s["index"], s["length"], t)
                               for handle, t, *_, s in frame if s["data"] is lib.data)
                if key != replay or key in matched:
                    continue
                matched.add(key)
                parts = {seq["handle"]: (seq["bank"], seq["index"]) for *_, seq in frame}
                for handle, track, right, x, size in self.edges(frame):
                    if handle in parts:
                        edges[n, camera, clock, *parts[handle], track, right].add((key, x, size))
        if expected != matched:
            raise ValueError(f"{path}: {len(expected - matched)} of {len(expected)} held poses unmatched")
        return len(held), len(matched), [
            (*key, len(hits), min(row[1] for row in hits), max(row[2] for row in hits))
            for key, hits in edges.items()]

    def check(self, n, data=None):
        twp = archive("TWP")
        if data is None:
            data = twp.read(n)
        blocks = list(twp.resources(n, data))
        if not blocks:
            return 0, 0, []
        self.start("TWP")
        self.c.check_start()
        lib = self.library(data, blocks)
        result = []
        groups = poses = 0
        for key in tops(lib):
            scene = lib.seq(*key)
            todo = pauses(scene)
            if not todo:
                continue
            for clock, frame in DialogueTimeline(lib).play(scene):
                if clock not in todo:
                    continue
                todo.remove(clock)
                child = independent(frame)
                if child:
                    length = frame[1][-1]["length"]
                    groups += 1
                    poses += length
                    for (track, right), samples in self.period(frame, child).items():
                        xs, sizes = zip(*samples.values())
                        if len(samples) >= 2 and max(xs) - min(xs) <= 16:
                            result.append((n, *key, clock, *child, track, "right" if right else "left",
                                           min(xs), max(sizes), len(samples), length))
                if not todo:
                    break
        return groups, poses, result


def begin(folder):
    global checker
    native(folder)
    checker = Dialogue(folder)


def work(job):
    n, root = job
    return checker.measured(n, root / str(n)) if root else checker.check(n)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="+", type=int)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=2)
    parser.add_argument("--traces", type=Path, help="baked_review main or team folder. "
                        "Check dispatch coverage and list tall edges for manual review.")
    args = parser.parse_args()
    if DISC == JP and not BAKED:
        parser.error("set SRWZ_DISC or SRWZ_BAKED")
    files = sorted(set(args.only)) if args.only else range(ARCHIVES["TWP"])
    if args.traces and not args.only:
        files = sorted(int(p.name) for p in args.traces.iterdir() if p.is_dir() and p.name.isdecimal())
        if not files:
            parser.error("no traces to check")
    groups = poses = errors = 0
    with TemporaryDirectory() as folder:
        for name in ("wide_check", "wide_keys"):
            compiled(folder, name)
        with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn"), begin, (folder,)) as pool:
            jobs = ((n, args.traces) for n in files)
            for count, ticks, findings in pool.map(work, jobs, chunksize=8):
                groups += count
                poses += ticks
                for row in findings:
                    print("dialogue", *row)
                    errors += 1
    if args.traces:
        print(f"{EDITION} {len(files)} weapons, {groups} waits, {poses} matched poses, {errors} edges for review")
        return False  # the scheduled view includes deliberate panel seams
    print(f"{EDITION} {len(files)} weapons, {groups} single drawings, {poses} poses, {errors} to review")
    return bool(errors)


if __name__ == "__main__":
    sys.exit(main())
