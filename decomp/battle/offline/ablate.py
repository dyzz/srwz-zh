"""Compare the full displayed image with/without a specified actor family.

This diagnostic never changes gameplay or composits any reference pixels.
It repeats the whole four-field reconstruction in both aspect ratios.
"""

import json
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from common import DOCS, csv_rows, guard, load, table
from evaluate import readimg, refs
from labels import A4, getrow, metrics, sources
from site_builder import DEST, OUT, PIXELS, SIDE, raw, save_image
from sweep import frames


def targets():
    cases = {
        q["anchor"]
        for q in csv_rows(DOCS / "observations.csv")
        if q["category"] == "actor"
    }
    rows = csv_rows("photos/index.csv")
    for key in sorted(cases):
        series = [q for q in rows if q["anchor"] == key and q["valid"] == "1"]
        center = next(q for q in series if q["delta"] == "0")
        n = int(center["n"])
        src = Path("photos", center["k"])
        f, b = metrics(str(src))[int(center["i"])]
        a = max(b, key=lambda a: a["left"] + a["right"])
        for v in (0, 21):
            picks = [
                (
                    int(r["t"]),
                    int(r["delta"]),
                    Path(r["v" + str(v)]),
                    src if v else None,
                    int(r["i"]),
                )
                for r in series
            ]
            yield key, n, v, f["t"] % 2 ^ f["field"], a, picks
    idx = sources("replay")
    for key in A4:
        n = int(key.split("-")[0])
        f, b = getrow(idx, key, 4)
        a = max(b, key=lambda a: a["left"] + a["right"])
        for v in (0, 4, 21):
            if v:
                p, i = idx[key, v]
                actual = refs()[v][key]
            else:
                p, i, actual = None, 0, Path("renewed", key + "_0.png")
            yield key, n, v, f["t"] % 2 ^ f["field"], a, [(f["t"], 0, actual, p, i)]


def compare(key, n, v, phase, a, picks):
    r = load("inputs.json")[str(n)]
    times = [z[0] for z in picks]
    with tempfile.TemporaryDirectory(dir=".") as d:
        tmp = Path(d)
        path = tmp / "src"
        marks = tmp / "marks"
        marks.write_text("".join(f"{t}\n" for t in times))
        env = dict(
            os.environ,
            MEASURE=str(path),
            FIRST=str(load(f"clocked/{n}.json")["first"]),
            PARITY=str(phase),
            MARKS=str(marks),
            FORCE_FULL="1",
            WITHOUT_ACTOR=str(a["tag"]) + "," + str(a["slot"]),
        )
        cmd = [
            os.environ["SIM"],
            "start2/init.mem",
            str(max(times)),
            str(v),
            "a",
            r["path"],
            str(n),
            r["expected"],
        ]
        with path.with_suffix(".bin").open("wb") as out:
            subprocess.run(cmd, env=env, check=True, timeout=360, stdout=out)
        without = tmp / "hidden"
        path.with_suffix(".without").replace(without.with_suffix(".bin"))
        assert without.with_suffix(".bin").stat().st_size == PIXELS * len(times)
        assert [r["t"] for r in frames(path)] == times
        for j, (t, delta, image, p, i) in enumerate(picks):
            y = raw(path, j)
            if p is not None:
                assert np.array_equal(y, raw(p, i)), (key, v, t)
            original = readimg(image)
            removed = raw(without, j)
            mask = np.abs(y.astype(np.int16) - removed).max(2) > 8
            mask[357:] = False
            draw = np.zeros((448, 640, 3), np.uint8)
            draw[:] = [10, 19, 29]
            draw[mask] = [238, 183, 98]
            where = mask if v == 0 else mask[:, SIDE]
            diff1 = abs(original - y).max(2)
            diff2 = abs(original - removed).max(2)
            d1 = (diff1 if v == 0 else diff1[:, SIDE])[where]
            d2 = (diff2 if v == 0 else diff2[:, SIDE])[where]
            score = dict(
                key=key,
                twp=n,
                v=v,
                t=t,
                delta=delta,
                tag=a["tag"],
                slot=a["slot"],
                impact=int(mask.sum()),
                sides=int(mask[:, SIDE].sum()),
                test=int(where.sum()),
                with_better=int((d1 < d2).sum()),
                without_better=int((d1 > d2).sum()),
                tie=int((d1 == d2).sum()),
                within8=int((d1 <= 8).sum()),
                without8=int((d2 <= 8).sum()),
            )
            stem = "omit-" + key + "-" + str(v) + "-" + str(delta)
            for suffix, data in [("mask", draw), ("absent", removed)]:
                save_image(DEST / (stem + "-" + suffix + ".png"), data)
            yield score


def main():
    DEST.mkdir(exist_ok=True, parents=True)
    outcomes = []
    for args in targets():
        guard()
        result = list(compare(*args))
        outcomes += result
        q = next(r for r in result if not r["delta"])
        print(
            q["key"],
            q["v"],
            q["impact"],
            q["test"],
            q["with_better"],
            q["without_better"],
            flush=True,
        )
    table("receipts/actors.csv", outcomes)
    (OUT / "actors.js").write_text(
        "window.ABLATION=" + json.dumps(outcomes, separators=(",", ":")) + ";\n"
    )


if __name__ == "__main__":
    main()
