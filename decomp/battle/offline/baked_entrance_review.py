"""List edge-only actor appearances and optionally replay the original aperture.

The command reads body and camera measurements from an edge-cache run. It
never assigns a hidden actor to a different actor in the original aperture.
Reports are observations for review, independent of the displacement table.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from baked_entrance import cached, for_review
from baked_guard import Guard, environment
from baked_mounts import reference
from baked_reentry import capture
from baked_review import check, digest


def fields(event):
    return range(event["start"], event["stop"] + 1)


def after_blank(event, points, clocks):
    """A wipe may leave the very first field blank in only one edition.

    A flash is an opening fragment only when its *own* actor was absent
    from the beginning of this shot. Missing records, a previous visit and
    an unknown submission are not evidence of a blank.
    """
    if event["event"] != "flash" or not 0 <= event["first"] <= 3:
        return False
    actor = tuple(event[k] for k in ("tag", "node", "kind", "role", "member", "slot"))
    start = event["start"]
    i = start
    while i - 1 in clocks:
        earlier, now = clocks[i - 1], clocks[i]
        if earlier[:2] != now[:2] or earlier[2] > now[2]:
            break
        p = points.get((i - 1, actor))
        if p is None or not p.absent():
            return False
        i -= 1
    return i < start and clocks[i][2] == 0


def review_events(points, clocks):
    for event in for_review(points, clocks):
        if not event["review"] and after_blank(event, points, clocks):
            event = dict(event, review="opening_after_blank")
        yield event


def control(event, points):
    """Explicit absence, visible pixels and unresolved 4:3 instances."""
    actor = tuple(event[k] for k in ("tag", "node", "kind", "role", "member", "slot"))
    counts = dict(added=0, present=0, unknown=0)
    for f in fields(event):
        p = points.get((f, actor))
        if p is None or p.mode == 1:
            counts["unknown"] += 1
        elif p.absent():
            counts["added"] += 1
        else:
            counts["present"] += 1
    check(sum(counts.values()) == event["fields"], "incomplete control interval")
    return counts


def select(events, *, reviews=None, kinds=None, min_pixels=1, min_fields=1):
    """Select after classifying the full trace, before scheduling a 4:3 replay."""
    return [event for event in events
            if (not reviews or event["review"] in reviews)
            and (not kinds or event["event"] in kinds)
            and event["area"] >= min_pixels and event["fields"] >= min_fields]


def inspect(args, guard, folder, path, data, row):
    cmd, files, _ = reference(args, guard, path.parent, row)
    points, clocks = cached(path.parent, row)
    events = list(review_events(points, clocks))
    selected = select(events, reviews=args.review, kinds=args.events,
                      min_pixels=args.min_pixels, min_fields=args.min_fields)
    if selected and args.control:
        opts = environment(row["inputs"], args.media, folder)
        opts["VOICE_LAG"] = str(row["inputs"]["delay"])
        requested = {f for event in selected for f in fields(event)}
        plain = capture(cmd, opts, folder, files, row, requested)
        for event in selected:
            event["control"] = control(event, plain)
            for side in event["sides"]:
                side["control"] = control(event | side, plain)
    return dict(source=str(path.parent.relative_to(args.source)), receipt=digest(data),
                weapon=row["weapon"], n=row["n"], edition=row["edition"], frames=row["frames"],
                actors=len(points), candidates=len(events), events=selected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "out", "sim", "media"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--bootstrap", required=True, nargs="+", type=Path)
    parser.add_argument("--only", nargs="+", type=int)
    parser.add_argument("--control", action="store_true", help="repeat the selected fields in 4:3")
    parser.add_argument("--events", nargs="+", choices=("entry", "exit", "flash", "vanish", "margin", "between"))
    parser.add_argument("--review", nargs="+",
                        choices=("opening_fragment", "opening_after_blank", "return_after_flash"),
                        help="limit reports and 4:3 replays to selected review labels")
    parser.add_argument("--min-pixels", type=int, default=1)
    parser.add_argument("--min-fields", type=int, default=1)
    args = parser.parse_args()
    for name in ("source", "out", "sim", "media"):
        setattr(args, name, getattr(args, name).resolve())
    args.bootstrap = [p.resolve() for p in args.bootstrap]
    check(args.min_pixels > 0 and args.min_fields > 0, "positive thresholds required")
    check(not args.out.is_relative_to(args.source) and not args.source.is_relative_to(args.out)
          and not args.out.is_relative_to(args.media) and not args.media.is_relative_to(args.out),
          "use a separate output directory")
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / "entrances.jsonl"
    check(not target.exists(), "use a fresh report")
    guard = Guard(args)
    seen, total = set(), Counter()
    with TemporaryDirectory(dir=args.out) as work:
        folder = Path(work)
        with (folder / target.name).open("w", encoding="utf-8") as fp:
            for path in sorted(args.source.rglob("receipt.json")):
                data = path.read_bytes()
                row = json.loads(data)
                if args.only and row["n"] not in args.only:
                    continue
                item = inspect(args, guard, folder, path, data, row)
                seen.add(item["n"])
                total.update(paths=1, frames=item["frames"], actors=item["actors"],
                             candidates=item["candidates"], selected=len(item["events"]))
                for event in item["events"]:
                    total.update(event.get("control", {}))
                    if event["review"]:
                        total[event["review"]] += 1
                print(json.dumps(item, separators=(",", ":")), file=fp)
        check(seen and (not args.only or seen == set(args.only)), "missing requested weapons")
        (folder / target.name).replace(target)
    print(f"{len(seen)} weapons", dict(total))


if __name__ == "__main__":
    main()
