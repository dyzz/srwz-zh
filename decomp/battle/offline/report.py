"""Build a small local per-script browser and auditable numeric tables.
The script contains no game artwork. Raw states and image files are private.
"""

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from common import csv_rows, load, save, table
from flight import cols

OUTPUT = Path("site")
RECEIPTS = Path("receipts")
SIGNALS = (
    "mesh plane edge thin oblique any hud actor watch solo compared updates".split()
)
COUNT_KEYS = (
    SIGNALS
    + "new_only only_strong also_visible much_more unknown pending_class idle brief imminent".split()
)


def census():
    coverage = defaultdict(Counter)
    for r in csv_rows("coverage.csv"):
        n = int(r["n"])
        c = coverage[n]
        c["tracks"] += 1
        c["keys"] += int(r["keys"])
        c[r["covered"]] += 1
        if r["groups"]:
            c["referenced"] += 1
    for q in csv_rows("receipts/remaining.csv"):
        n = int(q["n"])
        if q["reason"] == "controlled_target":
            coverage[n]["special"] += 1
            coverage[n]["remaining"] -= 1
        else:
            coverage[n][q["reason"]] += 1
    return coverage


def slots():
    d = defaultdict(list)
    for r in csv_rows(RECEIPTS / "slots.csv"):
        for (
            k
        ) in "n u slot record listed selected same_packets same_script frames".split():
            r[k] = int(r[k])
        d[r["n"]].append(r)
    return d


def palette(old, items):
    # Match the same EE object, key, slot, script and clock at each tick.
    # counterpart.py records -1 on a script/clock disagreement.
    original = {(v[0], v[1], v[2], v[3]): v for v in old}
    tally = Counter()
    for row in items:
        if row["kind"] != "actor":
            continue
        key = (row["t"], row["tag"], row["slot"], row["node"])
        assert key in original, key
        a = original[key]
        assert a[6] == row["score"] and a[7] == row["center"]
        # Keep all 4:3 changes, including partial tips in the original.
        new = a[6]
        if a[4] < 0:
            state = "unknown"
        elif not a[4]:
            state = "new_only"
        elif new >= 4 * a[4]:
            state = "much_more"
        else:
            state = "also_visible"
        row.update(old=a[4], probe43=a[11], comparison=state)
        tally[state] += 1
        strong = row["evidence"] == "actor"
        if strong and state == "new_only":
            tally["only_strong"] += 1
        if state in ("new_only", "much_more"):
            if row["motion"] == "still":
                tally["idle"] += 1
            if row["motion"] == "blink":
                tally["brief"] += 1
            if row["motion"] == "entry" and strong:
                tally["imminent"] += 1
    return tally


def locations(main):
    return (
        ("primary", "lower", "original", "complete_main")
        if main
        else ("different", "diff_lower", "diff_original", "complete_slots")
    )


def populate():
    import events

    for main in [True, False]:
        src, low, original, folder = locations(main)
        ready = {
            p.stem
            for p in Path(src).glob("*.json")
            if Path(low, p.name).is_file() and Path(original, p.name).is_file()
        }
        events.run(src, folder, low, subset=ready)


def result(k, framecount):
    src, low, org, folder = locations(k.isdecimal())
    p = Path(folder, k + ".json")
    if not p.exists():
        return {}, []
    a, items = load(p)
    assert a["steps"] == framecount and a["key"] == k and "hud" in a
    old = load(Path(org, k + ".json"))
    tally = palette(old, items)
    return {k: a.get(k, tally[k]) for k in COUNT_KEYS}, items


def report(checkpoint=False, catalog_only=False):
    if not catalog_only:
        populate()
    meta = load("inputs.json")
    selected = slots()
    scope = census()
    OUTPUT.mkdir(exist_ok=True)
    detail = OUTPUT / "events"
    detail.mkdir(exist_ok=True)
    by = []
    allsum = []
    flags = defaultdict(Counter)
    counts = Counter()
    sets = defaultdict(set)
    types = ["main", "slot"]
    modes = Counter()
    occurrences = Counter()
    complete = True
    done = 0
    completed = 0
    event_count = 0
    with (OUTPUT / "events.csv").open("w", newline="") as fp:
        fields = "n key t start end side kind evidence seq clock score peak x thin thin_x diag slope band hole_rows hole_max back surface_kind surface_x surface_rows surface_strong surface_tilt surface_tag surface_w surface_h surface_z join motion pre post local world center node slot tag strength tested old probe43 comparison".split()
        writer = csv.DictWriter(fp, fields, lineterminator="\n")
        writer.writeheader()
        for n in sorted(selected):
            key = str(n)
            entry = meta[key]
            catalog = selected[n]
            assert (
                entry["u"] == catalog[0]["u"]
                and entry["s"] == catalog[0]["slot"]
                and catalog[0]["selected"]
            )
            modes[entry["mode"]] += 1
            summaries = []
            single = []
            seen = {}
            for rec in catalog:
                alias = rec["key"]
                if alias in seen:
                    assert seen[alias] == rec["signature"]
                    continue
                seen[alias] = rec["signature"]
                main = alias == key
                typ = types[not main]
                if main:
                    flight = load(Path("clocked", key + ".json"))
                else:
                    raw = load(Path("slots", key + ".json"))
                    flight = next(z["summary"] for z in raw if z["key"] == alias)
                assert flight["frames"] == rec["frames"] and flight["end"] == 1
                counts[typ] += 1
                flags[typ]["frames"] += flight["frames"]
                src, low, old, _ = locations(main)
                exists = (
                    Path(src, alias + ".json").is_file()
                    and Path(low, alias + ".json").is_file()
                )
                if exists:
                    record = load(Path(src, alias + ".json"))
                    assert record["steps"] == flight["frames"] and record["flight"] == [
                        flight[k] for k in cols
                    ]
                    done += 1
                    flags[typ]["rendered"] += 1
                    flags[typ]["renderTicks"] += record["steps"]
                checks, events = result(alias, flight["frames"])
                if not checks:
                    complete = False
                if checks:
                    assert exists
                    completed += 1
                    for k, v in checks.items():
                        if v:
                            flags[typ][k] += v
                            sets[k, typ].add(alias)
                            sets[k, "all"].add(n)
                    for ev in events:
                        event_count += 1
                        occurrences[ev["kind"]] += 1
                        if ev["kind"] == "actor":
                            occurrences["motion-" + ev["motion"]] += 1
                            occurrences["cmp-" + ev["comparison"]] += 1
                            if ev["evidence"] == "actor":
                                occurrences["strong-" + ev["comparison"]] += 1
                                occurrences["strong-motion-" + ev["motion"]] += 1
                        ev["key"] = alias
                        writer.writerow({"n": n, **ev})
                    single.extend(events)
                resultrow = dict(
                    n=n,
                    key=alias,
                    u=rec["u"],
                    slot=rec["slot"],
                    record=rec["record"],
                    type=typ,
                    listed=rec["listed"],
                    mode=entry["mode"] if main else "controlled",
                    first=flight["first"],
                    last=flight["last"],
                    frames=flight["frames"],
                    drew=flight["drew"],
                    ticks=flight["total"],
                    rendered=int(exists),
                    processed=int(bool(checks)),
                    **checks,
                )
                allsum.append(resultrow)
                summaries.append(resultrow)
            info = scope[n]
            roll = dict(
                n=n,
                unit=catalog[0]["unit"],
                weapon=catalog[0]["weapon"],
                mode=entry["mode"],
                registrations=len(catalog),
                listed=sum(q["listed"] for q in catalog),
                members=len(seen),
                frames=sum(q["frames"] for q in summaries),
                tracked=info["tracks"],
                referenced=info["referenced"],
                main=info["primary"],
                probe=info["probe"],
                special=info["special"],
                remaining=info["remaining"],
                unused=info["unused"],
                keys=info["keys"],
                measured=sum(q["rendered"] for q in summaries),
                processed=sum(q["processed"] for q in summaries),
            )
            assert (
                roll["tracked"] == roll["referenced"] + roll["unused"]
                and roll["referenced"]
                == roll["main"] + roll["probe"] + roll["special"] + roll["remaining"]
            )
            for k in COUNT_KEYS:
                roll[k] = sum(q.get(k, 0) for q in summaries)
            row = dict(roll)
            row["find"] = " ".join(
                dict.fromkeys(
                    f"{q['unit']} {q['weapon']} u{q['u']}s{q['slot']}" for q in catalog
                )
            )
            by.append(row)
            short = [
                {k: v for k, v in q.items() if k not in ("route", "signature")}
                for q in catalog
            ]
            block = dict(n=n, slots=short, outputs=summaries, hits=single)
            (detail / f"{n}.js").write_text(
                "window.detailData("
                + json.dumps(block, ensure_ascii=False, separators=(",", ":"))
                + ");\n"
            )
    if not checkpoint:
        if not complete:
            raise ValueError(
                "Missing scans. Use --checkpoint to show incomplete entries."
            )
        if counts != {"main": 1242, "slot": 86}:
            raise ValueError(counts)
    keys = list(k for k in by[0] if k != "find")
    table(RECEIPTS / "scripts.csv", ({k: q[k] for k in keys} for q in by))
    stable = [k for k in allsum[0] if k not in COUNT_KEYS] + COUNT_KEYS
    table(RECEIPTS / "rendered.csv", allsum, stable)
    findings = [
        dict(
            metric=x,
            main_outputs=len(sets[x, "main"]),
            extra_outputs=len(sets[x, "slot"]),
            unique_scripts=len(sets[x, "all"]),
            main_count=flags["main"][x],
            extra_count=flags["slot"][x],
        )
        for x in COUNT_KEYS
    ]
    table(RECEIPTS / "candidates.csv", findings)
    summary = dict(
        revision=21,
        complete=complete,
        scanned=done,
        processed=completed,
        outputs=sum(counts.values()),
        slots=sum(len(k) for k in selected.values()),
        listed=sum(r["listed"] for r in by),
        modes=modes,
        scripts=len(by),
        events=event_count,
        primary=flags["main"],
        other=flags["slot"],
        findings=findings,
        motion=occurrences,
        scope={
            k: sum(r[k] for r in by)
            for k in "tracked referenced main probe special remaining unused keys".split()
        },
    )
    save(RECEIPTS / "scan.json", summary)
    data = dict(rows=by, summary=summary)
    (OUTPUT / "inventory.js").write_text(
        "window.INVENTORY="
        + json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )
    print("Summary", counts, done, completed, modes, summary["scope"])
    print("Signals", flags, occurrences, flush=True)


if __name__ == "__main__":
    report("--checkpoint" in sys.argv, "--catalog" in sys.argv)
