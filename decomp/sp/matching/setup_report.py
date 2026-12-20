"""Validate the ordinary battle input/output ledger without a game image."""

import json
import re

import setup_record

CASES = {
    "original": ("counter",),
    "best": ("counter",),
    "sp": (
        "counter",
        "split",
        "evasion",
        "defend",
        "evade",
        "glomar",
        "baldios",
        "rocket",
        "cover",
        "guard",
    ),
}


def route(r, version, names, *, player=False):
    key = r["edition"]

    def require(ok, where):
        if not ok:
            raise ValueError(f"{key}/{r['case']}: {where}")

    for name in (
        "seed",
        "trace",
        "repeat_seed",
        "repeat_trace",
        "context_sha",
        "work_sha",
        "events_sha",
        "repeat_events_sha",
    ):
        require(re.fullmatch("[0-9a-f]{64}", r[name]), name)
    require(r["seed"] != r["repeat_seed"], "same seed reused")
    require(r["events_sha"] == r["repeat_events_sha"], "different replay")
    require(r["joined"] == version["gnu"], "wrong setup build")
    v = {
        k: int(r[k])
        for k in (
            "stage",
            "begin",
            "finish",
            "open",
            "start",
            "tick",
            "mode",
            "sequence",
            "cue",
            "side",
            "services",
            "context",
            "checked",
        )
    }
    sp = key == "sp"
    require(
        v["checked"] == version["mw"]["checked_bytes"]
        and v["context"] == (4296 if sp else 4256),
        "range size",
    )
    require(
        v["begin"] == v["finish"] == 9 < v["open"] < v["start"] <= v["tick"] <= 102,
        "timing",
    )
    require(
        (v["stage"], v["mode"], v["sequence"], v["cue"], v["side"])
        == ((18, 1, 1, 13, int(not player)) if sp else (15, 0, 1, 12, 1)),
        "playback mode",
    )
    teams, turns, counts = (json.loads(r[k]) for k in ("teams", "turns", "counts"))
    require(
        len(teams) == 2 and 1 <= len(turns) <= 3 and v["services"] > 0, "battle shape"
    )
    require(
        counts.keys() <= names
        and all(type(n) is int and n > 0 for n in counts.values()),
        "unrecognized setup function",
    )
    for name in (
        "begin_battle_setup",
        "prepare_animation",
        "build_teams",
        "gather_members",
        "configure_playback",
    ):
        require(counts.get(name) == 1, name)
    for name in (
        "build_action",
        "clear_work",
        "collect_split_sources",
        "collect_split_hits",
        "collect_sources",
        "collect_hits",
    ):
        require(counts.get(name) == len(turns), name)
    for team in teams:
        require(
            0 <= team["x"] < 44
            and 0 <= team["y"] < 256
            and 0 <= team["tile"] < 256
            and 0 <= team["background"] < 256
            and team["layer"] in (0, 1, 2)
            and team["flags"] == int(not team["forced"] and team["layer"] != 0),
            "background selection",
        )
        require(1 <= len(team["actors"]) <= 8, "squad")
        for a in team["actors"]:
            require(
                0 <= a["unit"] and 0 < a["hp"] and 1 <= len(a["faces"]) <= 7, "actor"
            )
    slots = empty = split = 0
    for i, turn in enumerate(turns):
        side = turn["side"]
        require(side in (0, 1) and (i or side == v["side"]), "presentation order")
        length = sum(bool(int(f, 0) & 0x8000) for f in turn["flags"])
        require(
            length == len(turn["split"]) == len(turn["separate"]) <= 2
            and len(turn["hits"]) <= 3
            and len(turn["sources"]) <= 4,
            "action layout",
        )
        split += length
        for src in turn["sources"] + turn["split"]:
            require(
                len(src) == 4 and 0 <= src[0] < len(teams[side]["actors"]),
                "source member",
            )
        for dst in turn["hits"] + turn["separate"]:
            require(
                len(dst) == 6
                and 0 <= dst[0] < len(teams[1 - side]["actors"])
                and dst[5] in (0, 1)
                and dst[1] >= 0,
                "target member",
            )
            if dst[5]:
                require(dst[1:5] == [0] * 4 and turn["skip"] == 1, "covered member")
                empty += 1
            slots += 1
    require(
        counts.get("no_target", 0) == empty
        and counts["fill_target"] == counts["reset_outcome"] == slots - empty
        and counts.get("source_kind", 0) == split,
        "target writes",
    )
    return dict(
        edition=key,
        case=r["case"],
        **v,
        teams=teams,
        turns=turns,
        counts=counts,
        context_sha=r["context_sha"],
    )


def report(csvrows, sp):
    data = setup_record.report()
    names = {r["name"] for r in data["items"]}
    if (
        names & {r["name"] for r in sp}
        or len(sp) + len(names) != data["versions"]["sp"]["mw"]["functions"]
    ):
        raise ValueError("setup/playback boundary")
    rows = csvrows("map-setup.csv")
    if [(r["edition"], r["case"]) for r in rows] != [
        (k, c) for k in CASES for c in CASES[k]
    ]:
        raise ValueError("incomplete map setup captures")
    if len({r[p + "seed"] for r in rows for p in ("", "repeat_")}) != 2 * len(rows):
        raise ValueError("reused seed")
    if len({r["events_sha"] for r in rows}) != len(rows):
        raise ValueError("same events across cases")
    for earlier in csvrows("mainline.csv"):
        if earlier["case"] != "normal":
            continue
        current = next(r for r in rows if r["edition"] == earlier["edition"])
        if (current["open"], current["tick"]) != (
            earlier["opened"],
            earlier["first"],
        ) or {current["seed"], current["repeat_seed"]} != {
            earlier["seed"],
            earlier["repeat_seed"],
        }:
            raise ValueError("playback and preparation evidence disagree")
    runs = [route(r, data["versions"][r["edition"]], names) for r in rows]
    if set().union(*(r["counts"] for r in runs)) != names:
        raise ValueError("missing setup entries")
    if any(runs[0][field] != runs[1][field] for field in ("teams", "turns", "counts")):
        raise ValueError("different mainline results")
    cases = {r["case"]: r for r in runs if r["edition"] == "sp"}
    if [cases[c]["turns"][0]["hits"][0][1] for c in ("evasion", "defend", "evade")] != [
        2350,
        1410,
        0,
    ]:
        raise ValueError("reaction comparison")
    if any(cases[c]["teams"] != cases["evasion"]["teams"] for c in ("defend", "evade")):
        raise ValueError("not the same reaction encounter")
    if [
        (h[1], h[5]) for c in ("cover", "guard") for h in cases[c]["turns"][0]["hits"]
    ] != [(3254, 0), (0, 1), (1827, 0)] or cases["guard"]["counts"].keys() != names:
        raise ValueError("cover comparison")
    data["runs"] = runs
    return data
