import csv
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from bench import R, cases, hold, vw, windows
from common import csvs

sys.path.insert(0, str(R / "docs/battle-wide-sp-v21"))
from metrics import evaluate, scores  # noqa: E402

seq = (
    R
    / "work/analysis/sp-gallery-bg-20261217/fx/p0/motion/cover/audit/v13/v15/engine17/v18/v19/v20/v21"
)
v4 = R / "work/analysis/sp-gallery-bg-20261217/fx/p0/motion/cover/audit/v13/v14"


@lru_cache(None)
def refs():
    d = defaultdict(dict)
    for label, p, pattern in [
        (n, seq, f"{p}_{q}[0-9]")
        for n, p in [(0, "classic"), (20, "old"), (21, "Final")]
        for q in ["seq", "add", "test", "more", "ext"]
    ] + [
        (0, seq.parent, "focusclassic[0-9]"),
        (20, seq.parent, "focusV20[0-9]"),
        (4, v4, "swbase[0-9]"),
        (19, seq.parent, "focusPrev[0-9]"),
        (20, seq.parent, "swM[0-9]"),
        (21, seq, "Final_old[0-9]"),
    ]:
        for folder in p.glob(pattern):
            for a in sorted(folder.glob("*.png")):
                if a.stem in d[label]:
                    assert d[label][a.stem].read_bytes() == a.read_bytes(), (
                        a,
                        d[label][a.stem],
                    )
                d[label][a.stem] = a
    return d


def readimg(path):
    return np.asarray(Image.open(path).convert("RGB"), np.int16)


def interlace(a):
    z = np.empty((448, 640, 3), np.int16)
    z[::2] = a
    z[1::2] = a
    z[1:-1:2] = (a[:-1] + a[1:] + 1) // 2
    return z


def measures(a):
    left, r = evaluate(a)
    L = left[0] >= r[0]
    x = left[1] if L else 640 - r[1]
    return max(left[0], r[0]), x, max(left[2], r[2]), scores(a)[0]


def samples(d):
    if (d / "index.csv").is_file():
        for r in csv.DictReader((d / "index.csv").open()):
            yield r["k"], int(r["n"]), int(r["ver"]), r["sample"], int(r["i"])
        return
    covered = set()
    for k, (step, num, first, sha) in windows().items():
        n = int(k.split("-")[0])
        modes = ([19] if k in cases else []) + [20, 21] + ([0] if k in vw else [4])
        if os.getenv("FOCUS"):
            modes = [0, 19, 20]
        for ver in modes:
            for i in range(num):
                sample = f"{n}-{first + i}"
                if (ver, sample) in covered:
                    continue
                covered.add((ver, sample))
                yield k, n, ver, sample, i


@lru_cache(None)
def sha():
    d = {
        (ver, r["sample"]): r[t]
        for r in csvs("v21/swhash.csv")
        for ver, t in [(0, "4:3"), (20, "v20"), (21, "v21")]
    }
    d.update({(4, r["k"]): r["sw"][0] for r in json.load((v4 / "results.json").open())})
    controls = list(
        csv.reader(
            (R / "docs/battle-wide-sp-v21/controls.csv").open(encoding="utf-8-sig")
        )
    )[1:]
    assert all(len(r) == 11 and len(r[-1]) == 64 and len(r[-2]) == 64 for r in controls)
    d.update({(ver, r[0]): r[t] for r in controls for ver, t in [(20, -2), (21, -1)]})
    return d


def predict(d, k, ver, i):
    path = d / f"{k}_{ver}.bin"
    if not path.exists():
        return
    a = np.fromfile(path, np.uint8, count=640 * 448 * 4, offset=i * 640 * 448 * 4)
    if a.size != 640 * 448 * 4:
        return
    return a.reshape((448, 640, 4))[:, :, :3].astype(np.int16)


def compare(args):
    d, k, n, ver, sample, i = args
    path = refs()[ver].get(sample)
    if path is None:
        return {"status": "missingref", "k": k, "ver": ver, "sample": sample}
    src = hashlib.sha256(path.read_bytes()).hexdigest()
    truth = sha().get((ver, sample))
    if truth and src != truth:
        return {"status": "hash", "k": k, "ver": ver, "sample": sample}
    a = predict(d, k, ver, i)
    if a is None:
        return {"status": "failed", "k": k, "ver": ver, "sample": sample}
    b = readimg(path)
    gap = abs(a[:357] - b[:357])
    edges = np.concatenate([gap[:, :80], gap[:, 560:]], 1)
    mae = gap.mean()
    r = dict(
        status="ok",
        k=k,
        ver=ver,
        sample=sample,
        held=int(hold(n)),
        mae=round(mae, 3),
        emae=round(edges.mean(), 3),
        p8=round((gap.max(2) <= 8).mean(), 5),
        ep8=round((edges.max(2) <= 8).mean(), 5),
        path=str(path.relative_to(R)),
        sha=src,
    )
    lower = abs(a[370:] - b[370:])
    lb = np.concatenate((lower[:, :56], lower[:, 584:]), axis=1)
    r.update(bmae=round(lb.mean(), 3), bp8=round((lb.max(2) <= 8).mean(), 5))
    for name, p in [("pred", a), ("ref", b)]:
        for col, v in zip(("row", "x", "thin", "diag"), measures(p)):
            r[name + col] = v
        for side, q in (("L", p), ("R", p[:, ::-1])):
            contrast = abs(np.diff(q[370:, :80], axis=1)).max(2)
            vals = (
                (contrast[:, 1:-1] > 14)
                & (
                    10 * contrast[:, 1:-1]
                    > 21 * np.maximum(contrast[:, :-2], contrast[:, 2:])
                )
            ).sum(0)
            r[name + side + "56"] = int(vals[54])
            r[name + side + "lower"] = int(vals.max())
    return r


def report(rows):
    for ver in (0, 4, 19, 20, 21):
        q = [r for r in rows if int(r["ver"]) == ver and r["status"] == "ok"]
        if not q:
            continue
        print(
            ver,
            len(q),
            "mae/edge/p8/edge",
            *[
                round(np.mean([float(r[f]) for r in q]), 3)
                for f in ("mae", "emae", "p8", "ep8")
            ],
        )
        print(
            "worst",
            [
                (r["sample"], r["mae"])
                for r in sorted(q, key=lambda r: float(r["mae"]), reverse=True)[:5]
            ],
        )
        for k, t in [("row", 90), ("thin", 24), ("diag", 47)]:
            data = Counter((int(a["ref" + k]) >= t, int(a["pred" + k]) >= t) for a in q)
            print(
                k,
                "TP FN FP TN",
                *[data[tuple(p)] for p in [(1, 1), (1, 0), (0, 1), (0, 0)]],
            )


if __name__ == "__main__":
    d = Path(sys.argv[1])
    d.mkdir(exist_ok=True)
    tasks = [
        (d, *p)
        for p in samples(d)
        if len(sys.argv) < 3
        or sys.argv[2] == "train"
        and not hold(p[1])
        or sys.argv[2] == "hold"
        and hold(p[1])
    ]
    refs()
    sha()
    print("refs", [(k, len(g)) for k, g in refs().items()], len(tasks), flush=True)
    out = d / (("all" if len(sys.argv) < 3 else sys.argv[2]) + ".csv")
    rows = list(map(compare, tasks))
    with out.open("w") as f:
        w = csv.DictWriter(f, fieldnames=list(max(rows, key=len)))
        w.writeheader()
        w.writerows(rows)
    print(Counter(r["status"] for r in rows))
    print([r for r in rows if r["status"] != "ok"][:4])
    report(rows)
