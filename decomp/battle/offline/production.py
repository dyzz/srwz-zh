"""Score the actual production pass, which does not get reference field parity.
Keep numeric edge events and human review labels separate."""

import gzip
from collections import Counter, defaultdict
from pathlib import Path

from common import csv_rows, table
from judge import signal, summary
from screen import actor, secondary, trigger
from sweep import cols_actor, cols_frame


def truth(q):
    return any(
        int(q["ref" + k]) >= t for k, t in [("row", 90), ("thin", 24), ("diag", 47)]
    )


def production():
    reference = {r["sample"]: r for r in csv_rows("replay/all.csv") if r["ver"] == "21"}
    using = defaultdict(list)
    for r in csv_rows("replay/index.csv"):
        if r["ver"] == "21":
            using[r["n"]].append(r)
    {r["anchor"] for r in csv_rows("receipts/fresh.csv") if r["delta"] == "0"}
    gold = {
        (r["sample"], r["type"]): r
        for r in csv_rows("receipts/diagnosis.csv")
        if r["run"] == "full" and r["version"] == "21"
    }
    selected = defaultdict(list)
    for q in csv_rows("receipts/fresh.csv"):
        if q["valid"] == "1":
            selected[q["anchor"].split("-")[0]].append(q)
    output = []
    for n in sorted(set(using) | set(selected), key=int):
        p = Path("primary") / n
        marks = {int(r["t"]) for r in using[n] + selected[n]}
        ground = {}
        for line in gzip.open(str(p) + ".frames.gz", "rb"):
            t = int(line.split(b",", 1)[0])
            if t in marks:
                ground[t] = dict(
                    zip(cols_frame, map(int, line.split(b",")), strict=True)
                )
        bodies = defaultdict(list)
        for line in gzip.open(str(p) + ".actors.gz", "rb"):
            t = int(line.split(b",", 1)[0])
            if t in marks:
                bodies[t].append(
                    {
                        k: float(v)
                        if b"." in v
                        else int(v, 16)
                        if k == "node"
                        else int(v)
                        for k, v in zip(cols_actor, line.split(b","))
                    }
                )
        for source, items in [("history", using[n]), ("fresh", selected[n])]:
            for q in items:
                t = int(q["t"])
                r = ground[t]
                assert r["seq"] == int(q["seq"]) and r["clock"] == int(q["clock"])
                if source == "history":
                    sample = q["sample"]
                    real = reference[sample]
                    label = int(truth(real))
                    matched = int(
                        any(
                            int(real["pred" + k]) >= t0
                            for k, t0 in [("row", 90), ("thin", 24), ("diag", 47)]
                        )
                    )
                    part = "held" if real["held"] == "1" else "development"
                else:
                    sample = q["anchor"] + "/" + q["delta"]
                    label = int(q["refraw"])
                    matched = int(q["predraw"])
                    part = "targeted"
                w = bodies[t]
                output.append(
                    dict(
                        source=source,
                        part=part,
                        sample=sample,
                        n=n,
                        t=t,
                        seq=r["seq"],
                        clock=r["clock"],
                        ref=label,
                        matched=matched,
                        raw=int(signal(r)),
                        edge=int(trigger(r)),
                        actor=int(any(actor(a) for a in w)),
                        watch=int(any(secondary(a) for a in w)),
                        known_edge=gold.get((sample, "edge"), {}).get("truth", ""),
                        known_actor=gold.get((sample, "actor"), {}).get("truth", ""),
                    )
                )
    assert len(output) == len(reference) + sum(map(len, selected.values()))
    table("receipts/production.csv", output)
    tally = []
    for group in ("history", "fresh", "held", "development"):
        rows = [r for r in output if r["source"] == group or r["part"] == group]
        for sensor in ("raw", "matched"):
            m = summary(Counter((r["ref"], r[sensor]) for r in rows))
            tally.append(dict(group=group, sensor=sensor) | m)
            print(group, sensor, m)
    table("receipts/production-summary.csv", tally)
    for kind in ("edge", "actor"):
        print(
            "v21 labels",
            kind,
            Counter(
                (r["known_" + kind], r[kind])
                for r in output
                if r["known_" + kind] != ""
            ),
        )


if __name__ == "__main__":
    production()
