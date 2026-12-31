"""Find ambiguous shadow owners and plan the minimum extra defensive formations.

Use the same SRWZ_EDITION and SRWZ_DISC as baked_ground_paths. This inventory
is independent of a correction table or an earlier camera sweep. A duplicate
header alone cannot decide which unit casts the shadow. Follow up on eligible
three-target calls with observed(), baked_edges and a paired 4:3 subtraction.
"""
import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import struct

from baked_ground_paths import requirements, scene_paths, supplemental
from baked_review import check, digest, word
from script_assets import Archive, BAKED, DISC, EDITION, resource, tracks


@dataclass(frozen=True)
class Binding:
    track: int
    kind: int
    role: int
    member: int
    offset: int

    @property
    def owner(self):
        return (self.role, self.member)


def tags(bindings):
    ground = Counter(b.owner for b in bindings if b.kind == 130)
    actors = Counter(b.owner for b in bindings if b.kind in (128, 129))
    if not ground:
        return ()
    missing = actors.keys() - ground.keys()
    duplicate = any(count > 1 for count in ground.values())
    wing = any(side == 1 and member in (1, 2) for side, member in ground)
    result = []
    if duplicate:
        result.append("duplicate")
        if missing:
            result.append("unpaired")
    if wing and (1, 0) in missing:
        result.append("leader")
        if duplicate:
            result.append("pattern")
    if any(count > actors[owner] for owner, count in ground.items()):
        result.append("excess")
    if wing:
        result.append("rear")
    return tuple(result)


def bindings(buf, block):
    """Use the physical offsets as identities, including duplicate owners."""
    for j, (start, end) in enumerate(zip(block.table, block.table[1:])):
        cam = int(bool(buf[start + 1]))
        items = tuple(Binding(i + cam, buf[p + 1], buf[p + 4], buf[p + 5], p)
                      for i, p, _ in tracks(buf, start, end) if i > 0 and buf[p + 1] in (128, 129, 130, 131))
        yield j, items


def plan(buf, block, *, priority_only=False):
    """Cover the chosen cameras in every enabled (terrain, result) group."""
    cameras = {}
    for j, rows in bindings(buf, block):
        flags = tags(rows)
        if "duplicate" in flags or "leader" in flags or ("rear" in flags and not priority_only):
            cameras[j] = flags
    if not cameras:
        return {}, {}
    options = requirements(block, scene_paths(buf, block)[0], cameras, range(4))
    goal = set().union(*options.values())
    costs = {k: struct.unpack_from("<H", buf, block.table[k[1]] + 2)[0] for k in goal}
    paths = {choice: options[choice] for choice in supplemental(options, set(), costs)}
    check(set().union(*paths.values()) == goal, "incomplete roster plan")
    return cameras, paths


def formation(ctx):
    """Eligibility comes from HitInfo and TeamInfo. Never force a single-target move."""
    check(len(ctx) in (4296, 4256), "team layout")
    base = 80 if len(ctx) == 4296 else 64
    turn = base + 3264
    side = word(ctx, turn + 276)
    check(side in (0, 1), "team side")
    targets = word(ctx, turn + 268)
    count = word(ctx, base + 1628 * (side ^ 1) + 1620)
    flags = list(ctx[turn + 284:turn + 288])
    return dict(eligible=targets == 1 and flags[3] == 1 and not any(flags[:2]),
                targets=targets, team=count, flags=flags, solo=digest(bytes(ctx)))


def verify_roster(ctx, mode, rear):
    """Check the team that actually ran, including all three distinct target slots."""
    result = formation(ctx)
    check(result["targets"] == result["team"] == 3, "need three targets")
    base = 80 if len(ctx) == 4296 else 64
    turn = base + 3264
    side = word(ctx, turn + 276)
    hits = turn + 64
    check(set(ctx[hits:hits + 96:32]) == {0, 1, 2}, "duplicate hit target")
    check(mode in range(4) and all(word(ctx, base + 1608 + 1628 * (side ^ i)) ==
                                  int(not mode & (2 >> i)) for i in (0, 1)), "terrain changed")
    team = base + 1628 * (side ^ 1)
    units = [struct.unpack_from("<h", ctx, team + 200 * (i + 1))[0] for i in range(3)]
    check(min(units) >= 0 and (rear is None or units[2] == rear), "invalid target unit")
    return units


def inventory(archive, numbers, priority_only):
    summary = Counter()
    members = {}
    for n in numbers:
        buf = archive.read(n, own=True)
        summary["members"] += 1
        for bank, start, end in archive.resources(n, buf):
            if bank != 2:
                continue
            block = resource(buf, start, end)
            cameras, paths = plan(buf, block, priority_only=priority_only)
            summary["cameras"] += len(block.table) - 1
            if not cameras:
                continue
            check(n not in members, "duplicate TWP camera bank")
            for flags in cameras.values():
                summary.update(flags)
            summary["calls"] += len(paths)
            unreachable = sorted(cameras.keys() - {j for pairs in paths.values() for _, j in pairs})
            summary["unreachable"] += len(unreachable)
            members[n] = dict(weapon=digest(buf), cameras=cameras, unreachable=unreachable,
                              paths={k.key: sorted(v) for k, v in paths.items()})
    return dict(edition=EDITION, disc=DISC.name, program=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                summary=summary, members=members)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", type=int, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--priority-only", action="store_true", help="duplicate owners or missing leader shadow")
    args = parser.parse_args()
    check(not BAKED, "use the on-disc members")
    archive = Archive("TWP", DISC)
    numbers = sorted(set(args.only)) if args.only else range(len(archive.offsets) - 1)
    report = inventory(archive, numbers, args.priority_only)
    args.out.parent.mkdir(exist_ok=True, parents=True)
    args.out.write_text(json.dumps(report, indent=1) + "\n")
    print(EDITION, dict(report["summary"]))


if __name__ == "__main__":
    main()
