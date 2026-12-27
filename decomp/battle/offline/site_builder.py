"""Export the private review gallery. No disc data or rendered pixels go into Git."""

import hashlib
import json
import os
import shutil
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

import evaluate
from common import DOCS, RE1, csv_rows, csvs, guard, sha256, table
from judge import signal, summary
from labels import getrow, metrics, sources
from screen import actor, edge, secondary, trigger

OUT = Path("site")
DEST = OUT / "frames"
HERE = Path(__file__).resolve().parent
SIDE = np.r_[0:80, 560:640]
PIXELS = 640 * 448 * 4
OLD = ["repeat", "replay", "focus", "focus_replay"]


def location(p):
    p = Path(p)
    assert p.is_file(), p
    return os.path.relpath(p, OUT).replace(os.sep, "/")


def save_image(path, arr):
    if not path.exists() or os.getenv("REFRESH"):
        Image.fromarray(np.asarray(arr, dtype="uint8")).save(path, compress_level=1)
    return location(path)


def errors(a, b):
    gap = np.abs(a.astype(np.int16) - b)
    diff = gap.max(axis=2)
    # Plot errors measured in source pixels. The UI band excluded from
    # the score remains visible to show which services are missing.
    rgb = np.zeros((448, 640, 3), dtype=np.uint8)
    diff.astype(np.float32)
    rgb[:] = [11, 20, 32]
    rgb[diff > 2] = [17, 72, 94]
    rgb[diff > 8] = [45, 193, 166]
    rgb[diff > 24] = [255, 188, 93]
    rgb[diff > 64] = [255, 79, 80]
    rgb[357:] //= 3
    wing = gap[:357, SIDE]
    return dict(
        ep8=round((wing.max(2) <= 8).mean().item(), 6),
        emae=round(wing.mean().item(), 4),
        p8=round((diff[:357] <= 8).mean().item(), 6),
        mae=round(gap[:357].mean().item(), 4),
    ), rgb


def raw(p, i):
    with Path(str(p) + ".bin").open("rb") as f:
        f.seek(i * PIXELS)
        a = np.frombuffer(f.read(PIXELS), dtype="uint8")
    return a.reshape(448, 640, 4)[:, :, :3]


def sensors(r, b):
    bits = ["空区", "覆盖", "直边", "窄线", "斜边"]
    flags = [
        name + side
        for x, side in [("l", "左"), ("r", "右")]
        for name, bit in zip(bits, edge(r, x))
        if bit
    ]
    score = max((v["left"] + v["right"] for v in b if secondary(v)), default=0)
    return dict(
        flags=flags,
        actor=int(any(actor(v) for v in b)),
        wing=score,
        raw=int(signal(r)),
        seq=int(r["seq"]),
        clock=int(r["clock"]),
        t=int(r["t"]),
    )


def fresh():
    notes = csv_rows(DOCS / "observations.csv")
    meta = {r["anchor"]: r for r in notes}
    frames = defaultdict(list)
    rows = []
    for j, r in enumerate(csv_rows("photos/index.csv")):
        if j % 25 == 0:
            guard()
        k = r["anchor"]
        i = int(r["i"])
        diff = int(r["delta"])
        meta[k]
        src = Path("photos", r["k"])
        f, b = metrics(str(src))[i]
        assert f["t"] == int(r["t"])
        actual = evaluate.readimg(r["v21"])
        a = raw(src, i)
        grade, plot = errors(a, actual)
        d = sensors(f, b)
        valid = int(r["valid"])
        prefix = f"new-{k}-{diff:+d}"
        frame = dict(
            a=location(r["v21"]),
            c=location(r["v0"]),
            base=location(r["v4"]),
            sim=save_image(DEST / (prefix + ".png"), a),
            err=save_image(DEST / (prefix + "-err.png"), plot),
            delta=diff,
            valid=valid,
            actual=int(r["source_t"]),
            **grade,
            **d,
        )
        frames[k].append(frame)
        refrow, refx, refthin, refdiag = evaluate.measures(actual)
        refraw = int(refrow >= 90 or refthin >= 24 or refdiag >= 47)
        rows.append(
            dict(
                anchor=k,
                delta=diff,
                valid=valid,
                t=f["t"],
                actual=r["source_t"],
                seq=f["seq"],
                clock=f["clock"],
                refrow=refrow,
                refthin=refthin,
                refdiag=refdiag,
                refraw=refraw,
                predraw=int(signal(f)),
                edge=int(trigger(f)),
                actor=d["actor"],
                wing=d["wing"],
                **grade,
                ref43=sha256(r["v0"]),
                ref4=sha256(r["v4"]),
                ref21=sha256(r["v21"]),
                offline=hashlib.sha256(a.tobytes()).hexdigest(),
            )
        )
    table("receipts/fresh.csv", rows)
    valid = [r for r in rows if r["valid"]]
    assert all(r["valid"] for r in rows if r["delta"] == 0)
    stats = summary(Counter((q["refraw"], q["predraw"]) for q in valid))
    stats.update(
        pixel=round(statistics.mean(q["ep8"] for q in valid), 6),
        mae=round(statistics.mean(q["emae"] for q in valid), 4),
        total=len(rows),
    )
    cases = []
    for k, row in meta.items():
        series = sorted(frames[k], key=lambda r: r["delta"])
        assert [r["delta"] for r in series] == list(range(-7, 8)), k
        cases.append(
            dict(
                id="new-" + k,
                name=k,
                twp=int(k.split("-")[0]),
                source="fresh",
                versions=[21],
                label=row["reason"],
                kind=row["category"],
                state=row["verdict"],
                note=row["description"],
                items={21: series},
            )
        )
    print("fresh", len(cases), stats, flush=True)
    return cases, stats


def legacy():
    sets = {
        "repeat": sources("repeat"),
        "focus": sources("focus", True),
        "replay": sources("replay"),
        "focus_replay": sources("focus_replay", True),
    }
    pix = {
        key: {(r["sample"], int(r["ver"])): r for r in csv_rows(key + "/all.csv")}
        for key in OLD
    }
    frozenset(("replay", "focus_replay"))
    refs = evaluate.refs()
    prior = csv_rows("receipts/diagnosis.csv")
    historical = {r["帧"]: r for r in csvs("v20/cases.csv")}
    path = evaluate.seq / "notes.json"
    notes = json.loads(path.read_bytes())
    rows = []
    seen = set()

    def add(s, group, versions, typ, state, title, note):
        if (s, group) in seen:
            return
        seen.add((s, group))
        d = "focus" if group == "v20" else "repeat"
        e = "focus_replay" if group == "v20" else "replay"
        n, point = map(int, s.split("-"))
        case = dict(
            id="old-" + group + "-" + s,
            name=s,
            twp=n,
            source=group,
            versions=versions,
            label=title,
            kind=typ,
            state=state,
            note=note,
            items={},
        )
        for ver in versions:
            clips = []
            for delta in range(-4, 5):
                label = f"{n}-{point + delta}"
                key = label, ver
                if key not in pix[d]:
                    continue
                if delta != 0 and abs(delta) > 1 and group in ["sensor", "motion"]:
                    continue
                real = refs[ver][label]
                classic = refs[0].get(label, Path("renewed") / (label + "_0.png"))
                before, after = versions[0], versions[-1]
                baseVer = before if ver != before else after
                source = refs[baseVer].get(label)
                pre = f"hist-{label}-v{ver}"
                warm, idx = sets[d][key]
                out = save_image(DEST / (pre + "-warm.png"), raw(warm, idx))
                entry = dict(
                    delta=delta,
                    actual=point + delta,
                    valid=int(key in pix[e]),
                    a=location(real),
                    c=location(classic) if classic.is_file() else None,
                    base=location(source) if source and baseVer != ver else None,
                    baseVer=baseVer,
                    warm=out,
                    wp=float(pix[d][key]["ep8"]),
                    wmae=float(pix[d][key]["emae"]),
                )
                if entry["valid"]:
                    p, i = sets[e][key]
                    a = raw(p, i)
                    grade, plot = errors(a, evaluate.readimg(real))
                    assert abs(grade["ep8"] - float(pix[e][key]["ep8"])) <= 0.000006, (
                        ver,
                        label,
                    )
                    entry.update(
                        sim=save_image(DEST / (pre + "-cold.png"), a),
                        err=save_image(DEST / (pre + "-err.png"), plot),
                        **grade,
                        **sensors(*getrow(sets[e], label, ver)),
                    )
                clips.append(entry)
            if not any(c["delta"] == 0 for c in clips):
                raise ValueError((s, ver, d))
            case["items"][ver] = clips
        rows.append(case)

    for j, r in enumerate(prior):
        if r["run"] != "full":
            continue
        if j % 24 == 0:
            guard()
        g = r["group"]
        s = r["sample"]
        if g == "v20":
            h = historical[s]
            add(s, g, [19, 20], "edge", "before", h["处理"], h["4:3 对照与结论"])
        elif g == "v21":
            add(s, g, [20, 21], "edge", "before", "漏边或露底", notes[s])
        elif g == "building":
            add(
                s,
                g,
                [21],
                "edge",
                "normal",
                "建筑误报",
                "楼体边界触发检测，4:3 对照和连续帧支持保留。",
            )
        elif g == "pilot":
            add(
                s,
                g,
                [4, 21],
                "actor",
                "before",
                "屏外待机",
                "对照旧宽屏和 v21。这里只统计机体子树实际改变的可见像素，离线不绘制对白文字和小头像。",
            )
        else:
            add(
                s,
                g,
                [21],
                "actor",
                "normal",
                "机体对照",
                "历史检查中作为连续入画、离场、遮挡或无孤立待机的对照。",
            )
    missed = [
        r
        for r in pix["replay"].values()
        if r["ver"] == "21"
        and any(
            int(r["ref" + k]) >= t for k, t in [("row", 90), ("thin", 24), ("diag", 47)]
        )
        != any(
            int(r["pred" + k]) >= t
            for k, t in [("row", 90), ("thin", 24), ("diag", 47)]
        )
    ]
    for r in missed:
        high = any(
            int(r["ref" + k]) >= t for k, t in [("row", 90), ("thin", 24), ("diag", 47)]
        )
        add(
            r["sample"],
            "sensor",
            [21],
            "sensor",
            "miss" if high else "extra",
            "边线漏报" if high else "边线多报",
            "历史软件渲染与从头离线模拟的单帧边线检测结果不同。这里没有将边线信号判为画面缺陷。",
        )
    print("historical", len(rows), len(missed), flush=True)
    return rows


def main():
    OUT.mkdir(exist_ok=True)
    DEST.mkdir(exist_ok=True)
    cases, stats = fresh()
    data = dict(cases=cases, stats=stats)
    data["labels"] = {
        int(r["TWP"][3:]): r["机体"] for r in csv_rows(RE1 / "weapons.csv") if r.get("机体")
    }
    if "fresh" not in sys.argv:
        data["cases"] += legacy()
    data["diag"] = csv_rows("receipts/diagnosis.csv")
    data["pixels"] = csv_rows("receipts/pixels.csv")
    data["signals"] = csv_rows("receipts/signals.csv")
    data["positions"] = csv_rows("receipts/positions.csv")
    data["normal"] = csv_rows("receipts/normal.csv")
    data["production"] = csv_rows("receipts/production-summary.csv")
    data["tolerance"] = csv_rows("receipts/tolerance.csv")
    data["weapon"] = {
        r["n"]: r["weapon"]
        for r in csv_rows("receipts/slots.csv")
        if r["selected"] == "1"
    }
    if not (OUT / "actors.js").exists():
        (OUT / "actors.js").write_text("window.ABLATION=[];\n")
    for source in (HERE / "viewer").iterdir():
        if source.suffix in {".html", ".css", ".js"}:
            shutil.copyfile(source, OUT / source.name)
    if not (OUT / "inventory.js").exists():
        (OUT / "inventory.js").write_text("window.INVENTORY=null;\n")
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    (OUT / "proof.js").write_text("window.PROOF=" + text + ";\n")
    print("cases", len(data["cases"]), len(text), flush=True)


if __name__ == "__main__":
    main()
