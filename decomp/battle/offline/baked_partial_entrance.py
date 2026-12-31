"""Look for parked actors that touch the original frame by a few pixels.

An interior witness proves that part of a body is visible. It does not
measure the new margin, or show that the exposed hull is intentional.
Locate these holds independently of edge-only entrances. Confirm the
actual footprint by re-rasterizing the same node in both aspect ratios.
"""
from collections import defaultdict
import argparse
import gzip
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

from baked_detached import capture as capture_shadows, compare as compare_shadows
from baked_entrance import runs
from baked_guard import Guard, environment, probe
from baked_mounts import reference, verify
from baked_projection import spans
from baked_reentry import Presence, capture, decode
from baked_review import change, check, digest, word


def near(p, threshold):
    """A witness can be a lower bound. Never count it as an empty margin."""
    return (abs(p.x) >= threshold and
            (p.mode == 2 or p.mode == 3 and p.pixels.middle and p.pixels.edges))


def pauses(points, clocks, *, minimum=4, threshold=300, tolerance=3):
    """Do not join different visits, swapped actors or interrupted holds."""
    check(minimum > 0 and threshold > 0 and tolerance >= 0, "partial entrance settings")
    groups = defaultdict(list)
    for p in points:
        if near(p, threshold):
            groups[p.identity()].append(p)
    for group in groups.values():
        items = []
        for p in sorted(group, key=lambda v: v.field):
            if items:
                prev, anchor = items[-1], items[0]
                g, j, t = clocks[prev.field]
                h, k, u = clocks[p.field]
                check(prev.field != p.field, "ambiguous partial entrance")
                if (p.field != prev.field + 1 or (g, j) != (h, k) or u < t
                        or abs(p.x - anchor.x) > tolerance or abs(p.y - anchor.y) > tolerance):
                    if len(items) >= minimum:
                        yield items
                    items = []
            items.append(p)
        if len(items) >= minimum:
            yield items


def describe(items, clocks):
    a, b = items[0], items[-1]
    g, j, t = clocks[a.field]
    return dict(group=g, camera=j, start=a.field, end=b.field, first=t, last=clocks[b.field][2],
                count=len(items), tag=a.tag, node=a.node, kind=a.kind, role=a.role,
                member=a.member, slot=a.slot, x=a.x, y=a.y,
                witness=sum(p.mode == 2 for p in items),
                minimum_middle=min(p.pixels.middle for p in items),
                measured_edge=max((p.pixels.edges for p in items if p.mode == 3), default=None))


def waiting_entries(points, clocks, *, minimum=4, tolerance=3):
    """Measure the stationary prefix separately from the subsequent entry.

    Replacing a normal defender with a larger one can turn an edge-only
    pose into a partial pose. An aperture check must be made for each
    context. Do not require the original to be absent for the full entry.
    """
    check(minimum > 0 and tolerance >= 0, "entry prefix settings")
    for before, items, after in runs(points, clocks):
        if after != "inside" or before == "inside":
            continue
        first = items[0]
        i = 1
        for p in items[1:]:
            if (abs(p.x - first.x) > tolerance or abs(p.y - first.y) > tolerance
                    or bool(p.pixels.left) != bool(first.pixels.left)
                    or bool(p.pixels.right) != bool(first.pixels.right)):
                break
            i += 1
        if i >= minimum:
            yield dict(describe(items[:i], clocks), before=before, entry_end=items[-1].field)


def cached(source, row, *, minimum=4, threshold=300):
    """Require complete sealed caches. Parse the selected positions in full."""
    cfg = row["inputs"]
    check(row["end"] == 1 and cfg["format"] == 23 and cfg.get("edge_cache")
          and cfg.get("ground"), "need a complete wide run with edge measurements")

    def read(name):
        key = name + ".csv.gz"
        raw = (Path(source) / key).read_bytes()
        check(digest(raw) == row["artifacts"][key], f"changed {key}")
        return gzip.decompress(raw)

    lines = read("bodies").splitlines()
    tag, count, total = lines.pop().split(b",")
    check(tag == b"end" and int(count) == row["frames"] and int(total) == len(lines),
          "incomplete presence trace")
    selected = []
    for line in lines:
        r = line.split(b",")
        check(len(r) == 15 and r[10] in (b"0", b"1", b"2", b"3"), "presence columns")
        if r[10] in (b"2", b"3") and abs(float(r[7])) >= threshold:
            p = Presence.parse(line)
            if near(p, threshold):
                selected.append(p)
    result = []
    if selected:
        clocks = spans(read("roots"))
        check(all(p.field in clocks for p in selected), "missing partial clock")
        result = [describe(run, clocks) for run in pauses(selected, clocks, minimum=minimum, threshold=threshold)]
    return len(lines), result


def sample_pair(cmd, env, folder, files, row, selected):
    """Fully re-draw the requested fields, including interior-witness cases."""
    check(selected and set(selected) <= spans(files[1]).keys(), "missing selected fields")
    marks = folder / "partial-fields"
    marks.write_text("".join(f"{f}\n" for f in sorted(selected)))
    target = folder / "partial-bodies"
    target.unlink(missing_ok=True)
    options = dict(env, MOTION_FIELDS=str(marks), MOTION_BODIES=str(target))
    verify(files, row, probe(cmd, options, folder))
    wide = decode(target.read_bytes(), selected)
    plain = capture(cmd, env, folder, files, row, selected)
    return wide, plain


def evaluate(record, wide, plain):
    """Report the strongest increase, preserving the original contribution.

    Expose ratios for editorial review. A visible original part, however
    small, is not a proof of absence. A missing measurement is an error.
    """
    identity = tuple(record[k] for k in ("tag", "node", "kind", "role", "member", "slot"))
    samples = []
    for field in range(record["start"], record["end"] + 1):
        a = wide.get((field, identity))
        b = plain.get((field, identity))
        check(a is not None and b is not None and a.mode in (0, 3) and b.mode in (0, 3),
              f"incomplete partial entrance at {field}")
        w, p = a.pixels, b.pixels
        samples.append(dict(field=field, left=w.left, right=w.right, middle=w.middle, power=w.power,
                            wide=w.total, plain=p.total, increment=w.total - p.total))
    check(len(samples) == record["count"], "incomplete paired hold")
    # A ratio alone can be dominated by a nearly invisible glint. Keep
    # raw areas, visibility, and the number of substantial fields as well.
    def score(s):
        return min(s["left"] + s["right"], s["increment"]) if s["power"] >= 8 else 0

    peak = max(samples, key=score)
    leads = [s for s in samples if score(s) >= 64 and s["wide"] >= 3 * s["plain"]]
    return dict(peak=peak, stronger=len(leads), missing_in_plain=sum(not s["plain"] for s in leads),
                strongest=max(leads, key=score) if leads else None, fields=samples)


def investigate(cmd, env, folder, files, row, points, *, minimum=4, threshold=300):
    """Return both partial and edge-only holds from the actual actor trace."""
    clocks = spans(files[1])
    holds = [dict(describe(h, clocks), reason="partial") for h in
             pauses(points.values(), clocks, minimum=minimum, threshold=threshold)]
    holds += [dict(h, reason="waiting_entry") for h in waiting_entries(points, clocks, minimum=minimum)]
    selected = {f for h in holds for f in range(h["start"], h["end"] + 1)}
    if selected:
        pair = sample_pair(cmd, env, folder, files, row, selected)
        for h in holds:
            h["comparison"] = evaluate(h, *pair)
    return holds


def natural_rear(current, donor, expected):
    """Copy only the third defender's unit ID from a matching normal formation."""
    check(len(current) == len(donor) and len(current) in (4296, 4256), "team layouts differ")
    base = 80 if len(current) == 4296 else 64
    turn = base + 3264
    side = word(current, turn + 276)
    check(side in (0, 1) and side == word(donor, turn + 276), "incompatible team side")
    team = base + 1628 * (1 ^ side)
    for ctx in (current, donor):
        check(word(ctx, turn + 268) == word(ctx, team + 1620) == 3, "need a three-target formation")
        check(set(ctx[turn + 64:turn + 160:32]) == {0, 1, 2}, "incomplete hit slots")
    offset = team + 8 + 2 * 200 + 192
    rear, = struct.unpack_from("<h", donor, offset)
    check(rear >= 0 and struct.unpack_from("<h", current, offset)[0] == expected,
          "unexpected third defender")
    result = bytearray(current)
    struct.pack_into("<h", result, offset, rear)
    return result, rear


def rerun(cmd, env, folder, ctx, size):
    """Capture the actual route of this variant. An earlier run's cameras may differ."""
    context = folder / "variant.ctx"
    context.write_bytes(ctx)
    variant = list(cmd)
    variant[5] = context
    output = folder / "variant-bodies"
    run, marks, counts = capture_shadows(variant, dict(env, MOTION_BODIES=str(output)), folder, fast=True)
    stats, routes, roots, _ = run
    check(stats["end"] == 1 and stats["size"] == size and stats["calls"], "incomplete variant")
    points = decode(output.read_bytes(), spans(roots), stats["frames"])
    counts, issues = compare_shadows(variant, env, folder, run[1:3], stats, marks, counts)
    proof = dict(route=digest(routes), roots=digest(roots), frames=stats["frames"], calls=stats["calls"],
                 shadows=counts, shadow_events=issues)
    return variant, run[1:3], stats, points, proof


def main():
    from baked_entrance import cached as edge_trace
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sim", type=Path, required=True)
    parser.add_argument("--media", type=Path, required=True)
    parser.add_argument("--bootstrap", type=Path, nargs="+", required=True)
    parser.add_argument("--minimum", type=int, default=4)
    parser.add_argument("--threshold", type=float, default=300)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--rear-from", type=Path, metavar="RECEIPT",
                        help="use the third unit from this formation and keep the attacker's hit slots")
    parser.add_argument("--terrain", type=int, choices=range(4), help="repeat with a specific terrain mask")
    parser.add_argument("--check-shadows", action="store_true",
                        help="rerun the selected context and check the shadows against their owners")
    args = parser.parse_args()
    args.receipt = args.receipt.resolve()
    args.media = args.media.resolve()
    args.sim = args.sim.resolve()
    args.bootstrap = [p.resolve() for p in args.bootstrap]
    guard = Guard(args)
    row = json.loads(args.receipt.read_bytes())
    cmd, files, _ = reference(args, guard, args.receipt.parent, row)
    points, clocks = edge_trace(args.receipt.parent, row)
    check(clocks == spans(files[1]), "inconsistent partial entrance clocks")
    cfg = row["inputs"]
    ctx = bytearray(cmd[5].read_bytes())
    inputs = dict(source=cfg["context"], rear=cfg.get("rear_unit"))
    if args.rear_from:
        donor = args.rear_from.resolve()
        template = json.loads(donor.read_bytes())
        template_cmd, _, _ = reference(args, guard, donor.parent, template)
        check(cfg.get("target_team") == template["n"] and template["inputs"].get("rear_unit") is None,
              "choose the original three-target donor")
        ctx, rear = natural_rear(ctx, template_cmd[5].read_bytes(), cfg.get("rear_unit"))
        inputs.update(donor=digest(donor.read_bytes()), rear=rear)
    if args.terrain is not None:
        change(ctx, scene=args.terrain)
        inputs.update(terrain=args.terrain)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        env = environment(cfg, args.media, folder)
        env["VOICE_LAG"] = str(cfg["delay"])
        run = row
        proof = {}
        if args.rear_from or args.terrain is not None or args.check_shadows:
            old = files
            cmd, files, run, points, proof = rerun(cmd, env, folder, ctx, row["size"])
            if digest(ctx) == cfg["context"]:
                check(files == old and run["frames"] == row["frames"] and run["calls"] == row["calls"],
                      "recorded route changed")
        result = investigate(cmd, env, folder, files, run, points, minimum=args.minimum,
                             threshold=args.threshold)
    print(json.dumps(dict(edition=row["edition"], n=row["n"], context=digest(ctx), inputs=inputs,
                          receipt=digest(args.receipt.read_bytes()), holds=result, **proof)))


if __name__ == "__main__":
    main()
