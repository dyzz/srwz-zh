"""Supplement a camera sweep with ground-capable terrain and result paths.

A visible camera is not proof that its shadow ran. Keep each (group, camera)
pair until it has actually been visited. In a TWP the group distinguishes
the terrain and, for the ending, the hit result. Record *submitted* tracks
separately. Missing submissions are controls, never proof of a visual fix.

Run with --primary DIR --scenes DIR and the standard baked_review arguments
including --ground. Use a third, separate --out. Default to the two grounded
sides (m0). --all-terrains requests every selectable pair with a shadow.
TRI and common-script sequences are handled by baked_paths --tri-terrain.
"""
import argparse
from collections import Counter, defaultdict
from copy import copy
import gzip
import json
from pathlib import Path
import struct
import sys
import time

from baked_paths import Follow, execute, fewest, scene_paths
from baked_review import Review, arguments, check, digest, intact
from script_assets import BAKED, EDITION, resource, tracks


def shadow_tracks(data, block):
    """Track offsets are local to one verified weapon version."""
    out = {}
    for camera, (start, stop) in enumerate(zip(block.table, block.table[1:])):
        tags = {p for i, p, _ in tracks(data, start, stop) if i > 0 and data[p + 1] == 130}
        if tags:
            out[camera] = tags
    return out


def requirements(block, choices, shadow, terrains=(0,)):
    """Only enabled outcomes. A head shared by several results can be visited once."""
    check(set(terrains) <= set(range(4)) and terrains, "terrain range")
    out = {}
    for opt, offsets in choices.items():
        if opt.scene not in terrains:
            continue
        requests = set()
        for group in (5 * opt.scene, 5 * opt.scene + opt.result):
            a, b = block.groups[group:group + 2]
            for camera, _ in block.items[a:b]:
                check(block.table[camera] in offsets, "group and camera table disagree")
                if camera in shadow:
                    requests.add((group, camera))
        if requests:
            out[opt] = requests
    return out


def supplemental(options, seen, costs):
    """Each terrain has its own groups. Keep the exact set cover small."""
    chosen = []
    for terrain in range(4):
        partial = {opt: pairs for opt, pairs in options.items() if opt.scene == terrain}
        chosen.extend(fewest(partial, seen, costs))
    return chosen


def observed(folder, row, shadow):
    """Recompute the visited pairs from the raw execution, not the request."""
    check(row.get("end") == 1 and row["inputs"].get("ground") and intact(folder, row),
          "need a finished ground pass with intact artifacts")
    clocks = {}
    with gzip.open(folder / "roots.csv.gz") as stream:
        for line in stream:
            f, group, camera, *_ = map(int, line.split(b",")[:3])
            check(f not in clocks, "duplicate root field")
            clocks[f] = (group, camera)
    reached = set(clocks.values())
    check(reached == set(map(tuple, row["groups"])), "group trace mismatch")
    submitted = Counter()
    total = 0
    with gzip.open(folder / "ground.csv.gz") as stream:
        for line in stream:
            total += 1
            f, tag, kind = map(int, line.split(b",")[:3])
            pair = clocks.get(f)
            if pair and kind == 130 and tag in shadow.get(pair[1], ()):
                submitted[(*pair, tag)] += 1
    check(total == row["ground"], "incomplete ground trace")
    return reached, submitted


def review(data, block, terrains, history, replay):
    """history maps a name to its (folder, receipt) after independent validation.
    A failed or redirected probe is never retried as if it had succeeded.
    """
    shadow = shadow_tracks(data, block)
    choices, _ = scene_paths(data, block)
    options = requirements(block, choices, shadow, terrains)
    goal = set().union(*options.values())
    costs = {pair: struct.unpack_from("<H", data, block.table[pair[1]] + 2)[0] for pair in goal}
    seen = set()
    counts = Counter()
    origins = {}
    tried = set()
    runs = []

    def add(label, folder, row):
        check(label not in origins, "duplicate ground path")
        pairs, draws = observed(folder, row, shadow)
        seen.update(pairs & goal)
        counts.update({item: v for item, v in draws.items() if item[:2] in goal})
        origins[label] = dict(receipt=digest((folder / "receipt.json").read_bytes()),
                              reached=sorted(pairs & goal))

    for label, (folder, row) in history.items():
        add(label, folder, row)
    prior = sorted(seen)
    while goal - seen:
        plan = supplemental({k: pairs for k, pairs in options.items() if k not in tried}, seen, costs)
        if not plan:
            break
        for opt in plan:
            if options[opt] <= seen:
                continue
            tried.add(opt)
            folder, row = replay(opt)
            label = "added/" + opt.key
            add(label, folder, row)
            runs.append(dict(key=opt.key, groups=row["groups"], calls=row["calls"],
                             requested=sorted(options[opt]), observed=origins[label]["reached"]))
    absent = sorted([g, j, tag] for g, j in seen for tag in shadow[j] if not counts[g, j, tag])
    return dict(required=sorted(goal), prior=prior, reached=sorted(seen), missing=sorted(goal - seen),
                runs=runs, receipts=origins, submitted=[[*k, v] for k, v in sorted(counts.items())],
                unsubmitted=absent)


class Ground(Follow):
    def one(self, n):
        start = time.monotonic()
        path, main = self.primary(n)
        data = self.ref.member(n)
        check(main["weapon"] == digest(data), "weapon mismatch")
        block = next((resource(data, a, b) for bank, a, b in self.arc.resources(n, data) if bank == 2), None)
        check(block is not None, "pass only ordinary TWP weapons here")
        report = json.loads((self.opts.scenes / "reports" / f"{n}.json").read_bytes())
        check(report["weapon"] == main["weapon"] and report["primary"] == main["inputs"]
              and not report["triple"] and report["edition"] == EDITION and report["n"] == n, "scene input")
        history = {"main": (path, main)}
        choices, _ = scene_paths(data, block)
        ids = {choice.key: choice for choice in choices}
        for item in report["runs"]:
            name = item["path"]
            folder = (self.opts.scenes / name).resolve()
            check(folder.is_relative_to(self.opts.scenes) and folder.name == str(n), "invalid scene directory")
            opt = ids[folder.parent.name]
            row = json.loads((folder / "receipt.json").read_bytes())
            runner = copy(self.ref)
            runner.args = copy(runner.args)
            runner.args.scene, runner.args.branch = opt.scene, opt.result
            ctx = runner.context(n)[0]
            keys = ("bootstrap", "sim", "media", "voices", "tool", "format", "delay", "seed", "load_delays")
            check(row["n"] == n and row["edition"] == EDITION and row["weapon"] == main["weapon"]
                  and row["inputs"]["context"] == digest(ctx) == item["context"]
                  and (folder / "call.ctx").read_bytes() == ctx
                  and all(row["inputs"].get(k) == main["inputs"].get(k) for k in keys), "scene context")
            check(name not in history, "duplicate scene")
            history[name] = folder, row
        terrains = range(4) if self.opts.all_terrains else (0,)
        detail = review(data, block, terrains, history, lambda choice: self.probe(n, choice))
        report = dict(n=n, edition=EDITION, weapon=main["weapon"], terrains=list(terrains), **detail)
        out = self.ref.args.out / "reports"
        out.mkdir(exist_ok=True, parents=True)
        tmp = out / f"{n}.tmp"
        tmp.write_text(json.dumps(report, separators=(",", ":")) + "\n")
        tmp.replace(out / f"{n}.json")
        return n, len(report["runs"]), report["missing"], round(time.monotonic() - start, 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__, add_help=False)
    for key in ("primary", "scenes"):
        parser.add_argument("--" + key, type=lambda f: Path(f).resolve(), required=True)
    parser.add_argument("--all-terrains", action="store_true")
    if "-h" in sys.argv or "--help" in sys.argv:
        parser.print_help()
        arguments()
    opts, rest = parser.parse_known_args()
    sys.argv[1:] = rest
    args = arguments()
    check(not BAKED and args.ground and not args.slots and args.rng is args.scene is args.branch is None,
          "choose a baked disc, plain inputs, --ground and separate output")
    check(len({opts.scenes, opts.primary, args.out.resolve()}) == 3, "keep all three output trees separate")
    execute(Ground(opts, Review(args)), args)


if __name__ == "__main__":
    main()
