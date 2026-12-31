"""Find edge appearances on an enemy turn for specific pairs of mainline units.

Uses one completed source run for file identity and timing parameters.
Every case gets a new BattleContext, an independently executed camera trace,
and a 4:3 replay of any interval visible only in the wide margins.
"""
import argparse
from dataclasses import asdict
from itertools import groupby
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from baked_entrance import describe
from baked_entrance_review import control, fields, review_events
from baked_guard import Guard, environment, probe
from baked_mounts import reference
from baked_opponent import Duel
from baked_projection import spans
from baked_reentry import capture, decode
from baked_review import EDITION, check, digest


def timeline(clocks):
    """Retain repeated fields and cuts, ignoring the file addresses in the trace."""
    return digest(json.dumps(sorted(clocks.items()), separators=(",", ":")).encode())


def wide_only(event, side, points, clocks, plain):
    """Measure how long a margin visit precedes the original visibility.

    A turn can include a long wait, then incidental overlap with the
    original aperture during entry. Keep the two parts separate. A field
    with a missing counterpart cannot extend a proven wait.
    """
    actor = tuple(event[k] for k in ("tag", "node", "kind", "role", "member", "slot"))

    def absent(f):
        other = plain.get((f, actor))
        return other is not None and other.absent()

    for added, group in groupby(fields(side), key=absent):
        if not added:
            continue
        subset = {(f, actor): points[f, actor] for f in group}
        visit, = describe(subset, clocks)
        peak = max(getattr(p.pixels, side["side"]) for p in subset.values())
        span = {k: visit[k] for k in ("start", "stop", "first", "last", "fields", "stopped", "frozen")}
        priority = event["review"]
        if not priority and event["event"] not in ("exit", "between"):
            if visit["frozen"] >= 6:
                priority = "dialogue"
            elif visit["stopped"] >= 6:
                priority = "hold"
            elif event["event"] in ("vanish", "flash"):
                priority = event["event"]
        yield dict(span, area=peak, review=priority)


def inspect(args, guard, row, duel, seed, siwp, folder):
    cmd, _, _ = reference(args, guard, args.source, row)
    data = duel.prepare(seed, siwp, row["n"])
    context = folder / "opponent.ctx"
    context.write_bytes(data)
    cmd[5] = context
    bodies = folder / "bodies"
    bodies.unlink(missing_ok=True)
    opts = environment(row["inputs"], args.media, folder)
    opts["VOICE_LAG"] = str(row["inputs"]["delay"])
    wide = probe(cmd, dict(opts, MOTION_BODIES=str(bodies)), folder)
    stats, routes, roots, _ = wide
    check(stats["size"] == row["size"], "unexpected script size")
    clocks = spans(roots)
    scenes = sorted({k[1] for k in clocks.values()})
    check(clocks and (args.scene is None or args.scene in scenes),
          f"selected camera not reached for {duel}")
    raw = bodies.read_bytes()
    points = decode(raw, clocks, stats["frames"])
    events = [x for x in review_events(points, clocks)
              if args.scene is None or x["scene"] == args.scene]
    if events:
        requested = {field for x in events for field in fields(x)}
        plain = capture(cmd, opts, folder, (routes, roots), stats, requested)
        for x in events:
            x["control"] = control(x, plain)
            for side in x["sides"]:
                side["control"] = control(x | side, plain)
                side["wide_only"] = list(wide_only(x, side, points, clocks, plain))
                check(sum(s["fields"] for s in side["wide_only"]) == side["control"]["added"],
                      "incomplete opponent comparison")
    return dict(duel=asdict(duel), context=digest(data), routes=digest(routes),
                roots=digest(roots), clocks=timeline(clocks), trace=digest(raw), frames=stats["frames"],
                reached=scenes, observations=len(points), events=events)


def review(args):
    check(EDITION in ("original", "best"), "use Z or The Best")
    check(not args.out.exists(), f"existing output {args.out}")
    args.bootstrap = [args.stage / "init.mem"]
    guard = Guard(args)
    original = (args.source / "receipt.json").read_bytes()
    row = json.loads(original)
    seed = (args.stage / "start.ctx").read_bytes()
    siwp = (args.media / "SIWP.BIN").read_bytes()
    manifest = json.loads((args.media / "manifest.json").read_bytes())
    check(digest(siwp) == manifest["tables"]["SIWP.BIN"], "weapon table changed")
    cases = [Duel(*q) for q in args.case]
    check(cases and len(set(cases)) == len(cases), "missing or duplicate matchups")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out.parent) as tmp:
        folder = Path(tmp)
        results = [inspect(args, guard, row, case, seed, siwp, folder) for case in cases]
        report = dict(edition=EDITION, n=row["n"], weapon=row["weapon"], scene=args.scene,
                      reference=digest(original), bootstrap=row["inputs"]["bootstrap"],
                      seed=digest(seed), siwp=digest(siwp), sources=guard.expected, results=results)
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, separators=(",", ":"))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "sim", "media", "stage", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--case", nargs=5, type=int, required=True, action="append",
                        metavar=("ATTACKER", "SLOT", "DEFENDER", "TERRAIN", "BRANCH"))
    parser.add_argument("--scene", type=int)
    args = parser.parse_args()
    for name in ("source", "sim", "media", "stage", "out"):
        setattr(args, name, getattr(args, name).resolve())
    report = review(args)
    for item in report["results"]:
        print(item["duel"], len(item["events"]), "edge observations")
        for event in item["events"]:
            for side in event["sides"]:
                for span in side["wide_only"]:
                    if span["review"]:
                        print(" ", event["scene"], side["side"], span["review"],
                              span["first"], span["last"], span["fields"], "fields")
                if side["control"]["unknown"]:
                    print(" ", event["scene"], side["side"], side["control"]["unknown"],
                          "unresolved fields")


if __name__ == "__main__":
    main()
