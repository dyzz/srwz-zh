"""Cross-check the offline key, theatre and viewer receipts used by the SP page."""

from collections import Counter
from hashlib import sha256
from itertools import groupby
from pathlib import Path

DOC = Path(__file__).resolve().parents[2] / "docs/battle-wide-re1"

ARCHIVES = {"TWP": 1263, "TRB": 338, "TCI": 171, "TICI": 229, "TBA": 11, "TRICMN": 5}
COLUMNS = "blocks groups emptyGroups items sequences referenced nodes views maxNodes depth keys maxCommands overEight type128 type129 type130 type131 type132 type133 commands".split()


def require(condition, description):
    if not condition:
        raise ValueError(description)


def numbers(row):
    return {
        k: int(v, 10)
        if v and v.lstrip("-").isdigit() and k not in ("case", "tags", "replay")
        else v
        for k, v in row.items()
    }


def scripts(rows):
    output = {name: [] for name in ARCHIVES}
    for r in rows:
        group = output[r["archive"]]
        require(len(group) == int(r["index"]), "script index")
        item = {k: int(r[k]) for k in COLUMNS}
        require(
            min(item.values()) >= 0
            and item["emptyGroups"] <= item["groups"]
            and item["referenced"] <= item["sequences"] <= item["nodes"]
            and item["nodes"] + item["views"] <= item["keys"]
            and item["maxNodes"] <= 255
            and item["maxCommands"] <= 127
            and (item["maxCommands"] > 8) == bool(item["overEight"])
            and len(bytes.fromhex(r["replay"]))
            == len(bytes.fromhex(r["source"]))
            == 32,
            "invalid key-stream totals",
        )
        codes = [
            tuple(map(int, pair.split(":")))
            for pair in r["codes"].split()
            if pair != "-"
        ]
        require(sum(n for _, n in codes) == item["commands"], "key command count")
        group.append([*item.values(), codes])
    require({k: len(v) for k, v in output.items()} == ARCHIVES, "archive slots")
    return dict(columns=COLUMNS + ["codes"], archives=output)


def viewer(rows, attached, cues, inventory):
    by_case = {}
    calls = next(f for f in inventory if f["pc"] == "0x3057b0")["calls"]
    sites = {
        hex(0x3057B0 + offset)
        for pc, offset, op in calls
        if pc == "0x2f1bf0" and op == "jal"
    }
    for row in rows:
        item = numbers(row)
        name = row["case"]
        require(
            name not in by_case
            and item["checked"] == 193873
            and (item["disc"], item["changed"])
            == (("jp", 0) if name == "jp" else ("v4", 11))
            and len(bytes.fromhex(row["replay"])) == 32,
            "ordinary viewer build",
        )
        by_case[name] = dict(item, bindings=[], dialogue=[])
    require(
        list(by_case) == ["jp", "201", "349", "471", "479", "601", "650", "721", "878"],
        "viewer cases",
    )
    for row in attached:
        item = numbers(row)
        case = by_case[item["case"]]
        tags = bytes.fromhex(row["tags"])
        require(
            item["kind"] in (128, 129, 130)
            and item["valid"] == 1
            and 0 <= item["parent"] < item["node"] < case["maxSize"]
            and 0 < item["depth"] <= case["depth"]
            and 0 <= item["frame"] < case["returned"]
            and len(tags) == 8
            and tags[3] < 2
            and tags[0] < 4,
            "node attachment",
        )
        case["bindings"].append(item)
    for key, group in groupby(
        map(numbers, cues), lambda r: (r["case"], r["frame"], r["turn"])
    ):
        requests = list(group)
        require(
            [q["request"] for q in requests] == list(range(len(requests)))
            and all(q["site"] in sites and q["result"] in (0, 1) for q in requests)
            and any(q["role"] == 2 and q["id"] == 25 for q in requests)
            and requests[-1]["role"] == 3,
            "command 24 requests",
        )
        by_case[key[0]]["dialogue"].append(requests)
    for case in by_case.values():
        count = Counter(r["kind"] for r in case["bindings"])
        require(
            all(count[k] == case["type" + str(k)] for k in range(128, 132)),
            "bound node types",
        )
        lines = case["dialogue"]
        require(
            len(lines) == case["commands"]
            and sum(line[0]["triple"] for line in lines) == case["triple"]
            and sum(map(len, lines)) == case["requests"]
            and sum(q["result"] for line in lines for q in line) == case["misses"],
            "cue receipt",
        )
    return list(by_case.values())


def theatre(rows, arguments):
    groups = {}
    for r in rows:
        item = numbers(r)
        require(
            len(bytes.fromhex(r["replay"])) == 32
            and 0 < item["matched"] <= item["parts"]
            and item["case"] not in groups,
            "theatre sample",
        )
        groups[item["case"]] = dict(item, examples=[])
    for r in arguments:
        item = numbers(r)
        group = groups[item["case"]]
        require(
            item["twp"] == group["twp"]
            and item["parent"] < item["node"]
            and not int(item["offset"], 0) % 4,
            "TWP record",
        )
        if item["kind"] == 129:
            require(
                item["valid"] == 1
                and item["side"] in (0, 1)
                and item["x"] == (-1 if item["side"] else 1) * item["sourceX"],
                "actor reflection",
            )
        else:
            require(
                item["kind"] == 131 and min(item["w"], item["h"]) > 0,
                "inline dimensions",
            )
        group["examples"].append(item)
    require(
        all(len(r["examples"]) == r["verified"] for r in groups.values()),
        "argument count",
    )
    return list(groups.values())


def report(read, inventory):
    receipt = sha256()
    for name in (
        "bindings",
        "attachments",
        "cue-requests",
        "key-cases",
        "key-arguments",
        "key-streams",
    ):
        receipt.update(sha256((DOC / (name + ".csv")).read_bytes()).digest())
    require(
        receipt.hexdigest()
        == "6a604970a9fa2221e0794f5a47db21f91652e08f935989af17220589852d896a",
        "RE1-S replay receipts changed",
    )
    return dict(
        **scripts(read("key-streams.csv")),
        viewer=viewer(
            read("bindings.csv"),
            read("attachments.csv"),
            read("cue-requests.csv"),
            inventory,
        ),
        theatre=theatre(read("key-cases.csv"), read("key-arguments.csv")),
    )
