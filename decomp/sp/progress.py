"""Build an offline battle animation report. No game or emulator required."""

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "matching"))
import animation_record  # noqa: E402
import edition_report  # noqa: E402
import setup_report  # noqa: E402
import choice_report  # noqa: E402
import completion  # noqa: E402
import match  # noqa: E402
import track_report  # noqa: E402
import wide_report  # noqa: E402
from core_graph import CORE, CORE_SHA256, VIEW_CORNERS, VIEW_ROWS  # noqa: E402
from queue_graph import QUEUE, SCRIPTS, POSITION_BASE, source_requests  # noqa: E402
from record import B, M, checked_rows, source_hash  # noqa: E402

DOC = match.ROOT / "docs/battle-wide-re1"
PAGE_DATA = ROOT / "progress-data.js"
WINDOWS = {"main": (0x100000, 0x44FD30), "core": CORE}
LOAD_SIZE = 0x3CAD80
# Address ranges for navigation, not a claim about the original source files.
GROUPS = {
    0x2E8CF0: "绘制队列与战斗入口",
    0x2E9F40: "战斗上下文与对象池",
    0x2EFB80: "演出队列与资源管理",
    0x2F3C70: "动画序列与图元绘制",
    0x2FD710: "播放控制、头像与图层",
    0x301760: "遮罩与雾层",
    0x301E10: "机体与运动",
    0x303240: "场景与特写",
    0x306C60: "影子与战斗信息框",
    0x307D10: "世界脚本与战斗主循环",
}


def csvrows(name):
    with (DOC / name).open() as f:
        return list(csv.DictReader(f))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def inventory(layout, file):
    records = sorted(
        match.rows(M / file) + match.rows(B / file), key=lambda r: int(r["address"], 0)
    )
    checked_rows(layout, records, [])
    end = 0
    for row in records:
        start = int(row["address"], 0)
        end0 = start + int(row["size"])
        require(
            end <= start < end0 <= 0x100000 + LOAD_SIZE, "invalid or overlapping range"
        )
        end = end0
    return records


def source(row, extra):
    base = B if extra else M
    paths = [
        x
        for x in (base / (row["unit"] + ".c"), base / (row["unit"] + ".cpp"))
        if x.is_file()
    ]
    require(len(paths) == 1, "invalid source unit " + row["unit"])
    return paths[0].relative_to(ROOT).as_posix()


def platform_functions(functions, inventory, counts):
    """Classify functions using the explicit EE/VU helper header separately."""
    sizes = {r["pc"]: r["size"] for r in inventory}
    for pc, count in counts.items():
        require(pc in sizes and 0 < count <= sizes[pc] // 4, "invalid COP2 count")
    kinds = {}
    seen = {}
    for fn in functions:
        if not fn["core"]:
            continue
        pc, path = fn["pc"], fn["src"]
        if path not in seen:
            code = (ROOT / path).read_text()
            seen[path] = '#include "ee_math.h"' in code
        if seen[path]:
            kinds[pc] = "VU0" if pc in counts else "EE"
        require(pc not in counts or pc in kinds, "unclassified COP2 code " + pc)
    return kinds


def battle_inventory(code, stages, info):
    path = B / "core.tsv"
    require(
        hashlib.sha256(path.read_bytes()).hexdigest() == info["core_sha256"],
        "stale battle function inventory",
    )
    entries = match.rows(path)
    definitions = {
        r["address"]: r for r in code if CORE[0] <= int(r["address"], 0) < CORE[1]
    }
    world = {r["entry"]: str(r["op"]) for r in stages}
    require(set(GROUPS) <= {int(r["address"], 0) for r in entries}, "group boundary")
    cursor = CORE[0]
    inventory = []
    scene_ops = []
    for r in entries:
        pc, n = r["address"], int(r["size"])
        require(int(pc, 0) == cursor and n >= 8 and not n % 4, "function extent")
        require(int(r["direct"]) or int(r["phase"]), "unreferenced entry")
        f = definitions.pop(pc, None)
        require(
            f is not None
            and f["size"] == r["size"]
            and f["original_sha256"] == r["original_sha256"],
            "battle function digest " + pc,
        )
        require(r["world"] == world.pop(pc, ""), "world handler " + pc)
        scene = list(map(int, r["scene"].split(","))) if r["scene"] else []
        scene_ops.extend(scene)
        inventory.append(dict(pc=pc, size=n, scene=scene, phase=int(r["phase"])))
        cursor = (cursor + n + 15) & ~15
    require(cursor == CORE[1] and not definitions and not world, "battle coverage")
    require(sorted(scene_ops) == list(range(34)), "scene command coverage")
    path = B / "calls.tsv"
    require(
        hashlib.sha256(path.read_bytes()).hexdigest() == info["calls_sha256"],
        "stale battle calls",
    )
    add_calls(entries, inventory, match.rows(path))
    return inventory


def battle_window(inventory, info, spans, mutants):
    lo, hi = CORE
    body = sum(f["size"] for f in inventory)
    proof = dict(
        start=hex(lo),
        end=hex(hi),
        size=hi - lo,
        functions=len(inventory),
        body=body,
        padding=hi - lo - body,
        gaps=sum(f["size"] % 16 != 0 for f in inventory),
        sha256=CORE_SHA256,
    )
    require(info["window"] == proof, "whole battle window")
    require(
        [match.span_bounds(g) for g in spans].count(CORE) == 1, "split battle section"
    )
    for name in ("boundary", "negative"):
        digest = hashlib.sha256((B / (name + ".tsv")).read_bytes()).hexdigest()
        require(digest == info[name + "_sha256"], "stale " + name)
    changes = {int(r["address"], 0) for r in mutants}
    require(
        len(changes) == len(mutants)
        and all(" DIFF " + r["address"] + " " in r["diagnostic"] for r in mutants),
        "duplicate or unlocated mutation",
    )
    for f in inventory:
        start = int(f["pc"], 0)
        end = start + f["size"]
        require(any(start <= pc < end for pc in changes), "missing body mutation")
        if end % 16:
            require(((end + 15) & ~15) - 1 in changes, "missing padding mutation")
    sites = match.rows(B / "boundary.tsv")
    bodies = {f["pc"]: f for f in inventory}
    inward = Counter()
    outward = {}
    last = 0
    for r in sites:
        entry = r["entry"]
        pc, target = int(r["site"], 0), int(r["target"], 0)
        require(
            entry in bodies
            and r["op"] in ("j", "jal")
            and last < pc
            and not pc % 4
            and not target % 4,
            "boundary call site",
        )
        last = pc
        if r["direction"] == "in":
            require(
                not lo <= pc < hi and r["target"] == entry and r["symbol"] == "-",
                "invalid battle entry",
            )
            inward[entry] += 1
        else:
            offset = pc - int(entry, 0)
            require(
                r["direction"] == "out"
                and 0 <= offset <= bodies[entry]["size"] - 8
                and not lo <= target < hi
                and r["symbol"] != "-"
                and outward.setdefault(target, r["symbol"]) == r["symbol"],
                "invalid battle dependency",
            )
    require(
        all(inward[f["pc"]] == f["outside"] for f in inventory),
        "inbound call totals",
    )
    # One indirect call in battle_drive. Its targets are writes to the
    # phase callback, checked against the original program by core_graph.
    graph = {k: {call[0] for call in f["calls"]} for k, f in bodies.items()}
    graph["0x2e9ee0"].update(f["pc"] for f in inventory if f["phase"])
    reach = {}
    visited = set()
    for root in sorted(inward):
        todo, seen = [root], set()
        while todo:
            pc = todo.pop()
            if pc not in seen:
                seen.add(pc)
                todo.extend(graph[pc])
        reach[root] = len(seen)
        visited |= seen
    require(visited == bodies.keys(), "battle function detached from all entries")
    return dict(
        sites=sites,
        roots=reach,
        external=len(outward),
        mutations=sum(lo <= pc < hi for pc in changes),
    )


def actor_dispatch(inventory, info):
    path = B / "actor-states.tsv"
    require(
        hashlib.sha256(path.read_bytes()).hexdigest() == info["actor_sha256"],
        "stale actor dispatch",
    )
    states = match.rows(path)
    require([int(r["state"]) for r in states] == list(range(8)), "actor state IDs")
    tick = next(f for f in inventory if f["pc"] == "0x303130")
    calls = {
        hex(0x303130 + offset): pc for pc, offset, op in tick["calls"] if op == "jal"
    }
    require(
        len(calls) == 7
        and len({r["label"] for r in states}) == 7
        and states[1]["label"] == states[4]["label"],
        "actor state aliases",
    )
    for r in states:
        require(calls.get(r["label"]) == r["entry"], "actor state call")
    return states


def child_dispatch(inventory, info):
    path = B / "child-routes.tsv"
    require(
        hashlib.sha256(path.read_bytes()).hexdigest() == info["child_sha256"],
        "stale child dispatch",
    )
    rows = match.rows(path)
    require(
        [r["types"] for r in rows]
        == ["128,129", "1", "133", "130,131", "132", "default"],
        "child paths",
    )
    tick = next(f for f in inventory if f["pc"] == "0x300800")
    calls = {
        hex(0x300800 + offset)
        for pc, offset, op in tick["calls"]
        if op == "jal" and pc == "0x2f4c20"
    }
    start = 0x300800
    for r in rows:
        entry = int(r["entry"], 0)
        require(start < entry < 0x300800 + tick["size"], "unordered child labels")
        if r["types"] == "133":
            require(not r["parent"] and not r["scene"], "dialogue matrix")
        else:
            for field in ("scene", "parent"):
                site = r[field]
                require(site in calls and int(site, 0) > entry, "child matrix call")
                calls.remove(site)
        start = int(r["parent"], 0) if r["parent"] else entry
    require(not calls, "unassigned child matrix calls")
    return rows


def view_layouts(info):
    path = B / "view-layouts.tsv"
    require(
        hashlib.sha256(path.read_bytes()).hexdigest() == info["view_sha256"],
        "stale view table",
    )
    views = match.rows(path)
    require(len(views) == 5, "view table size")
    for i, view in enumerate(views):
        require(
            int(view["index"]) == i
            and int(view["row"], 0) == VIEW_ROWS + i * 32
            and int(view["corners"], 0) == VIEW_CORNERS + min(i, 2) * 64,
            "view row mismatch",
        )
        for key in ("index", "left", "right", "top", "bottom", "anchor"):
            view[key] = int(view[key])
        for key in ("shift", "scale", "depth", "x0", "x1", "y0", "y1"):
            view[key] = float(view[key])
    return views


def add_calls(entries, inventory, calls):
    by_pc = {row["pc"]: row for row in inventory}
    tails = {e["address"] for e in entries if e["exit"] == "tail"}
    for entry in entries:
        by_pc[entry["address"]].update(calls=[], outside=int(entry["direct"]))
    last = 0
    for c in calls:
        source, target, op = c["owner"], c["target"], c["op"]
        require(source in by_pc and target in by_pc, "unknown call endpoint")
        pc, addr = int(c["site"], 0), int(source, 0)
        offset = pc - addr
        caller, callee = by_pc[source], by_pc[target]
        require(
            0 <= offset <= caller["size"] - 8 and not pc % 4 and pc > last,
            "misplaced or duplicate call",
        )
        require(
            op == "jal"
            or (op == "j" and source in tails and offset + 8 == caller["size"]),
            "bad tail transfer",
        )
        last = pc
        callee["outside"] -= 1
        require(callee["outside"] >= 0, "bad caller count")
        caller["calls"].append([target, offset, op])


def queue_data(info, functions, inventory):
    """Check every call site and independently count C requests per function."""
    path = B / "queues.tsv"
    require(
        hashlib.sha256(path.read_bytes()).hexdigest() == info["queue_sha256"],
        "stale queues",
    )
    sites = [
        (f["pc"], hex(int(f["pc"], 0) + offset))
        for f in inventory
        for to, offset, op in f["calls"]
        if to == hex(QUEUE) and op == "jal"
    ]
    records = match.rows(path)
    require(
        sites and sites == [(r["owner"], r["site"]) for r in records], "queue sites"
    )
    callers = {f["pc"]: f for f in functions}
    counts = Counter()
    for r in records:
        for k in ("displacement", "code", "bytes"):
            r[k] = int(r[k])
        require(
            r["owner"] in callers
            and r["bytes"] in (0, 8)
            and SCRIPTS.get(r["displacement"]) == r["queue"],
            "queue arguments",
        )
        for name in ("code_pc", "size_pc", "pointer"):
            offset = int(r[name], 0) - int(r["owner"], 0)
            require(
                0 <= offset < callers[r["owner"]]["size"] and not offset % 4,
                "misplaced queue argument",
            )
        counts[r["owner"], r["queue"], r["code"], r["bytes"]] += 1
    source_counts = Counter()
    for pc in sorted({r["owner"] for r in records}):
        src = (ROOT / callers[pc]["src"]).read_text()
        marker = f"/* {int(pc, 0):08X} */"
        for kind, code, size in source_requests(src, marker):
            source_counts[pc, kind, code, size] += 1
    require(counts == source_counts, "C and EE queues differ")
    return records


def position_data(info):
    path = B / "positions.tsv"
    require(
        hashlib.sha256(path.read_bytes()).hexdigest() == info["position_sha256"],
        "stale positions",
    )
    rows = match.rows(path)
    require(len(rows) == 12, "position row count")
    for i, row in enumerate(rows):
        row["index"] = int(row["index"])
        require(
            row["index"] == i and int(row["address"], 0) == POSITION_BASE + i * 16,
            "bad position row",
        )
        for field in ("x", "y", "z", "scale"):
            row[field] = float(row[field])
    return rows


def runtime(cases, stages):
    keys = [r["case"] for r in cases]
    require(
        len(set(keys)) == len(keys) > 0 and {"jp", "jp-start", "jp-cross"} <= set(keys),
        "missing routes",
    )
    require(
        [int(r["op"]) for r in stages] == [n for n in range(51) if n != 4],
        "stage table",
    )
    for field in ("label", "entry"):
        require(len({int(r[field], 0) for r in stages}) == 50, "duplicate " + field)
    for r in cases:
        k = r["case"]
        counts = [int(row[k]) for row in stages]
        require(
            min(counts) >= 0 and sum(counts) == int(r["ticks"]), "dispatch total " + k
        )
        require(sum(n > 0 for n in counts) == int(r["stages"]), "stage total " + k)
        require(0 < int(r["end"]) < int(r["returned"]), "incomplete battle " + k)
    return [
        {
            k: (v if k in ("case", "disc") else int(v))
            for k, v in r.items()
            if k != "seed"
        }
        for r in cases
    ]


def turn_runs(cases, plans):
    # Each distinct state is run once. Key variants use the same input.
    seeds = {r["seed"] for r in cases}
    require(
        len(plans) == len(seeds) and {r["seed"] for r in plans} == seeds,
        "turn input set",
    )
    lookup = {r["case"]: r for r in cases}
    out = []
    for r in plans:
        case = lookup[r["case"]]
        require((r["seed"], r["disc"]) == (case["seed"], case["disc"]), "turn identity")
        require(
            r["actual"] == r["native"]
            and r["actual"] != r["before"]
            and all(
                re.fullmatch(r"[0-9a-f]{64}", r[k])
                for k in ("context", "before", "actual", "joined")
            ),
            "different turn image",
        )
        kinds = list(map(int, r["kinds"].split("/")))
        values = {
            k: int(r[k])
            for k in (
                "actions",
                "splits",
                "sources",
                "targets",
                "reactions",
                "planned",
                "first",
                "size",
                "changed",
                "checked",
                "differences",
            )
        }
        require(
            kinds[0] == 0
            and kinds[-1] == 3
            and 2 <= len(kinds) <= 6
            and all(k in (1, 2) for k in kinds[1:-1])
            and kinds.count(2) == values["actions"]
            and kinds.count(1) == values["splits"]
            and values["size"] == 2816
            and 0 < values["changed"] <= values["size"]
            and 0 < values["planned"] < values["first"] < int(case["returned"])
            and 0 <= values["reactions"] <= values["targets"]
            and values["differences"] == (0 if case["disc"] == "jp" else 8),
            "turn route " + r["case"],
        )
        require(
            r["joined"]
            == "0ac63432f8f62147f87e21bd875f225f486808b9afa9eccc678de351e0a15b9c"
            and values["checked"] == 139785,
            "wrong RE1-N joint build",
        )
        out.append(
            dict(
                case=r["case"],
                disc=r["disc"],
                kinds=kinds,
                retained=r["retained"],
                **values,
            )
        )
    return out


def sprite_data(info, sweep, traces, control):
    """Keep machine-code labels, synthetic inputs and live paths distinct."""
    path = B / "sprite-branches.tsv"
    require(
        hashlib.sha256(path.read_bytes()).hexdigest() == info["sprite_sha256"],
        "stale sprite dispatch",
    )
    entries = match.rows(path)
    require(
        [r["pc"] for r in entries] == [r["pc"] for r in sweep] and len(entries) == 19,
        "wrong sprite writer set",
    )
    branches = {}
    for row, cases in zip(entries, sweep):
        pc = row["pc"]
        require(
            0x2F5810 < int(pc, 16) < 0x2FB980
            and pc not in branches
            and int(cases["calls"]) > 0
            and int(cases["size"]) % 16 == 0
            and len(bytes.fromhex(cases["replay"])) == 32,
            "invalid sprite writer " + pc,
        )
        branches[pc] = dict(
            pc=pc,
            texture=int(row["texture"]),
            axis=row["axis"],
            kind=int(row["kind"]),
            order=row["order"],
            vu=int(row["vu"]),
            size=int(cases["size"]),
            calls=int(cases["calls"]),
        )
    require(
        [sum(b[key] for b in branches.values()) for key in ("vu", "calls", "size")]
        == [info["vu"]["0x2f5810"], 1048576, 229638144],
        "incomplete sprite sweep",
    )
    live = []
    for r in traces:
        item = {
            k: int(v) for k, v in r.items() if k not in ("paths", "snapshot", "joined")
        }
        pairs = [t.split("=") for t in r["paths"].split()]
        paths = {"0x" + pc: int(n) for pc, n in pairs}
        require(
            len(paths) == len(pairs)
            and paths.keys() <= branches.keys()
            and all(n > 0 for n in paths.values())
            and sum(paths.values()) == item["calls"]
            and sum(n * branches[pc]["texture"] for pc, n in paths.items())
            == item["texture"]
            and item["samples"] == 64
            and 0 < item["active"] <= 64
            and item["last"] - item["first"] == 31 * 157 + 1
            and 0 <= item["switches"] <= item["different"] <= item["calls"]
            and item["checked"] == 189921
            and len(bytes.fromhex(r["snapshot"])) == 32
            and r["joined"]
            == "56161977cf1b56502cba46030ab138d91d956e2bf54a0d56f2ffab69e50ee86d",
            "invalid ARMSX2 sprite trace",
        )
        live.append(dict(paths=paths, **item))
    require(
        [r["slot"] for r in live] == [7, 15, 16, 17, 19, 21]
        and [
            sum(r[k] for r in live)
            for k in ("calls", "size", "corners", "different", "switches")
        ]
        == [22742, 5915552, 14407, 166, 8]
        and len({p for row in live for p in row["paths"]}) == 7,
        "incomplete sprite replay",
    )
    changes = []
    for row in control:
        sample = {k: float(row[k]) for k in ("x0", "x2", "nearest0", "nearest2")}
        require(
            row["slot"] == "19"
            and row["pc"] == "0x2fb7c0"
            and row["nearest"] == "0x2fb868"
            and sample["x0"] == sample["x2"]
            and sample["nearest2"] - sample["nearest0"] == 2**-12
            and (int(row["size"]), int(row["nearest_size"])) == (240, 304),
            "bad sprite rounding control",
        )
        changes.append(
            dict(
                slot=int(row["slot"]),
                frame=int(row["frame"]),
                address=row["object"],
                **sample,
            )
        )
    require(
        [r["frame"] for r in changes]
        == [4766, 4767, 4923, 4924, 6022, 6023, 6179, 6180]
        and live[4]["switches"] == len(changes),
        "incomplete sprite rounding cases",
    )
    return dict(branches=list(branches.values()), live=live, changes=changes)


def tile_data(maps, traces):
    """A static packet count measures work, never pixel coverage."""
    rows = []
    for i, src in enumerate(maps):
        row = {
            k: int(src[k])
            for k in (
                "slot",
                "layers",
                "entries",
                "overlap",
                "whole",
                "normal",
                "wide",
                "turned",
            )
        }
        widths = [list(map(int, pair.split("x"))) for pair in src["widths"].split()]
        require(
            row["slot"] == i
            and (row["layers"] == 0) == (i in (88, 117, 139))
            and row["layers"] == sum(n for _, n in widths)
            and all(0 < w <= 8192 and 0 < n <= 64 for w, n in widths)
            and 0 <= row["normal"] <= row["wide"] <= row["whole"]
            and row["overlap"] == (8 if i in (37, 38) else 0)
            and len(bytes.fromhex(src["replay"])) == 32,
            f"invalid TBG record {i}",
        )
        rows.append(dict(widths=widths, **row))
    require(
        len(rows) == 155
        and [
            sum(b[k] for b in rows)
            for k in ("layers", "entries", "whole", "normal", "wide", "turned")
        ]
        == [4343, 109353, 98183, 19036, 19516, 46875]
        and sum(r["wide"] > r["normal"] for r in rows) == 41,
        "incomplete TBG replay",
    )
    live = []
    for t in traces:
        run = {k: int(v) for k, v in t.items() if k not in ("snapshot", "joined")}
        cells = run["opening"] + run["closing"]
        require(
            run["tile_pages"] == 2 * cells
            and run["overlap"] == 4
            and run["packet"] == cells * 224
            and run["hit"] + run["miss"] == run["sprite_pages"] + run["tile_pages"]
            and run["checked"] == 164909
            and t["joined"]
            == "7444bdb4f520f7e38b6e2cee2f1e0f3f48d1c213a51fe740b0b4a28560315f32"
            and len(bytes.fromhex(t["snapshot"])) == 32,
            "invalid texture trace",
        )
        live.append(run)
    require(
        [(t["slot"], t["record"], t["background"]) for t in live]
        == [(24, 21, 38), (24, 21, 37), (25, 7, 38)]
        and sum(t["packet"] for t in live) == 75712
        and sum(t["hit"] + t["miss"] for t in live) == 1044,
        "incomplete tile traces",
    )
    return dict(maps=rows, live=live)


def meter_data(tables):
    """Recover field values from initializers and verify their LE byte layout."""

    def read(symbol, form):
        row = next(t for t in tables if t["symbol"] == symbol)
        code = (B / (row["unit"] + ".c")).read_text()
        src = code.split(symbol + "[", 1)[-1]
        values = re.search(r"\d+\]\s*=\s*(\{[^;]+\});", src)
        require(values is not None, "missing initializer " + symbol)
        fields = json.loads(
            re.sub(r"(?<=\d)f\b", "", values[1]).replace("{", "[").replace("}", "]")
        )
        data = b"".join(struct.pack("<" + form, *r) for r in fields)
        require(hashlib.sha256(data).hexdigest() == row["original_sha256"], symbol)
        return fields

    limits = (B / "target_panel.c").read_text()
    ticks = [int(v) for _, v in re.findall(r"p->ticks\[(\d+)\] = (\d+);", limits)]
    require(ticks == [5, 20, 5, 5, 30, 50, 5], "target panel durations")
    return dict(
        ticks=ticks,
        poses=read("notice_poses", "6h3f"),
        offsets=read("notice_offsets", "ff"),
        styles=read("meter_styles", "3hHIhH2h"),
    )


def demo_data(tables, lists, traces):
    """Verify the indexed corpus separately from the smaller set of EE traces."""
    table = next(r for r in tables if r["symbol"] == "animation_modes")
    code = (B / "select_animation_mode.c").read_text()
    raw = code.split("animation_modes[5] = {", 1)[1].split("};", 1)[0]
    modes = [
        list(map(int, row.split(",")))
        for row in re.findall(r"\{([\d,\s]+),\s*\{0\}\}", raw)
    ]
    require(
        len(modes) == 5
        and all(len(row) == 11 for row in modes)
        and hashlib.sha256(b"".join(bytes(row) + bytes(5) for row in modes)).hexdigest()
        == table["original_sha256"],
        "mode flags differ from the compiled table",
    )
    labels = {}
    for filename in ("auto-demo-work-titles.json", "special-disc/system-text.json"):
        ledger = json.loads((match.ROOT / "corpus/zh" / filename).read_text())
        labels.update({r["source_text"]: r["translation"] for r in ledger["entries"]})
    rows = {}
    for r in lists:
        kind, slot = r["kind"], int(r["slot"])
        key = kind + str(slot)
        metrics = {
            k: int(r[k])
            for k in (
                "records",
                "zero",
                "wide",
                "multi",
                "support",
                "actions",
                "pilots",
                "native",
                "four",
            )
        }
        require(
            key not in rows
            and 0 < metrics["records"] <= metrics["actions"] <= 3 * metrics["records"]
            and metrics["records"] == metrics["native"] + metrics["four"]
            and metrics["four"] == int(key == "ST21")
            and metrics["zero"] == int(key == "ST9")
            and all(
                0 <= metrics[k] <= metrics["actions"]
                for k in ("wide", "multi", "support")
            )
            and all(len(bytes.fromhex(r[k])) == 32 for k in ("packed", "replay")),
            "invalid indexed list " + key,
        )
        rows[key] = dict(
            kind=kind,
            slot=slot,
            title=labels[r["title"]] if kind == "ST" else r["title"],
            **metrics,
        )
    require(
        list(rows) == [k + str(i) for k, n in (("OP", 3), ("ST", 28)) for i in range(n)]
        and sum(r["records"] for r in rows.values()) == 1051
        and sum(r["actions"] for r in rows.values()) == 2159
        and len({r["replay"] for r in lists}) == 31,
        "incomplete OP/ST records",
    )
    live = {}
    for r in traces:
        kind = r["kind"]
        key = kind if kind == "viewer" else kind + r["slot"]
        run = {
            k: int(r[k])
            for k in (
                "mode",
                "records",
                "actions",
                "waits",
                "again",
                "result",
                "first",
                "last",
                "decoded",
                "native",
            )
        }
        require(
            key not in live
            and run["mode"] == {"viewer": 2, "OP": 3, "ST": 4}[kind]
            and run["last"] > run["first"] > 0
            and run["again"] + 1 == run["records"]
            and int(r["checked"]) == 145805
            and r["joined"]
            == "cbc46fd81fb8c781c9d960a6624113061da2bb8af78bd43fe5df8e67a0d0fc88"
            and len(bytes.fromhex(r["snapshot"])) == 32,
            "invalid phase receipt " + key,
        )
        if key == "viewer":
            require(
                (run["decoded"], run["waits"], run["result"], run["records"])
                == (0, 0, 1, 1),
                "direct route",
            )
        else:
            require(
                all(run[k] == rows[key][k] for k in ("records", "actions", "native"))
                and run["decoded"] == run["records"]
                and run["result"] == 2
                and run["waits"] > 0
                and r["edge"]
                == {"ST21": "targets=4>3", "ST9": "source=0"}.get(key, "-"),
                "incorrect indexed route " + key,
            )
        live[key] = run
    require(
        {"viewer", "OP0", "OP1", "OP2", "ST9", "ST21"} <= live.keys(),
        "missing phase traces",
    )
    return dict(modes=modes, lists=rows, live=live)


def node_runs(cases, objects):
    # Keep these controls separate. Three cases repeat the RE1-C playback,
    # and must not be counted as additional dispatch coverage.
    jp = {r["case"]: r for r in cases if r["disc"] == "jp"}
    require(
        [r["case"] for r in objects] == ["jp", "jp-circle", "jp-cross", "jp-start"],
        "node routes",
    )
    require(
        {r["joined"] for r in objects}
        == {"4360cc4f2eb4fb540e360b27f492dd7cc027995e12d571e85cfd43d63fcb6895"}
        and {r["seed"] for r in objects} == {jp["jp"]["seed"]}
        and {r["checked"] for r in objects} == {"52289"},
        "RE1-D readback",
    )
    result = []
    for r in objects:
        key = r["case"]
        values = {
            k: int(v) for k, v in r.items() if k not in ("case", "joined", "seed")
        }
        require(min(values.values()) >= 0 and values["slots"] == 4, "node totals")
        require(
            values["circle"] == (180 if key == "jp-circle" else 0), "button control"
        )
        require(
            values["input"] == 2 * values["locked"] + values["circle"], "input clock"
        )
        if key in jp:
            require(
                values["returned"] == int(jp[key]["returned"])
                and values["input"] == int(jp[key]["ticks"]),
                "repeated route",
            )
        result.append(dict(case=key, **values))
    return result


def animation_data():
    data = animation_record.report()
    info = data["info"]
    rows = csvrows("helpers.csv")
    original = {r["case"]: r for r in csvrows("bindings.csv")}
    seeds = {r["case"]: r["seed"] for r in csvrows("turns.csv")}
    require(
        [r["case"] for r in rows]
        == [
            "boot",
            "jp",
            "jp_wide",
            "jp_feedback",
            *[k for k in original if k != "jp"],
        ],
        "helper routes",
    )
    live = []
    for record in rows:
        key = record["case"]
        boot = key == "boot"
        jp = boot or key.startswith("jp")
        v = {
            k: int(n)
            for k, n in record.items()
            if k not in ("case", "disc", "seed", "sha256", "joined")
        }
        require(
            min(v.values()) >= 0
            and v["frames"] > 0
            and v["checked"] == info["mw"]["checked_bytes"]
            and record["disc"] == ("jp" if jp else "v4")
            and v["changed"] == (0 if jp else 6)
            and record["joined"] == info["gnu_sha256"]
            and len(bytes.fromhex(record["sha256"])) == 32
            and len(bytes.fromhex(record["seed"])) == (0 if boot else 32),
            "helper input " + key,
        )
        if key in original:
            require(
                v["frames"] == int(original[key]["returned"])
                and record["seed"] == seeds[key],
                "different normal run " + key,
            )
        require(
            (v["file_ids"], v["indices"], v["pools"], v["stage34"])
            == ((10, 10, 0, 0) if boot else (0, 4, 3, 1))
            and v["links"] == 1280 * v["pools"]
            and v["loads"] + v["cached"] + v["absent"] == 16 * v["stage34"],
            "pool or member totals " + key,
        )
        require(
            v["batches"] >= v["multi"]
            and v["batches"] + v["multi"] <= v["portraits"] <= v["polls"]
            and v["portraits"] <= v["batches"] * 12
            and bool(v["batches"]) != boot
            and bool(v["regular"]) != boot
            and v["wide"] == (240 if key == "jp_wide" else 0)
            and not v["miss"]
            and (v["hits"], v["feedback"])
            == ((1, 2310) if key == "jp_feedback" else (0, 0)),
            "helper observations " + key,
        )
        live.append(dict(case=key, disc=record["disc"], **v))
    data["live"] = live
    return data


def command_runs(runs, stages, inventory, results, commands):
    keys = [r["case"] for r in runs]
    require([r["case"] for r in results] == keys, "command routes")
    require([int(r["op"]) for r in commands] == list(range(34)), "command IDs")
    by_command = {n: r["pc"] for r in inventory for n in r["scene"]}
    stage_hits = {s["op"]: s["hits"] for s in stages}
    details = []
    for k, r in enumerate(commands):
        require(r["entry"] == by_command[k], "scene entry")
        n = int(r["label"], 0)
        require(0x3066B0 <= n < 0x3068B0 and not n % 16, "scene label")
        hits = [int(r[key]) for key in keys]
        require(min(hits) >= 0, "negative command hits")
        details.append(dict(op=k, label=r["label"], entry=r["entry"], hits=hits))
    require(
        len({r["label"] for r in details}) == 32
        and details[15]["label"] == details[30]["label"] == details[31]["label"],
        "scene aliases",
    )
    metrics = []
    for i, (r, case) in enumerate(zip(results, runs)):
        require(
            r["seed"] == case["seed"] and r["returned"] == case["returned"],
            "scene replay identity",
        )
        require(
            r["checked"] == "71681"
            and r["joined"]
            == "569c389f19fdac203c3f45445e0948c9c1a477eb0b640943e8dbf5c10952b350",
            "command readback",
        )
        values = {
            k: int(v) for k, v in r.items() if k not in ("case", "seed", "joined")
        }
        require(min(values.values()) >= 0, "negative cut-in counter")
        hits = [row["hits"][i] for row in details]
        require(
            sum(hits) == values["ticks"] == 2 * int(case["ticks"]), "two layer ticks"
        )
        require(
            stage_hits[11][i] == values["standardVisits"]
            and stage_hits[12][i] == values["splitVisits"],
            "world cut-in visits",
        )
        require(
            values["standardBuilds"] + values["splitBuilds"]
            == values["absent"] + hits[7] + hits[18],
            "cut-in queue count",
        )
        for start, bind in [(7, 7), (18, 8)]:
            skip = values["skipped7"] if start == 7 else 0
            require(
                hits[start]
                == values[f"queued{start}"]
                == values[f"loads{start}"] + skip,
                "cut-in gate",
            )
            require(
                values[f"loads{start}"]
                == values[f"installs{start}"]
                == values[f"bound{bind}"]
                == hits[start + 1] - values[f"wait{start + 1}"],
                "cut-in binding",
            )
        metrics.append(dict(case=r["case"], **values))
    return details, metrics


def report():
    info = json.loads((B / "build.json").read_text())
    require(
        info["source_sha256"] == source_hash()
        and info["reference_sha256"] == match.ELF_SHA,
        "Sources changed. Rebuild and run matching/record.py before publishing.",
    )
    specs, tables = match.specs(True)
    code = inventory(specs, "baseline.tsv")
    data = inventory(tables, "data-baseline.tsv")
    registered = {r["symbol"] for r in code}
    first = {r["symbol"]: "RE1-B" for r in match.rows(M / "baseline.tsv")}
    for r in match.rows(M / "controls/re1a.tsv"):
        require(r in code, "RE1-A mismatch")
        first[r["symbol"]] = "RE1-A"
    newer = match.rows(B / "milestones.tsv")
    for r in newer:
        require(r["symbol"] not in first, "duplicate milestone")
        first[r["symbol"]] = r["first"]
    require(first.keys() == registered, "incomplete history")
    batches = sorted(set(first.values()))
    require(info["step"] == batches[-1], "wrong checkpoint")
    sizes = {
        k: sum(int(r["size"]) for r in code if lo <= int(r["address"], 0) < hi)
        for k, (lo, hi) in WINDOWS.items()
    }
    spans = match.spans(specs)
    aligned = sum(end - start for start, end in map(match.span_bounds, spans))
    tablebytes = sum(int(r["size"]) for r in data)
    require(
        aligned + tablebytes == info["bytes"]
        and len(spans) + len(data) == info["regions"],
        "joint extent",
    )
    require(len({r["unit"] for r in specs + tables}) == info["objects"], "object count")
    native = match.rows(B / "mwlink.tsv")
    for n in native:
        require(
            n["result"] == "MATCH"
            and int(n["functions"]) == len(code)
            and int(n["checked_bytes"]) == info["bytes"]
            and int(n["regions"]) == info["regions"],
            "MWLDPS2 result",
        )
    require(len({n["elf_sha256"] for n in native}) == 1, "inconsistent native build")
    mutants = match.rows(B / "negative.tsv")
    require(
        mutants and all(r["result"] == "detected" for r in mutants), "mutation audit"
    )
    runs = csvrows("world-routes.csv")
    stageRows = csvrows("world-stages.csv")
    routes = runtime(runs, stageRows)
    by_address = {r["address"]: r for r in code}
    stages = []
    for r in stageRows:
        f = by_address.get(r["entry"])
        stages.append(
            dict(
                op=int(r["op"]),
                label=r["label"],
                entry=r["entry"],
                symbol=f["symbol"] if f else None,
                hits=[int(r[c["case"]]) for c in runs],
            )
        )
    # The caller and all named opcodes must agree with the actual cases in the C.
    switch = (B / "world.c").read_text()
    cases = {int(n): fn for n, fn in re.findall(r"case (\d+):\s*(\w+)\(b\);", switch)}
    unresolved = {
        k: v
        for k, v in re.findall(
            r"(\w+)\s*=\s*(0x[0-9a-f]+);", (B / "symbols.ld").read_text()
        )
    }
    for s in stages:
        n = cases[s["op"]]
        require(
            (s["symbol"] == n if s["symbol"] else unresolved.get(n) == s["entry"]),
            "stale world mapping " + n,
        )
    core_lo, core_hi = WINDOWS["core"]
    functions = []
    for r in code:
        step = first[r["symbol"]]
        functions.append(
            dict(
                name=r["symbol"],
                pc=r["address"],
                size=int(r["size"]),
                step=step,
                core=core_lo <= int(r["address"], 0) < core_hi,
                src=source(r, step not in ("RE1-A", "RE1-B")),
            )
        )
    history = []
    for step in batches:
        matched = [f for f in functions if f["step"] <= step]
        history.append(
            dict(
                step=step,
                count=len(matched),
                battleCount=sum(f["core"] for f in matched),
                size=sum(f["size"] for f in matched),
                core=sum(f["size"] for f in matched if f["core"]),
            )
        )
    inventory_rows = battle_inventory(code, stages, info)
    commands, cutins = command_runs(
        runs,
        stages,
        inventory_rows,
        csvrows("cutins.csv"),
        csvrows("scene-commands.csv"),
    )
    animation = animation_data()
    sp = [f for f in functions if f["core"]] + animation["helpers"]
    preparation = setup_report.report(csvrows, sp)
    setup = choice_report.report(csvrows, preparation, sp)
    totals = completion.report(setup, code, functions)
    return dict(
        windows=WINDOWS,
        sizes=sizes,
        build=info,
        animation=animation,
        editions=edition_report.report(csvrows, sp),
        setup=setup,
        completion=totals,
        wide=wide_report.report(csvrows, setup["versions"]["sp"]),
        boundary=battle_window(inventory_rows, info, spans, mutants),
        tracks=track_report.report(csvrows, inventory_rows),
        load=LOAD_SIZE,
        aligned=aligned,
        spans=len(spans),
        tables=len(data),
        tablebytes=tablebytes,
        compilers=[r["compiler"] for r in native],
        mutations=len(mutants),
        stages=stages,
        inventory=inventory_rows,
        actors=actor_dispatch(inventory_rows, info),
        childRoutes=child_dispatch(inventory_rows, info),
        queues=queue_data(info, functions, inventory_rows),
        positions=position_data(info),
        platform=platform_functions(functions, inventory_rows, info["vu"]),
        views=view_layouts(info),
        commands=commands,
        cutins=cutins,
        groups=[dict(start=lo, title=name) for lo, name in GROUPS.items()],
        functions=functions,
        history=history,
        routes=routes,
        turnPlans=turn_runs(runs, csvrows("turns.csv")),
        meters=meter_data(data),
        sprites=sprite_data(
            info,
            csvrows("sprite-writers.csv"),
            csvrows("sprite-routes.csv"),
            csvrows("sprite-rounding.csv"),
        ),
        tiles=tile_data(csvrows("backgrounds.csv"), csvrows("tile-routes.csv")),
        demos=demo_data(data, csvrows("demo-lists.csv"), csvrows("phase-routes.csv")),
        nodes=node_runs(runs, csvrows("nodes.csv")),
    )


def render(payload=None):
    if payload is None:
        payload = report()
    return (
        "// Generated by decomp/sp/progress.py from verified ledgers.\nconst SP_PROGRESS = "
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace(
            "},{", "},\n{"
        )
        + ";\n"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    opts = p.parse_args()
    data = report()
    result = render(data)
    if opts.check:
        require(PAGE_DATA.read_text() == result, "progress-data.js is stale")
    else:
        PAGE_DATA.write_text(result)
    print("Battle decomp dashboard verified:", PAGE_DATA)
    for k, scopes in data["completion"].items():
        s = scopes["all"]
        print(
            k,
            "total / match / equivalent / pending (functions, bytes)",
            *(s[name] for name in ("total", *completion.STATES)),
        )
