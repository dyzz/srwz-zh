"""Supplement the regular contact sheets with one playback per unseen camera.
Count a shot only when the probe actually reaches the requested cursor.
Choose the minimum set of extra (terrain, outcome) pairs covering those
cameras. Keep any holes in the trace separate from unreachable cameras.
For TRI, use the three TRICMN stages instead. With --tri-terrain, also
exercise their four terrain pairs and verify each actual group and camera. For aliases, execute each
other SIWP entry, then compare complete turn signatures. Different kinds
of run need separate output directories.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import defaultdict
from copy import copy
from dataclasses import dataclass
import gzip
import json
from pathlib import Path
import re
import struct
import sys
import time

from baked_review import Review, arguments, check, digest
from script_assets import Archive, resource, EDITION, BAKED


@dataclass(frozen=True)
class Choice:
    key: str
    scene: int | None = None
    result: int | None = None
    seed: int | None = None
    alias: tuple | None = None


def paths(block):
    """Spans of the attack by terrain and reaction, not including common effects."""
    options = {}
    table = block.table
    group = [block.items[a:b] for a, b in zip(block.groups, block.groups[1:])]
    check(len(group) >= 20, "short group table")
    for scene in range(4):
        for result in range(1, 5):
            head, end = group[scene * 5], group[scene * 5 + result]
            if end:
                options[Choice(f"m{scene}r{result}", scene, result)] = {
                    table[seq] for seq, repeat in head + end}
    return options


def scene_paths(data, block):
    """Which entries in the group table can actually be selected?

    await_scene reads SceneHeader.flags from the second chunk of TWP.
    setup_hit only selects outcome 4 for a kill with extraFlag set.
    Otherwise it uses the ordinary hit. Keep the disabled offsets visible
    in reports, separate from both unreferenced and missed cameras.
    """
    origin, = struct.unpack_from("<I", data, 4)
    second, = struct.unpack_from("<I", data, 16)
    flags, = struct.unpack_from("<I", data, origin + second)
    choices = paths(block)
    if flags & 0x20000:
        return choices, set()
    ordinary = {k: v for k, v in choices.items() if k.result != 4}
    disabled = set().union(*choices.values()) - set().union(*ordinary.values())
    return ordinary, disabled


def fewest(paths, have, costs):
    """Small exact set cover. At most 16 terrain/result pairs per TWP."""
    keep = {}
    for key, path in paths.items():
        need = frozenset(path - have)
        if need:
            price = sum(costs[off] for off in path)
            if need not in keep or price < keep[need][0]:
                keep[need] = price, key
    if not keep:
        return []
    target = frozenset().union(*keep)
    choices = {frozenset(): (0, 0, [])}
    for want, (price, key) in keep.items():
        for hit, (count, total, used) in list(choices.items()):
            more = hit | want
            score = count + 1, total + price
            if more not in choices or choices[more][:2] > score:
                choices[more] = *score, [*used, key]
    return choices[target][2]


def events(path, n, bank=2):
    """Keep the clocks, including repeated ones and jumps, in the raw receipt.
    Coverage is by offset, not by group number: several groups share a camera.
    """
    seen = {}
    with gzip.open(path / "routes.csv.gz") as rows:
        for row in rows:
            cols = row.split(b",")
            check(len(cols) == 11 and int(cols[1]) == n, "wrong script number or route columns")
            if int(cols[5]) != bank:
                continue
            pos, clock, length = int(cols[3]), int(cols[4]), int(cols[9])
            check(0 <= clock < length, f"{n} clock {clock}/{length} at {pos}")
            seen.setdefault(pos, set()).add(clock)
    return seen


def spans(seen):
    return {pos: (min(clocks), max(clocks), len(clocks)) for pos, clocks in seen.items()}


def gaps(seen, lengths):
    """Ranges still to inspect. A cut or a scripted jump can be deliberate."""
    holes = {}
    for pos, clocks in seen.items():
        length = lengths[pos]
        if len(clocks) == length:
            continue
        start = None
        for i in range(length + 1):
            if i < length and i not in clocks:
                if start is None:
                    start = i
            elif start is not None:
                holes.setdefault(pos, []).append((start, i - 1))
                start = None
    return holes


def coverage(block, planned, seen, lengths):
    """Report the clocks reached in selectable shots separately from
    additional scripted groups. A nested effect can stop when its parent
    ends. Preserve its unobserved tail for inspection without counting it
    towards the cameras covered or missing in the main attack.
    """
    extra = seen.keys() - planned
    trailing = {block.table[i] for i, _ in block.items[block.groups[20]:block.groups[-1]]} - planned
    check(set(seen) <= lengths.keys() and planned | trailing <= lengths.keys(), "unknown sequence")
    for pos, clocks in seen.items():
        check(clocks and min(clocks) >= 0 and max(clocks) < lengths[pos], "clock outside sequence")
    holes = gaps(seen, lengths)
    reached = sum(len(seen.get(pos, ())) for pos in planned)
    return dict(missing=sorted(planned - seen.keys()), extra=sorted(extra), actual=sorted(seen),
                gaps=holes, clocks=sum(map(len, seen.values())),
                planned_clocks=sum(lengths[pos] for pos in planned), reached_clocks=reached,
                planned_gaps={p: holes[p] for p in holes if p in planned},
                extra_gaps={p: holes[p] for p in holes if p in extra},
                auxiliary=sorted(trailing), auxiliary_unseen=sorted(trailing - extra),
                unexpected=sorted(extra - trailing))


def tri_view(groups):
    """Return the terrain actually reached in an ordinary TRI hit.
    Group IDs use blocks of five, the camera table uses blocks of four.
    A partial playback or a different outcome cannot cover a requested pair.
    """
    got = set(map(tuple, groups))
    for scene in range(4):
        if got == {(scene * 5, scene * 4), (scene * 5 + 1, scene * 4 + 1)}:
            return scene
    return None


def stage(path):
    match = re.search(rb"^triple [0-9]+ ([0-9]+)$", (path / "stderr").read_bytes(), re.M)
    return int(match.group(1)) if match else None


def tri_seeds(boot, menu):
    """Small adjacent RNG states can all select the same pair of stages.

    With per-pilot menu prediction the primary can differ from the original
    bootstrap. Try the unmodified state as well. Reachability is still checked
    using the actual TRICMN offset and camera groups of each playback.
    """
    yield 0
    yield 1
    alternate = None
    if menu is not None:
        with boot.open("rb") as f:
            f.seek(0x472E80)
            address, = struct.unpack("<I", f.read(4))
            f.seek(address + 168)
            state, = struct.unpack("<Q", f.read(8))
        if state > 5 and state != menu["state"]:
            alternate = state
            yield state
    # For a first draw modulo three, seeds 0..5 give 0, 2, 2, 2, 2, 2
    # on both stage discs. Seed 10 reaches the missing residue. Keep the
    # small alternatives for cases with draws before stage selection.
    if alternate != 10:
        yield 10
    yield from range(2, 6)


class Follow:
    def __init__(self, opts, main):
        self.ref = main
        self.opts = opts
        self.root = opts.primary
        check(main.args.out != self.root, "primary and supplemental outputs must be separate")
        self.arc = Archive("TWP")
        self.fields = {r[2]: r[3] for r in main.manifest["members"] if r[1] == "TRICMN"}
        self.owners = defaultdict(list)
        for i, (n,) in enumerate(struct.iter_unpack("<H6x", main.index)):
            if n:
                self.owners[n].append(divmod(i, 21))

    def primary(self, n):
        path = self.root / str(n)
        row = json.loads((path / "receipt.json").read_bytes())
        cfg = row["inputs"]
        m = self.ref
        expected = m.context(n)
        check(row["n"] == n and row["end"] == 1 and row["weapon"] == m.weapons[n][-1], "primary script")
        check(cfg["media"] == m.media and cfg["sim"] == m.build and cfg["voices"] == m.voice_hash
              and cfg["bootstrap"] == expected[2] and cfg["context"] == digest(expected[0])
              and cfg["format"] == m.args.format and cfg["delay"] == m.args.voice_lag
              and cfg["seed"] is None and cfg["tool"] == m.program
              and cfg.get("menu") == m.menu_input(n, expected[3])
              and cfg.get("load_delays", False) == getattr(m.args, "estimate_loads", False), "primary inputs")
        if "artifacts" in row:
            from baked_review import intact
            check(intact(path, row), "incomplete primary replay files")
        check((path / "call.ctx").read_bytes() == expected[0] and row["signature"], "primary context")
        return path, row

    def probe(self, n, choice):
        r = copy(self.ref)
        opt = r.args = copy(r.args)
        opt.out = opt.out / choice.key
        opt.out.mkdir(exist_ok=True, parents=True)
        opt.scene, opt.branch, opt.rng = choice.scene, choice.result, choice.seed
        name = r.run(n, choice.alias)[0]
        p = opt.out / name
        data = json.loads((p / "receipt.json").read_bytes())
        check(data["n"] == n and data["end"] == 1 and data["weapon"] == r.weapons[n][-1], "supplemental script")
        return p, data

    def one(self, n):
        path, original = self.primary(n)
        job = self.ref.weapons[n]
        data = (self.ref.args.media / f"{job[0]}-{job[3]}.dat").read_bytes()
        check(digest(data) == job[-1], "decoded member")
        blocks = list(self.arc.resources(n, data))
        b = next((resource(data, a, z) for bank, a, z in blocks if bank == 2), None)
        info = dict(n=n, edition=EDITION, kind=self.opts.kind, weapon=job[-1], primary=original["inputs"],
                    main_signature=original["signature"], runs=[], missing=[])
        start = time.monotonic()

        def run(choice):
            p, r = self.probe(n, choice)
            rec = dict(path=str(p.relative_to(self.ref.args.out)), samples=len(r["samples"]), groups=r["groups"],
                       signature=r["signature"], context=r["inputs"]["context"], calls=r["calls"])
            info["runs"].append(rec)
            return rec, p, r

        if self.opts.kind == "owners":
            packets = {original["signature"]: str(n)}
            for u, s in self.owners[n]:
                if (u, s) == (original["owner"], original["slot"]):
                    continue
                rec, p, r = run(Choice("slots", alias=(u, s)))
                rec.update(unit=u, slot=s, digest=r["signature"], same=packets.get(r["signature"]))
                packets.setdefault(r["signature"], p.name)
            info.update(distinct=len(packets), slots=len(self.owners[n]))
        elif b is None:
            check(any(bank == 3 for bank, a, z in blocks), "no attack bank")
            want = {self.fields[i] for i in (2, 3, 4)}
            first = stage(path)
            got = {first}
            seeds = {first: None}
            pairs = {(first, tri_view(original["groups"]))}
            check(len(want) == 3 and got <= want, "unexpected primary TRI stage")
            info["children"] = spans(events(path, n, 3))
            check(info["children"], "no primary TRI child clocks")
            if self.opts.kind != "scenes":
                mode = original["mode"]
                menu = original["inputs"].get("menu")
                boot = self.ref.seeds[mode][0] if menu is not None else None
                for seed in tri_seeds(boot, menu):
                    if got == want:
                        break
                    rec, p, r = run(Choice(f"rng{seed}", seed=seed))
                    rec.update(stage=stage(p), children=spans(events(p, n, 3)))
                    check(rec["children"], "no TRI child clocks")
                    seeds.setdefault(rec["stage"], seed)
                    pairs.add((rec["stage"], tri_view(rec["groups"])))
                    got.add(rec["stage"])
                    check(got <= want, "unexpected TRI stage")
                info.update(missing=sorted(want - got), stages=sorted(got))
                if self.opts.tri_terrain:
                    need = {(st, scene) for st in want for scene in range(4)}
                    for st, scene in sorted(need - pairs):
                        if st not in seeds:
                            continue
                        seed = seeds[st]
                        rec, p, _ = run(Choice(f"tri{st}m{scene}", scene=scene, seed=seed))
                        rec.update(stage=stage(p), terrain=tri_view(rec["groups"]),
                                   children=spans(events(p, n, 3)))
                        check(rec["children"], "empty TRI terrain child clocks")
                        check((rec["stage"], rec["terrain"]) == (st, scene),
                              f"wrong TRI view: requested {st}/{scene}, got {rec['stage']}/{rec['groups']}")
                        pairs.add((st, scene))
                    info.update(terrains=sorted(need & pairs), missing=sorted(need - pairs))
            info["triple"] = True
        elif self.opts.kind != "triples":
            options, disabled = scene_paths(data, b)
            want = set().union(*options.values())
            length = {o: struct.unpack_from("<H", data, o + 2)[0] for o in b.table[:-1]}
            known = events(path, n)
            have = set(known)
            info.update(triple=False, start=sorted(have), total=sorted(want), first=spans(known))
            tried = set()
            while want - have:
                plan = fewest({k: v for k, v in options.items() if k not in tried}, have, length)
                if not plan:
                    break
                for choice in plan:
                    if options[choice] <= have:
                        continue
                    tried.add(choice)
                    rec, p, r = run(choice)
                    seen = events(p, n)
                    rec.update(expect=sorted(options[choice]), cursors=spans(seen), added=sorted(set(seen) - have))
                    for pos, clocks in seen.items():
                        known.setdefault(pos, set()).update(clocks)
                    have.update(seen)
            info.update(coverage(b, want, known, length),
                        disabled=sorted(disabled),
                        other_cameras=[i for i, p in enumerate(b.table[:-1])
                                       if p not in want and p not in disabled and data[p + 1]])
        d = self.ref.args.out / "reports"
        d.mkdir(exist_ok=True, parents=True)
        tmp = d / f"{n}.tmp"
        tmp.write_text(json.dumps(info) + "\n")
        tmp.replace(d / f"{n}.json")
        return n, len(info["runs"]), info["missing"], round(time.monotonic() - start, 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__, add_help=False)
    parser.add_argument("--primary", type=lambda p: Path(p).resolve(), required=True)
    parser.add_argument("--tri-terrain", action="store_true", help="all twelve TRI stage and terrain pairs")
    parser.add_argument("--kind", choices=("owners", "scenes", "triples", "all"), default="all")
    if "-h" in sys.argv or "--help" in sys.argv:
        parser.print_help()
        print("Primary playback arguments follow.")
        arguments()
    opts, rest = parser.parse_known_args()
    if opts.tri_terrain and opts.kind not in ("triples", "all"):
        parser.error("--tri-terrain needs --kind triples or all")
    sys.argv[1:] = rest
    args = arguments()
    check(not BAKED and not args.slots and args.rng is args.scene is args.branch is None,
          "supply a current primary without a second override")
    check(args.stride >= 0, "stride")
    execute(Follow(opts, Review(args)), args)


def execute(follow, args):
    failed = 0
    with ThreadPoolExecutor(args.workers) as pool:
        numbers = sorted(set(args.only) if args.only else map(int, follow.ref.inputs))
        work = {pool.submit(follow.one, n): n for n in numbers}
        for i, f in enumerate(as_completed(work), 1):
            try:
                n, count, missing, elapsed = f.result()
                failed += bool(missing)
                print(i, len(work), n, count, missing, elapsed, flush=True)
            except Exception as e:
                failed += 1
                print("ERROR", work[f], repr(e), flush=True)
    if failed:
        raise SystemExit(f"{failed} incomplete")


if __name__ == "__main__":
    main()
