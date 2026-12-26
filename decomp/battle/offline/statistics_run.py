"""Summarise registered signals separately from human issue labels and from long control trajectories."""

import csv
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

from bench import R
from judge import event_scores, summary
from normal import normal
from positions import asfloat, hist, simulate


def write(rows, p):
    with p.open("w", newline="") as f:
        w = csv.DictWriter(f, list(max(rows, key=len)), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def classes(row, prefix):
    vert = int(row[prefix + "row"]) >= 90
    thin = int(row[prefix + "thin"]) >= 24
    diag = int(row[prefix + "diag"]) >= 47
    lower = any(
        int(row[prefix + x + "56"]) >= 24 or int(row[prefix + x + "lower"]) >= 60
        for x in "LR"
    )
    return {
        "vert": vert,
        "thin": thin,
        "diagonal": diag,
        "legacy": vert or thin or diag,
        "join": lower,
    }


def statistics_table(target):
    result = []
    coverage = []
    unique = {}
    for name in ("repeat", "replay", "focus", "focus_replay"):
        data = list(csv.DictReader(open(name + "/all.csv")))
        assert all(r["status"] == "ok" for r in data)
        for row in data:
            key = (row["sample"], row["ver"])
            if key in unique:
                assert unique[key] == row["sha"]
            unique[key] = row["sha"]
        for v in sorted({int(r["ver"]) for r in data}):
            for part in ["all", "hold", "development"]:
                subset = [
                    r
                    for r in data
                    if int(r["ver"]) == v
                    and (part == "all" or bool(int(r["held"])) == (part == "hold"))
                ]
                if not subset:
                    continue
                c = defaultdict(Counter)
                for r in subset:
                    a = classes(r, "ref")
                    b = classes(r, "pred")
                    for k in a:
                        c[k][a[k], b[k]] += 1
                metrics = {
                    k: round(statistics.mean(float(r[k]) for r in subset), 6)
                    for k in ["mae", "emae", "p8", "ep8", "bmae", "bp8"]
                }
                common = dict(
                    run=name,
                    version=v,
                    partition=part,
                    twps=len({v["sample"].split("-")[0] for v in subset}),
                )
                coverage.append(common | {"frames": len(subset)} | metrics)
                for k, q in c.items():
                    result.append(common | dict(sensor=k) | summary(q))
    write(result, target / "signals.csv")
    write(coverage, target / "pixels.csv")
    print("unique", len(unique))
    for r in result:
        if r["sensor"] == "legacy" and r["partition"] == "all" and r["version"] == 21:
            print(r)
    return result, coverage


def pose_summary(n, v, d):
    actual = list(hist(n, v))
    calc = simulate(n, v, d)

    def by_step(data):
        c = Counter()
        a = {}
        for row in data:
            key = row[1], row[4], row[5]
            c[key] += 1
            a[key + (c[key],)] = row
        return a

    a = by_step(actual)
    b = by_step(calc)
    pairs = [(x, b[k]) for k, x in a.items() if k in b]
    c = Counter()
    g = Counter()
    errors = []
    for x, y in pairs:
        assert x[1] == y[1] and x[4:6] == y[4:6]
        c["sameObject"] += x[2] == y[2]
        c["sameLocal"] += x[10:] == y[10:]
        c["sameFlags"] += x[6] == y[6]
        c["exactXYScaleX"] += x[7:10] == y[7:10]
        ex, ey = [abs(asfloat(x[j]) - asfloat(y[j])) for j in (7, 8)]
        errors.append(max(ex, ey))
        c["within1"] += max(ex, ey) <= 1
        c["within001"] += max(ex, ey) <= 0.01

        def wing(s):
            return 320 < abs(asfloat(s[7]) - 2048) < 1280 / 3

        g[wing(x), wing(y)] += 1
    return dict(
        n=n,
        version=v,
        observed=len(a),
        modeled=len(b),
        paired=len(pairs),
        unpaired=len(a) - len(pairs),
        **c,
        maximum=round(max(errors), 4),
        mean=round(statistics.mean(errors), 6),
        **{"origin_" + k: z for k, z in summary(g).items()},
    )


def dump(target):
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    result, coverage = statistics_table(target)
    checks = []
    for label, d1, d2 in [
        ("resume", "repeat", "focus"),
        ("full", "replay", "focus_replay"),
    ]:
        records = event_scores(d1, d2)
        checks += [{"run": label} | r for r in records]
    write(checks, target / "diagnosis.csv")
    storage = Path("positions")
    storage.mkdir(exist_ok=True)
    norms = []
    for row in csv.DictReader((R / "docs/battle-wide-re1/results.csv").open()):
        n = int(row["twp"])
        a, b = normal(n)

        def both(v):
            return [k for k in dict.fromkeys(row[1] for row in v)]

        norms.append(
            dict(
                n=n,
                reference=len(a),
                modeled=len(b),
                uniqueActual=len(both(a)),
                uniquePredicted=len(both(b)),
                ordered=int(both(a) == both(b)),
                spanActual=a[-1][0] - a[0][0] + 1,
                spanPredicted=b[-1][0] - b[0][0] + 1,
            )
        )
    write(norms, target / "normal.csv")
    poses = [pose_summary(n, m, storage) for n in (157, 227, 245, 249) for m in (4, 21)]
    write(poses, target / "positions.csv")


if __name__ == "__main__":
    dump(sys.argv[1])
