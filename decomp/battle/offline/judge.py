import csv
import sys
from collections import Counter

from bench import hold
from labels import A4, A21, getrow, oldcases, sources
from screen import actor, edge, trigger


def summary(y):
    tp = y[True, True]
    fn = y[True, False]
    fp = y[False, True]
    tn = y[False, False]

    def ratio(a, b):
        return round(a / b, 6) if b else None

    return dict(
        n=tp + tn + fp + fn,
        tp=tp,
        fn=fn,
        fp=fp,
        tn=tn,
        accuracy=ratio(tp + tn, tp + tn + fp + fn),
        precision=ratio(tp, tp + fp),
        recall=ratio(tp, tp + fn),
        specificity=ratio(tn, tn + fp),
        f1=ratio(2 * tp, 2 * tp + fp + fn),
    )


def signal(r):
    return any(
        r[k + t] >= v
        for k in "lr"
        for t, v in (("peak", 90), ("thin", 24), ("diag", 47))
    )


def event_scores(folder, focus):
    d = sources(folder)
    extra = sources(focus, True)
    records = []

    def classify(g, s, ver, y, what="edge"):
        item = getrow(extra if g == "v20" else d, s, ver)
        n = int(s.split("-")[0])
        z = dict(
            group=g,
            sample=s,
            version=ver,
            part="held" if hold(n) else "development",
            type=what,
            truth=int(y),
        )
        if item is None:
            z.update(result="unmatched")
            records.append(z)
            return
        q, b = item
        w = trigger(q) if what == "edge" else any(map(actor, b))
        z.update(
            result="TP" if y and w else "FN" if y else "FP" if w else "TN",
            pred=int(w),
            raw=int(signal(q)),
            left="".join(str(int(x)) for x in edge(q, "l")),
            right="".join(str(int(x)) for x in edge(q, "r")),
            peak=max(q["lpeak"], q["rpeak"]),
            thin=max(q["lthin"], q["rthin"]),
            diag=max(q["ldiag"], q["rdiag"]),
            flank=max(
                (r["left"] + r["right"] for r in b if abs(r["x"] - 2048) > 320),
                default=0,
            ),
        )
        records.append(z)

    for g, s, v0, v1 in oldcases():
        classify(g, s, v0, 1)
        classify(g, s, v1, 0)
    classify("building", "473-1640", 21, 0)
    for s in A4:
        classify("pilot", s, 4, 1, "actor")
        classify("pilot", s, 21, 0, "actor")
    for s in A21 + ["23-1200", "249-1700", "157-1402", "679-1740", "688-1920"]:
        classify("motion", s, 21, 0, "actor")
    return records


def metric(rows, what="pred"):
    return summary(
        Counter(
            (bool(r["truth"]), bool(r[what]))
            for r in rows
            if r["result"] != "unmatched"
        )
    )


if __name__ == "__main__":
    a = event_scores(*sys.argv[1:3])
    for what in ("edge", "actor"):
        items = [r for r in a if r["type"] == what]
        for k in ("development", "held", "all"):
            data = [r for r in items if k == "all" or r["part"] == k]
            print(what, k, metric(data))
        print(
            "errors",
            [
                (r["sample"], r["version"], r["result"])
                for r in items
                if r["result"] not in ("TP", "TN")
            ],
        )
    if len(sys.argv) > 3:
        with open(sys.argv[3], "w") as f:
            w = csv.DictWriter(f, list(max(a, key=len)))
            w.writeheader()
            w.writerows(a)
