"""Compare two timing assumptions on the intersection of old reference frames."""

from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from common import csv_rows, table
from judge import summary


def sensed(a, p):
    return any(int(a[p + k]) >= v for k, v in [("row", 90), ("thin", 24), ("diag", 47)])


def main():
    models = {}
    for name, dir in [("fixed", "replay"), ("voice", "spoken_frames")]:
        models[name] = {
            r["sample"]: r
            for r in csv_rows(Path(dir, "all.csv"))
            if r["ver"] == "21" and r["status"] == "ok"
        }
    common = set.intersection(*(set(z) for z in models.values()))
    summary_rows = []
    for sample in common:
        assert len({d[sample]["sha"] for d in models.values()}) == 1
    for name, rows in models.items():
        for part in ["development", "held", "all"]:
            it = [
                r
                for k, r in rows.items()
                if k in common
                and (part == "all" or (r["held"] == "1") == (part == "held"))
            ]
            phases = Counter((sensed(r, "ref"), sensed(r, "pred")) for r in it)
            errors = {
                col: round(mean(float(r[col]) for r in it), 6)
                for col in ["mae", "emae", "ep8", "p8"]
            }
            twps = defaultdict(list)
            for r in it:
                twps[r["sample"].split("-")[0]].append(float(r["ep8"]))
            result = dict(
                model=name,
                partition=part,
                aligned=len(rows),
                twps=len(twps),
                **summary(phases),
                **errors,
                macroep8=round(mean(mean(vals) for vals in twps.values()), 6),
            )
            print(
                name,
                part,
                len(it),
                errors["ep8"],
                result["macroep8"],
                result["tp"],
                result["fp"],
                flush=True,
            )
            summary_rows.append(result)
    table("receipts/voice.csv", summary_rows)
    tm = defaultdict(list)
    for sample in common:
        delta = float(models["voice"][sample]["ep8"]) - float(
            models["fixed"][sample]["ep8"]
        )
        tm[sample.split("-")[0]].append(delta)
    by = [
        dict(
            n=k,
            steps=len(values),
            mean=round(mean(values), 6),
            peak=round(max(values), 6),
            minimum=round(min(values), 6),
        )
        for k, values in sorted(tm.items(), key=lambda p: int(p[0]))
    ]
    table("receipts/voice-by-script.csv", by)
    result = sorted(((q["mean"], q["n"]) for q in by))
    print(
        "affected",
        sum(e > 0 for e, k in result),
        sum(e < 0 for e, k in result),
        "extremes",
        result[:3],
        result[-3:],
    )


if __name__ == "__main__":
    main()
