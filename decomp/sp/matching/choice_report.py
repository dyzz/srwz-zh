"""Connect the RE1-W shared-callee census and player-side captures to RE1-V."""

from collections import Counter
import json

import choice_record
import setup_report

PLAYER = ("tri", "center", "wide", "triple")


def check_formations(cases):
    for i, name in enumerate(PLAYER):
        r = cases[name]
        a = r["turns"][0]
        own, other = r["teams"]
        if (own["key"], other["key"]) != (i % 3, 2) or not r["side"] == a["side"] == 0:
            raise ValueError("player formation or side")
        if [len(a[k]) for k in ("sources", "hits", "split", "separate")] != (
            [1, 1, 0, 0] if i == 0 else [3, 3, 0, 0] if i == 3 else [1, 1, 2, 2]
        ):
            raise ValueError("unexpected action grouping")
        active = [h[0] for h in a["hits"] + a["separate"]]
        if len(set(active)) != (3 if i in (2, 3) else 1):
            raise ValueError("target fan-out")
        if a["triple"] != int(i == 3):
            raise ValueError("TRI weapon flag")
        if i < 3:
            if (
                own["actors"] != cases["tri"]["teams"][0]["actors"]
                or a["sources"] != cases["tri"]["turns"][0]["sources"]
            ):
                raise ValueError("formation comparison changed weapon")
        elif [s[3] for s in a["sources"]] != [2, 1, 2]:
            raise ValueError("TRI weapon slots")


def report(csvrows, base, sp):
    data = choice_record.report()
    names = {r["name"] for r in base["items"]} | {r["name"] for r in data["items"]}
    total = names | {r["name"] for r in sp}
    if len(total) != data["versions"]["sp"]["mw"]["functions"]:
        raise ValueError("overlapping animation functions")
    previous = csvrows("map-setup.csv")
    rows = csvrows("choices.csv")
    keys = [(r["edition"], r["case"]) for r in previous] + [("sp", n) for n in PLAYER]
    if keys != [(r["edition"], r["case"]) for r in rows]:
        raise ValueError("missing ordinary battle")
    if len({r[p + "seed"] for r in rows for p in ("", "repeat_")}) != len(
        rows
    ) * 2 or len({r["events_sha"] for r in rows}) != len(rows):
        raise ValueError("duplicate captures")
    samples = []
    for j, r in enumerate(rows):
        player = r["case"] in PLAYER
        checked = setup_report.route(
            r, data["versions"][r["edition"]], names, player=player
        )
        observed = json.loads(r["helpers"])
        counts = Counter(o["name"] for o in observed)
        if counts != {
            n: c for n, c in checked["counts"].items() if n in choice_record.UNITS
        }:
            raise ValueError("weapon calls")
        for o in observed:
            if o["name"] == "choose_form" and (o["slot"] != 0 or o["examined"] != [4]):
                raise ValueError("weapon scan")
        checked["helpers"] = observed
        if not player:
            old = previous[j]
            for name in (
                "teams",
                "turns",
                "context_sha",
                "work_sha",
                "begin",
                "finish",
                "open",
                "start",
                "tick",
                "seed",
                "repeat_seed",
            ):
                if r[name] != old[name]:
                    raise ValueError("RE1-V comparison: " + name)
            old_counts = json.loads(old["counts"])
            if checked["counts"] != {**old_counts, **counts}:
                raise ValueError("changed entry counts")
        samples.append(checked)
    check_formations({r["case"]: r for r in samples if r["edition"] == "sp"})
    if any(set(r["owners"].split()) - total for r in data["services"]):
        raise ValueError("unknown caller")
    # The same three sites now resolve to real local definitions. Keep one edge per site.
    replacements = {r["symbol"] for r in data["calls"] if r["scope"] == "local"}
    data["calls"] = [
        r for r in base["calls"] if r["symbol"] not in replacements
    ] + data["calls"]
    data["items"] = base["items"] + data["items"]
    data["shared"] = dict(Counter(f["state"] for f in data["items"]))
    data["runs"] = samples
    data["crew"] = base["crew"]
    data["added"] = len(replacements)
    return data
