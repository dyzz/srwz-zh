"""Validate compressed mainline engine updates for the offline dashboard."""

import json
import re

import mainline_record
import match

# Relative to confirming the counterattack. -1 means no button press.
KEYS = dict(
    normal=-1,
    circle=606,
    early=91,
    opening=138,
    waiting=559,
    adjacent=605,
    cross=606,
    closing=1760,
)
SKIP = {"early", "opening", "waiting", "adjacent", "cross"}


def replay(r, version):
    edition, case = r["edition"], r["case"]

    def require(ok, why):
        if not ok:
            raise ValueError(f"{edition}/{case}: {why}")

    v = {
        k: int(n)
        for k, n in r.items()
        if k
        not in (
            "edition",
            "case",
            "stage",
            "timeline",
            "locks",
            "seed",
            "trace",
            "repeat_seed",
            "repeat_trace",
            "joined",
        )
    }
    require(
        r["stage"] == "stg_012.bin"
        and r["joined"] == version["gnu"]
        and v["checked"] == version["mw"]["checked_bytes"],
        "incorrect build",
    )
    locks = r["locks"]
    exit_at = KEYS[case] if case in SKIP else -1
    speed = 240 if case == "circle" else 0
    n = v["ticks"]
    require(
        0 < v["opened"] < v["prepare"] < v["first"] <= v["closed"] < v["map"]
        and n == v["closed"] - v["first"] + 1 == len(locks)
        and v["scenes"] == 2 * n
        and v["key"] == KEYS[case]
        and v["accepted"] == exit_at
        and v["speed"] == speed
        and v["exit_fade"] == int(case in SKIP - {"early"})
        and v["polls"] >= v["relayed"] >= 0,
        "inconsistent playback interval",
    )
    timeline = json.loads(r["timeline"])
    idx = draws = busy = 0
    world, scene = set(), set()
    last_draw = -1
    for entry in timeline:
        require(
            len(entry) == 10 and all(type(x) is int for x in entry), "invalid update"
        )
        count, op, slot, a, b, waiting, exiting, elapsed, duration, alpha = entry
        require(
            0 < count <= n - idx
            and 0 <= op <= 50
            and op != 4
            and 0 <= slot < 60
            and 0 <= a < 34
            and 0 <= b < 34
            and waiting in (0, 1)
            and exiting in (0, 1)
            and duration in (1, 15)
            and 0 <= elapsed <= duration
            and -1 <= alpha <= 128,
            "invalid script or clock",
        )
        world.add(op)
        scene.update([a, b])
        for i in range(idx, idx + count):
            frame = v["first"] + i
            accelerated = v["key"] <= frame < v["key"] + speed
            require(
                locks[i] == str(int(i % 2 == 0 and not accelerated)),
                "incorrect playback lock",
            )
            require(exiting == int(0 <= exit_at <= frame), "incorrect skip state")
            if exiting and frame > exit_at:
                busy += waiting
                require(bool(waiting) == (i != n - 1), "premature exit")
            if alpha >= 0:
                draws += 1
                last_draw = frame
        idx += count
    require(
        idx == n
        and len(world) == v["commands"]
        and len(scene) == v["scene_ops"]
        and v["busy"] == busy
        and v["draws"] == draws
        and v["last_draw"] == last_draw
        and timeline[-1][-3:] == [v["elapsed"], v["duration"], v["alpha"]]
        and int(locks[-1]) == v["lock"]
        and (exit_at > 0 or timeline[-1][1] == 48),
        "inconsistent update totals",
    )
    return dict(**v, edition=edition, case=case, timeline=timeline, locks=locks)


def report(csvrows, sp):
    data = mainline_record.report()
    # Only the animation build is a valid denominator. No gallery objects.
    baseline = {
        r["symbol"]: r["original_sha256"]
        for directory in (match.HERE, match.BATTLE, match.HERE / "animation")
        for r in match.rows(directory / "baseline.tsv")
    }
    names = {r["name"] for r in data["items"]} | set(data["spOnly"])
    if len(sp) != len(names) or names != {r["name"] for r in sp}:
        raise ValueError("incomplete SP reference set")
    for item in data["items"]:
        h = baseline[item["name"]]
        if (h == item["hashes"][0]) != (item["state"] == "identical"):
            raise ValueError("SP body hash disagreement: " + item["name"])
        item["hashes"].append(h)
    data["spOnly"] = {n: baseline[n] for n in data["spOnly"]}
    rows = csvrows("mainline.csv")
    if [(r["edition"], r["case"]) for r in rows] != [
        (k, c) for k in data["versions"] for c in KEYS
    ]:
        raise ValueError("incomplete mainline route list")
    for prefix in ("", "repeat_"):
        for field in ("seed", "trace"):
            tags = [r[prefix + field] for r in rows]
            if any(not re.fullmatch(r"[0-9a-f]{64}", v) for v in tags):
                raise ValueError("invalid " + prefix + field)
            if field == "trace" and len(set(tags)) != len(rows):
                raise ValueError("duplicate capture")
            for edition in data["versions"]:
                if (
                    field == "seed"
                    and len(
                        {r[prefix + field] for r in rows if r["edition"] == edition}
                    )
                    != 1
                ):
                    raise ValueError("inconsistent ready state")
    if any(
        r["trace"] == r["repeat_trace"] or r["seed"] == r["repeat_seed"] for r in rows
    ):
        raise ValueError("missing cold replay")
    data["runs"] = [replay(r, data["versions"][r["edition"]]) for r in rows]
    return data
