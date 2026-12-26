"""Collapse frame signals into consecutive events. Individual sensors are retained; none of these flags certify an art defect."""

import gzip
import io
import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

from common import guard, save
from sweep import cols_actor, cols_frame, cols_half


def groups(mask):
    x = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    return x.reshape(-1, 2)


def numbers(path, n):
    with gzip.open(path, "rb") as f:
        raw = f.read().strip().replace(b"\n", b",")
    if not raw:
        return np.empty((0, n), np.int32)
    return np.fromstring(raw, dtype=np.int32, sep=",").reshape(-1, n)


def borders(prefix, summary):
    a = numbers(prefix.with_suffix(".frames.gz"), len(cols_frame))
    assert len(a) == summary["steps"] and np.all(np.diff(a[:, 0]) == 1)
    x = a[:, 0]
    counters = {}
    issues = []
    for j, side in enumerate("LR"):
        q = {k: a[:, 4 + j * len(cols_half) + i] for i, k in enumerate(cols_half)}
        o = q["plane_strong"]
        f = q["frag_strong"]
        bottom = ((q["hole_rows"] >= 12) & (q["hole_max"] >= 2)) | (q["back"] >= 20)
        full = (o >= 64) | ((q["plane_rows"] >= 120) & (o >= 24))
        small = (
            (q["frag_kind"] >= 6)
            & (q["frag_kind"] <= 7)
            & (f >= 120)
            & (q["frag_h"] >= 224)
        )
        vert = q["peak"] >= 90
        seam = q["thin"] >= 24
        diagonal = q["diag"] >= 47
        occl = full | small
        flags = np.stack([bottom, occl, vert, seam, diagonal])
        scores = np.stack(
            [
                np.maximum(q["hole_rows"], q["back"]) * 3 + 32,
                np.where(full, o, f) + 48,
                q["peak"],
                q["thin"] * 2 + 50,
                q["diag"] * 3,
            ]
        )
        scores = np.where(flags, scores, 0)
        risk = flags.any(0)
        codes = ("mesh", "plane", "edge", "thin", "oblique")
        for tag, c in zip(codes, flags):
            counters[tag] = counters.get(tag, np.zeros(len(x), bool)) | c
        counters["any"] = counters.get("any", np.zeros(len(x), bool)) | risk
        for lo, hi in groups(risk):
            pos = np.argmax(scores[:, lo:hi])
            sensor, i = divmod(int(pos), int(hi - lo))
            i += lo
            top = "plane_" if full[i] else "frag_"
            bits = flags[:, lo:hi].any(axis=1)

            def xy(k):
                return int(q[k][i])

            r = dict(
                t=int(x[i]),
                start=int(x[lo]),
                end=int(x[hi - 1]),
                side=side,
                kind=codes[sensor],
                seq=int(a[i, 1]),
                clock=int(a[i, 2]),
                evidence=" ".join(t for t, b in zip(codes, bits) if b),
                score=int(scores[sensor, i]),
            )
            for k in (
                "peak",
                "x",
                "thin",
                "thin_x",
                "diag",
                "slope",
                "band",
                "hole_rows",
                "hole_max",
                "back",
            ):
                r[k] = xy(k)
            if occl[i]:
                for k in ("kind", "x", "rows", "strong", "tilt", "tag", "w", "h", "z"):
                    r["surface_" + k] = xy(top + k)
            issues.append(r)
    return {k: int(v.sum()) for k, v in counters.items()}, issues


def bands(p, summary):
    a = numbers(p.with_suffix(".bands.gz"), 11)
    assert len(a) == summary["steps"] and np.all(np.diff(a[:, 0]) == 1)
    result = []
    total = np.zeros(len(a), bool)
    for s, side in enumerate("LR"):
        b = a[:, 3 + 4 * s : 7 + 4 * s]
        # Fixed width transition at the original dialogue background join.
        mask = ((b[:, 2] >= 24) & (b[:, 3] >= 78 * 14)) | (b[:, 1] >= 60)
        total |= mask
        for lo, hi in groups(mask):
            i = lo + np.argmax(b[lo:hi, 2] * 2 + b[lo:hi, 1])
            result.append(
                dict(
                    start=int(a[lo, 0]),
                    end=int(a[hi - 1, 0]),
                    t=int(a[i, 0]),
                    seq=int(a[i, 1]),
                    clock=int(a[i, 2]),
                    side=side,
                    kind="hud",
                    x=int(b[i, 0]),
                    peak=int(b[i, 1]),
                    join=int(b[i, 2]),
                    score=int(b[i, 3] // 78),
                    evidence="hud",
                )
            )
    return int(total.sum()), result


def actors_array(p):
    raw = gzip.open(p.with_suffix(".actors.gz"), "rb").read()
    if not raw:
        return {}
    # The node address is the only hex column. Keep its identity for grouping.
    cols = cols_actor.copy()
    ln = raw.split(b"\n", 1)[0].count(b",") + 1
    if ln == 32:
        cols += ["tested", "approx_l", "approx_m", "approx_r"]
    assert ln == len(cols)
    a = np.loadtxt(
        io.BytesIO(raw), delimiter=",", ndmin=2, converters={3: lambda v: int(v, 16)}
    )
    assert np.isfinite(a).all()
    return dict(zip(cols, a.T))


def bodies(p):
    v = actors_array(p)
    if not v:
        return dict(actor=0, watch=0, solo=0, compared=0, updates=0), []
    x = v["x"] - 2048
    outer = v["left"] + v["right"]
    t = v["t"]
    near = (abs(x) > 320) & (v["mid"] <= np.maximum(24, outer / 8)) & (outer >= 12)
    high = (
        (outer >= 512)
        & (v["mid"] * 8 <= outer)
        & (abs(v["lx"]) >= 144)
        & (v["kind"] >= 128)
        & (v["kind"] <= 129)
        & near
    )
    side = np.where(v["left"] >= v["right"], -1, 1)
    shots = []
    touched = np.unique(v["node"][near])
    for node in touched:
        active = np.flatnonzero(v["node"] == node)
        # A node can be recycled even inside one TWP. Split when header, side,
        # role or tick continuity changes, then inspect its pre/post movement.
        cuts = (
            np.flatnonzero(
                (np.diff(t[active]) != 1)
                | (np.diff(v["tag"][active]) != 0)
                | (np.diff(v["slot"][active]) != 0)
            )
            + 1
        )
        for track in np.split(active, cuts):
            if not near[track].any():
                continue
            for dr in (-1, 1):
                for first, stop in groups(near[track] & (side[track] == dr)):
                    ids = track[first:stop]
                    best = ids[(outer[ids] + 100000 * high[ids]).argmax()]
                    old = track[max(0, first - 12) : first]
                    new = track[stop : stop + 12]
                    start, end = t[ids[0]], t[ids[-1]]
                    past = bool(np.any(v["mid"][old] >= 512))
                    future = bool(np.any(v["mid"][new] >= 512))
                    idle = (
                        len(ids) >= 6
                        and np.ptp(v["lx"][ids]) <= 3
                        and np.ptp(x[ids]) <= 5
                    )
                    fixed = abs(v["lx"][best]) < 144
                    rare = len(ids) <= 2 and not past and not future
                    active_flag = high[ids].any()
                    kind = (
                        "still"
                        if idle
                        else "blink"
                        if rare
                        else "exit"
                        if past and not future
                        else "cross"
                        if past
                        else "pan"
                        if fixed and future
                        else "entry"
                        if future
                        else "wing"
                    )
                    row = dict(
                        t=int(t[best]),
                        start=int(start),
                        end=int(end),
                        side="L" if dr < 0 else "R",
                        kind="actor",
                        motion=kind,
                        seq=int(v["seq"][best]),
                        clock=int(v["clock"][best]),
                        evidence="actor" if active_flag else "watch",
                        score=int(outer[best]),
                        pre=int(past),
                        post=int(future),
                        local=int(v["lx"][best]),
                        world=round(x[best].item(), 2),
                        center=int(v["mid"][best]),
                        node=int(v["node"][best]),
                        slot=int(v["slot"][best]),
                        tag=int(v["tag"][best]),
                        strength=int((v["wl"][best] + v["wr"][best]) / outer[best]),
                        tested=int(v["tested"][best]) if "tested" in v else 0,
                    )
                    shots.append(row)

    def frames(a):
        return len(np.unique(t[a]))

    return dict(
        actor=frames(high),
        watch=frames(near),
        solo=sum(r["motion"] == "blink" for r in shots),
        compared=int(v.get("tested", np.zeros(1)).sum()),
        updates=len(t),
    ), shots


def one(args):
    p, lower = args
    meta = json.loads(p.read_bytes())
    base = p.with_suffix("")
    k = p.stem
    q = {"n": meta["n"], "key": k, "steps": meta["steps"]}
    items = []
    if not meta.get("bottom"):
        a, edges = borders(base, meta)
        q.update(a)
        items += edges
        b, actors = bodies(base)
        q.update(b)
        items += actors
    if lower:
        dst = Path(lower) / k
        if dst.with_suffix(".bands.gz").exists():
            q["hud"], extra = bands(dst, meta)
            items += extra
    return q, items


def run(src, dest, lower=None, subset=None):
    dest = Path(dest)
    dest.mkdir(exist_ok=True, parents=True)
    todo = []
    for p in sorted(Path(src).glob("*.json")):
        if subset is not None and p.stem not in subset:
            continue
        f = dest / p.name
        if f.exists() and (
            not lower
            or "hud" in json.loads(f.read_bytes())[0]
            or not (Path(lower) / (p.stem + ".bands.gz")).exists()
        ):
            continue
        todo.append((p, lower))
    t = time.time()
    for work in todo:
        guard()
        q, items = one(work)
        save(dest / (q["key"] + ".json"), (q, items))
    print("added", len(todo), round(time.time() - t, 1), flush=True)


def load(d):
    q = []
    events = []
    for f in sorted(Path(d).glob("*.json")):
        a, b = json.loads(f.read_bytes())
        q.append(a)
        events += [dict(n=a["n"], key=a["key"]) | v for v in b]
    return q, events


def report(d):
    q, events = load(d)
    print(
        len(q),
        sum(v["steps"] for v in q),
        len(events),
        Counter(r["kind"] for r in events),
    )
    print(Counter((r["motion"], r["evidence"]) for r in events if r["kind"] == "actor"))
    print(
        "counts",
        {
            k: (sum(v.get(k, 0) for v in q), sum(v.get(k, 0) > 0 for v in q))
            for k in [
                "mesh",
                "plane",
                "edge",
                "thin",
                "oblique",
                "any",
                "actor",
                "watch",
                "hud",
            ]
        },
    )


if __name__ == "__main__":
    run(*sys.argv[1:])
    report(sys.argv[2])
