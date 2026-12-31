"""Propose and re-bake one edition's pre-entry fixes against paired offline renders.

Set SRWZ_DISC to the matching *unbaked* ISO and SRWZ_EDITION to its edition.
Supply complete offline receipts from one simulation/media set. The only
persistent output is a JSON report. It never edits the disc or bake tables.
"""
import argparse
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from baked_entrance import cached
from baked_entry_plan import examine
from baked_entry_trial import apply, combine, edits, pictures, trial
from baked_guard import Guard, environment
from baked_interrupted_entry import turns
from baked_mounts import reference
from baked_review import check, digest
from script_assets import Archive, BAKED, EDITION, sp_numbers
from wide_mount_holds import Hold
import wide_cases


def source(n):
    if EDITION == "sp":
        return EDITION, n
    shared, mapping = sp_numbers()["TWP", n]
    return ("sp", shared) if mapping == "same" else ("original" if mapping == "original" else EDITION, n)


def holds(n):
    edition, member = source(n)
    with (wide_cases.DOC / "wide-mount-holds.csv").open() as stream:
        return [Hold(n, *(int(r[k]) for k in list(Hold.__annotations__)[1:]))
                for r in csv.DictReader(stream) if (r["edition"], int(r["file"])) == (edition, member)]


def filename(guard, n):
    m = guard.members[n]
    return f"{m[0]}-{m[3]}.dat"


def scan(args, guard, arc, tmp, path):
    data = path.read_bytes()
    row = json.loads(data)
    n = row["n"]
    cmd, files, _ = reference(args, guard, path.parent, row)
    points, clocks = cached(path.parent, row)
    owner, number = source(n)
    record = dict(key=str(path), edition=EDITION, n=n, number=number, owner=owner,
                  receipt=digest(data), baked=row["weapon"], report=[])
    if getattr(args, "edge_visits", False):
        return edge_scan(args, guard, arc, tmp, row, cmd, files, points, clocks, record)
    # Most runs finish here. Only decompress the unbaked member and measure
    # the framebuffer for a transfer with enough fields to meet the limit.
    if not any(turns(points.values(), clocks, minimum=args.minimum)):
        return record
    raw = arc.read(n, own=True)
    baked = (args.media / filename(guard, n)).read_bytes()
    check(digest(baked) == row["weapon"], "baked member changed")
    env = environment(row["inputs"], args.media, tmp)
    env["VOICE_LAG"] = str(row["inputs"]["delay"])
    notes = examine(cmd, env, tmp, files, row, points.values(), clocks, arc, raw, baked,
                    holds=() if args.against_media else holds(n), minimum=args.minimum)
    return dict(record, source=digest(raw), report=notes)


def edge_scan(args, guard, arc, tmp, row, cmd, files, points, clocks, record):
    """Report short transfers and test only a proven flash before a hard cut.

    Birth and short-gap cases should still appear on the review sheet. The
    previous solver covers the 'known' cohort. Entry plans here change only
    a body, while trial() continues to check the actual owner and shadow.
    """
    from dataclasses import asdict
    from baked_entry_edges import abrupt, transfers
    from baked_entry_plan import bind, clearance, contours, paired_samples, track_map
    from baked_interrupted_entry import measure
    from baked_partial_entrance import sample_pair

    visits = [z for z in transfers(points.values(), clocks) if z["reason"] != "known"]
    record["supplement"] = []
    if not visits:
        return record
    n = row["n"]
    raw = arc.read(n, own=True)
    baked = (args.media / filename(guard, n)).read_bytes()
    check(digest(baked) == row["weapon"], "baked member changed")
    record["source"] = digest(raw)
    env = environment(row["inputs"], args.media, tmp)
    env["VOICE_LAG"] = str(row["inputs"]["delay"])

    def focus(z):
        return {f for f, (g, j, t) in clocks.items()
                if (g, j) == (z["group"], z["camera"]) and z["first"]-18 <= t <= z["last"]+8}

    fields = set().union(*(focus(z) for z in visits))
    inputs = cmd, env, tmp, files, row
    pair = sample_pair(*inputs, fields)
    for z in measure(visits, *pair):
        item = {k: z[k] for k in ("group", "camera", "role", "member", "slot", "tag",
                                  "first", "last", "step", "reason", "increased", "original_empty")}
        item.update(peak=z["comparison"]["peak"], center=z["center"], decision="short")
        record["supplement"].append(item)
        if z["increased"] < args.minimum:
            continue
        samples = paired_samples(z, clocks, *pair, focus(z))
        window = abrupt(samples, z["first"], z["last"], minimum=args.minimum)
        if window is None:
            item["decision"] = "inspect original motion"
            continue
        item["decision"] = "test flash"
        note = {k: z[k] for k in ("group", "camera", "role", "member", "slot", "tag")}
        note.update(seed=[z["first"], z["last"]], samples=[asdict(p) for p in samples],
                    window=asdict(window))
        record["report"].append(note)
        tracks = track_map(arc, n, raw, baked, z["camera"])
        try:
            actor, shadow = bind(tracks, z["tag"], z["role"], z["member"])
            note.update(actor=actor, shadow=shadow)
            depth = contours(*inputs, samples, z["tag"], z["slot"], window)
            note.update(depth=depth, legs=clearance(window, depth))
        except ValueError as exc:
            note["review"] = str(exc)
    return record


def planned_changes(records, edge_visits=False):
    """Retain the original shadow binding for the isolated render checks."""
    plan = combine(records)
    if edge_visits:
        # There can already be a reviewed displacement on the ground track.
        # Only stage the body here. A visible, newly detached shadow rejects
        # the whole set of edits, leaving the proposed movement for review.
        return [dict(x, verify_shadow=x["shadow"], shadow=None) for x in plan]
    return plan


def build(guard, tmp, plan):
    from bake_wide_pieces import Baker

    media = tmp / "trial" / "media"
    media.mkdir(parents=True)
    (media.parent / "voice.msh").symlink_to(guard.args.media.parent / "voice.msh")
    base, patched = tmp / "base", tmp / "patch"
    base.mkdir()
    patched.mkdir()
    before, after = Baker(base), Baker(patched)
    apply(after, plan)
    revisions = {}
    for item in plan:
        n = item["n"]
        if n in revisions:
            continue
        old, stats = before.bake("TWP", n)
        check(not stats["too large"] and digest(old) == guard.members[n][-1] == item["baked"],
              f"input rules do not reproduce the baked member {n}")
        new, stats = after.bake("TWP", n)
        check(not stats["too large"] and old != new, f"no usable replacement for {n}")
        target = media / filename(guard, n)
        with target.open("xb") as f:
            f.write(new)
        revisions[n] = dict(before=digest(old), after=digest(new), size=len(new))
    for p in guard.args.media.iterdir():
        if p.name != "manifest.json" and not (media / p.name).exists():
            (media / p.name).symlink_to(p)
    return media, revisions


def candidate(guard, media, records):
    """Compare existing baked members even when the current tables have moved on."""
    original = json.loads((guard.args.media / "manifest.json").read_bytes())
    proposed = json.loads((media / "manifest.json").read_bytes())
    check(original["tables"] == proposed["tables"] and original["voice"] == proposed["voice"]
          == digest((media.parent / "voice.msh").read_bytes()), "different voice or media tables")
    check([m[:4] for m in original["members"]] == [m[:4] for m in proposed["members"]],
          "different media layout")
    index = {m[2]: m for m in proposed["members"] if m[1] == "TWP"}
    revisions = {}
    for rec in records:
        n = rec["n"]
        if n not in revisions and rec["report"]:
            data = (media / filename(guard, n)).read_bytes()
            check(digest(data) == index[n][-1], f"changed candidate member {n}")
            revisions[n] = dict(before=rec["baked"], after=index[n][-1], size=len(data))
    return revisions


def evaluate(args, guard, arc, tmp, records):
    result = dict(edition=EDITION, records=records, outcome="no_candidate", checks=[])
    hits = [note for rec in records for note in rec["report"]]
    if not hits:
        return result
    if any("review" in note for note in hits):
        return dict(result, outcome="review")
    result["outcome"] = "review"
    if args.against_media:
        media = args.against_media.resolve()
        revisions = candidate(guard, media, records)
        result["comparison"] = digest((media / "manifest.json").read_bytes())
    else:
        result["plan"] = planned_changes(records, getattr(args, "edge_visits", False))
        media, revisions = build(guard, tmp, result["plan"])
    result["revisions"] = revisions
    pending = []
    for rec in records:
        n = rec["n"]
        if n not in revisions or not rec["report"]:
            continue
        path = Path(rec["key"])
        data = path.read_bytes()
        check(digest(data) == rec["receipt"], "changed run")
        row = json.loads(data)
        cmd, files, _ = reference(args, guard, path.parent, row)
        env = environment(row["inputs"], args.media, tmp)
        env["VOICE_LAG"] = str(row["inputs"]["delay"])
        raw = arc.read(n, own=True)
        new = (media / filename(guard, n)).read_bytes()
        check(digest(new) == revisions[n]["after"] and digest(raw) == rec["source"], "trial changed")
        for note in rec["report"]:
            detail = trial(cmd, env, tmp, files, row, note, arc, raw, new, media)
            result["checks"].append(dict(key=str(path), camera=note["camera"], **detail))
            if detail["remaining"] or detail["orphan"]:
                pending.append((str(path), note["camera"]))
                continue
            frame = pictures(cmd, env, tmp, files, row, note, media, len(new))
            result["checks"][-1]["pictures"] = frame
    check(len(result["checks"]) == len(hits), "missed verification")
    if not pending:
        result["outcome"] = "verified_windows"
        if not args.against_media:
            result["edits"] = edits(result["plan"])
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("sim", "media"):
        p.add_argument("--"+k, type=Path, required=True)
    p.add_argument("--bootstrap", type=Path, nargs="+", required=True)
    inputs = p.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--receipts", type=Path, nargs="+")
    inputs.add_argument("--list", dest="paths", type=Path,
                        help="one receipt per line, relative to the list file or absolute")
    p.add_argument("--edge-visits", action="store_true",
                   help="supplement the usual pass with brief gaps, shot starts and split flashes")
    p.add_argument("--minimum", type=int, default=10, help="strong fields required in the measured visit")
    p.add_argument("--against-media", type=Path,
                   help="verify the same windows on an existing compatible media set instead of proposing edits")
    p.add_argument("--output", type=Path, help="new report file (otherwise stdout)")
    args = p.parse_args()
    args.sim, args.media = args.sim.resolve(), args.media.resolve()
    args.bootstrap = [q.resolve() for q in args.bootstrap]
    if args.paths:
        args.receipts = [args.paths.parent / name for name in args.paths.read_text().splitlines() if name]
    args.receipts = [q.resolve() for q in args.receipts]
    if args.output and args.output.exists():
        p.error("report already exists")
    if args.minimum < 4 or BAKED or not args.receipts or len(set(args.receipts)) != len(args.receipts):
        p.error("use distinct receipts, unset SRWZ_BAKED, use --minimum >= 4")
    guard, arc = Guard(args), Archive("TWP")
    with TemporaryDirectory(prefix="entry-") as folder:
        tmp = Path(folder)
        records = [scan(args, guard, arc, tmp, path) for path in args.receipts]
        result = evaluate(args, guard, arc, tmp, records)
    content = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    if args.output:
        with args.output.open("x") as f:
            f.write(content+"\n")
    else:
        print(content)
    if result["outcome"] == "review":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
