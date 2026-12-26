"""Check the SP width investigation receipts without a game or emulator."""

from collections import Counter
from hashlib import sha256
import csv

import choice_build
from track_report import DOC, require


def sites(rows):
    entries = {}
    for k in choice_build.ED:
        layout = {r["symbol"]: r for r in choice_build.settings(k)[0]}
        for r in rows:
            if r["edition"] != k:
                continue
            name = r["owner"]
            point = entries.setdefault(
                r["site"], dict(version=r["version"], owner=name)
            )
            require(
                point["owner"] == name
                and point["version"] == r["version"]
                and k not in point,
                "duplicate width site",
            )
            pc = int(r["pc"], 0)
            if name:
                start = layout[name]
                require(
                    0
                    <= int(r["offset"], 0)
                    == pc - int(start["address"], 0)
                    <= int(start["size"]) - 8,
                    "width function offset",
                )
            else:
                require(
                    r["site"] in ("hud_submit", "display_output"), "unknown outer site"
                )
            point[k] = r["pc"]
    require(
        len(entries) == 12
        and all(set(choice_build.ED) <= r.keys() for r in entries.values()),
        "missing width site",
    )
    return entries


def nodes(read):
    counts = Counter()
    keys = {(r["archive"], int(r["index"])): r for r in read("key-streams.csv")}
    expected = Counter()
    for r in read("wide-nodes.csv"):
        key = (r["archive"], int(r["index"]))
        s = keys.pop(key)
        for i, role in enumerate(("actor", "shadow")):
            row = {
                k.split("_")[1]: int(n)
                for k, n in r.items()
                if k.startswith(role + "_")
            }
            require(
                sum(row.values())
                == sum(int(s["type" + str(128 + 2 * i + j)]) for j in range(2)),
                "key-stream coverage",
            )
            if key[0] == "TWP":
                counts.update(row)
                expected[key[1], role] = row["switch"]
    require(
        not any(
            int(r["type" + str(k)]) for r in keys.values() for k in range(128, 132)
        ),
        "omitted tracks",
    )
    switches = {}
    actual = Counter()
    for r in read("wide-switches.csv"):
        twp = int(r["index"])
        role = {"128": "actor", "130": "shadow"}[r["kind"]]
        actual[twp, role] += 1
        pairs = [tuple(map(int, f.split("/"))) for f in r["time_flag"].split()]
        require(
            r["archive"] == "TWP"
            and r["referenced"] == "1"
            and len(pairs) > 1
            and all(
                a[0] < b[0] and {a[1], b[1]} == {0, 1} for a, b in zip(pairs, pairs[1:])
            ),
            "switch sequence",
        )
        key = (twp, r["offset"])
        require(key not in switches, "duplicate switch")
        switches[key] = dict(
            twp=twp,
            offset=r["offset"],
            role=role,
            bank=int(r["bank"]),
            sequence=int(r["sequence"]),
            node=int(r["node"]),
            events=pairs,
        )
    require(+actual == +expected, "mixed tracks")
    return dict(counts), switches


def replay(read, build, switches):
    examples = {}
    for r in read("wide-routes.csv"):
        require(
            r["joined"] == build["gnu"]
            and int(r["checked"]) == build["mw"]["checked_bytes"],
            "different battle build",
        )
        v = {
            k: int(r[k])
            for k in "twp v4 v21 shift paired scene changed wing wing_frames switches ended".split()
        }
        require(
            0
            < v["wing_frames"]
            <= v["wing"]
            <= v["scene"]
            <= v["paired"]
            == min(v["v4"], v["v21"])
            and 0 <= v["changed"] <= v["paired"] - v["scene"],
            "route counts",
        )
        require(v["twp"] not in examples, "duplicate route")
        examples[v["twp"]] = dict(v, changes=[])
    for r in read("wide-transitions.csv"):
        twp = int(r["twp"])
        n = switches[twp, r["offset"]]
        v = examples[twp]
        p = {
            k: int(r[k])
            for k in "bank sequence node time scene v4 v21 local0 local1".split()
        }
        p.update({k: float(r[k]) for k in ("raw0", "raw1", "x0", "x1")})
        require(
            all(n[k] == p[k] for k in ("bank", "node", "sequence"))
            and (p["time"], p["scene"]) in n["events"][1:]
            and p["v21"] - p["v4"] == v["shift"]
            and 0 < p["v21"] <= v["ended"]
            and (r["kind"] == "128") == (n["role"] == "actor"),
            "unexpected switch",
        )
        v["changes"].append(dict(p, role=n["role"], offset=n["offset"]))
    require(
        all(len(v["changes"]) == v["switches"] for v in examples.values()),
        "missing transition",
    )
    return list(examples.values())


def report(read, build):
    ref = DOC.parent / "battle-wide-sp-v21" / "weapons.csv"
    receipt = sha256()
    for name in ("nodes", "routes", "sites", "switches", "transitions"):
        receipt.update((DOC / f"wide-{name}.csv").read_bytes())
    receipt.update(ref.read_bytes())
    require(
        receipt.hexdigest()
        == "cab24ce7cf5cd2aba71c6e967867bba3be51e256603985e32e8e5115e145357d",
        "width audit changed",
    )
    with ref.open(encoding="utf-8-sig") as f:
        weapons = {int(r["TWP"][3:]): r for r in csv.DictReader(f)}
    mapped = {i for i, r in weapons.items() if r["状态"] not in ("空块", "无武器映射")}
    sampled = {i for i in mapped if weapons[i]["状态"] in ("v20 已抽样", "本轮核验")}
    totals, switches = nodes(read)
    mixed = sorted({n["twp"] for n in switches.values()})
    require(set(mixed) <= mapped, "unmapped TWP")
    return dict(
        sites=sites(read("wide-sites.csv")),
        mapped=len(mapped),
        sampled=len(sampled),
        totals=totals,
        scripts=[
            dict(
                twp=i,
                name=weapons[i]["机体"],
                sampled=i in sampled,
                nodes=[n for n in switches.values() if n["twp"] == i],
            )
            for i in mixed
        ],
        runs=replay(read, build, switches),
    )
