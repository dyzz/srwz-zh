"""Verify the added objects, including their old callers and shared boundary."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from struct import iter_unpack
from tempfile import TemporaryDirectory

import animation_build as ab
import animation_record as ar
import choice_build as cb
import match
import setup_build as sb
import setup_record as sr
from choice_build import W, ED, UNITS
from record import digest


def entries():
    return match.rows(W / "layout.tsv") + match.rows(W / "tables.tsv")


def members(data):
    if len(data) % 40:
        raise ValueError("partial combination row")
    result = []
    for i in range(0, len(data), 40):
        parts = list(iter_unpack("<4h", data[i : i + 40]))
        end = parts.index((-1, -1, -1, -1))
        if (
            not 2 <= end <= 4
            or any(r[0] < 0 for r in parts[:end])
            or any(any(r) for r in parts[end + 1 :])
        ):
            raise ValueError("invalid combination row")
        result.append([item[0] for item in parts[:end]])
    return result


def edition(roots, key, original, previous):
    info, parts, calls = sr.checked_build(roots, key, original, cb)
    layout, tables = cb.settings(key)
    names = {r["address"]: r["symbol"] for r in layout}
    # Restore only the former import classification. All old owners, targets,
    # opcodes, sites and symbol names must still match the earlier ledger.
    restored = [
        {**r, "scope": "external" if r["symbol"] in UNITS else r["scope"]}
        for r in calls
        if names[r["owner"]] not in UNITS
    ]
    if digest(sr.pack_calls(restored)) != previous["calls_sha256"]:
        raise ValueError("changed preparation graph")
    for cc in ab.BUILDS.values():
        objects = sr.object_files(roots[list(ab.BUILDS.values()).index(cc)], key, cb)
        if (
            sb.z.object_hash([p for p in objects if p.stem not in UNITS])
            != previous["products"][cc]["objects"]
        ):
            raise ValueError("changed playback object")
    info["parent_calls"] = previous["calls_sha256"]
    contacts = []
    counts = defaultdict(list)
    targets = {}
    for r in calls:
        n = names[r["owner"]]
        if n in UNITS or r["symbol"] in UNITS:
            contacts.append({**r, "owner": n})
        if r["scope"] == "external":
            counts[r["target"]].append(n)
            targets[r["target"]] = r["symbol"]
    links = info["window"].pop("choices")
    shared = links.pop("shared")
    if counts.keys() != shared.keys():
        raise ValueError("external target census")
    boundary = []
    for addr, item in shared.items():
        if item["calls"] != len(counts[addr]):
            raise ValueError("shared edge count")
        boundary.append(
            dict(
                edition=key,
                symbol=targets[addr],
                address=addr,
                **item,
                owners=" ".join(dict.fromkeys(counts[addr])),
            )
        )
    info["choices"] = links
    info["models"] = members(parts["link_entries"].data)
    return info, parts, contacts, boundary


def validate(key, info, previous, contacts, boundary):
    layout, tables = cb.settings(key)
    labels = {r["symbol"]: int(r["address"], 0) for r in layout}
    outside = {r["symbol"]: int(r[key], 0) for r in match.rows(W / "imports.tsv")}
    edges = {
        n: dict(
            site=next(r[key] for r in contacts if r["symbol"] == n),
            owner=next(r["owner"] for r in contacts if r["symbol"] == n),
        )
        for n in UNITS
    }
    phases = {"phase_wait", "phase_prepare", "phase_play"} if key == "sp" else set()
    paths = info["choices"]
    if (
        info["edition"] != key
        or info["source_sha256"] != cb.source_digest(key)
        or info["window"] != previous["window"]
        or info["parent_calls"] != previous["calls_sha256"]
        or info["reference_sha256"] != previous["reference_sha256"]
        or paths["helpers"] != edges
        or paths["indirect"] != (["0x2e9efc"] if key == "sp" else [])
        or paths["phases"].keys() != phases
    ):
        raise ValueError("stale battle graph: " + key)
    old = {
        (r["owner"], r["symbol"], r[key])
        for r in match.rows(sb.V / "calls.tsv")
        if r["symbol"] in UNITS
    }
    actual = {
        (r["owner"], r["symbol"], r[key]) for r in contacts if r["scope"] == "local"
    }
    new = {
        (r["owner"], r["symbol"], r["op"], int(r[key], 0) - labels[r["owner"]])
        for r in contacts
        if r["scope"] == "external"
    }
    if (
        len(contacts) != 5
        or actual != old
        or new
        != {
            ("choose_form", "weapon_available", "jal", 68),
            ("list_variants", "member_variants", "j", 8),
        }
    ):
        raise ValueError("bad weapon calls")
    deps = [r for r in boundary if r["edition"] == key]
    if (
        len(deps) != len({r["address"] for r in deps})
        or len(deps) != previous["external"] - len(UNITS) + len(outside)
        or not all(
            int(r["calls"]) > 0
            and int(r["outside"]) > 0
            and set(r["owners"].split()) <= labels.keys()
            for r in deps
        )
    ):
        raise ValueError("unresolved external target")
    for n, a in outside.items():
        if [int(r["address"], 0) for r in deps if r["symbol"] == n] != [a]:
            raise ValueError("unresolved nested service")
    groups = info["models"]
    if (
        len(groups) != (36 if key == "sp" else 35)
        or any(not 2 <= len(row) <= 4 for row in groups)
        or [i for i, row in enumerate(groups) if len(set(row)) != len(row)] != [22]
    ):
        raise ValueError("combination model count")
    body = sum(int(r["size"]) for r in layout)
    text = sum(
        end - start for start, end in map(match.span_bounds, match.spans(layout))
    )
    data = sum(int(r["size"]) for r in tables)
    m = info["mw"]
    prior = previous["mw"]
    if (
        m["result"] != "MATCH"
        or not m["same_comment"]
        or m["menu_sites"]
        or m["functions"] != len(layout)
        or m["functions"] != prior["functions"] + 3
        or m["regions"] != len(match.spans(layout)) + len(tables)
        or m["checked_bytes"] != text + data
        or m["r26"] != prior["r26"] + len(outside)
        or m["internal_r26"] != prior["internal_r26"] + len(UNITS)
        or m["r26"] - m["internal_r26"] != sum(int(r["calls"]) for r in deps)
        or m["r32"] != prior["r32"]
        or m["hi16"] != m["lo16"]
        or m["hi16"] != prior["hi16"] + 1
        or info["objects"] != len({r["unit"] for r in layout})
        or info["mutations"] != Counter(ar.cases(layout, tables).values())
    ):
        raise ValueError("incomplete extended link: " + key)
    return dict(
        window=info["window"],
        mw=m,
        body=body,
        text=text,
        data=data,
        objects=info["objects"],
        mutations=sum(info["mutations"].values()),
        gnu=info["products"][ab.BUILDS["b50"]]["gnu"],
        member=sb.z.EDITIONS[key].member if key != "sp" else "SLPS_259.20",
        external=len(deps),
        tables=len(tables),
        choices=paths,
        models=groups,
    )


def report(directory=W):
    proof = json.loads((directory / "build.json").read_text())
    old = json.loads((sb.V / "build.json").read_text())["editions"]
    if (
        proof["step"] != "RE1-W"
        or proof["compilers"] != list(ab.BUILDS.values())
        or tuple(proof["editions"]) != ED
    ):
        raise ValueError("wrong battle editions")
    for f in ("baseline.tsv", "calls.tsv", "services.tsv"):
        if digest((directory / f).read_bytes()) != proof["ledgers"][f]:
            raise ValueError("stale " + f)
    contacts = match.rows(directory / "calls.tsv")
    boundary = match.rows(directory / "services.tsv")
    versions = {
        k: validate(k, proof["editions"][k], old[k], contacts, boundary) for k in ED
    }
    if versions["original"]["models"] != versions["best"]["models"]:
        raise ValueError("different mainline member IDs")
    rows = match.rows(directory / "baseline.tsv")
    if [r["symbol"] for r in rows] != [r["symbol"] for r in entries()]:
        raise ValueError("incomplete choice ledger")
    items = []
    for f, r in zip(entries(), rows):
        hashes = [r[k + "_sha256"] for k in ED]
        if (
            any(len(bytes.fromhex(h)) != 32 for h in hashes)
            or r["sp"] not in ("identical", "relocated", "changed")
            or (r["sp"] == "identical") != (hashes[0] == hashes[2])
            or (r["sp"] == "changed") != (r["first"] != "-")
            or (hashes[0] == hashes[1]) != (int(r["words"]) == 0)
        ):
            raise ValueError("comparison metadata")
        if "section" not in f:
            items.append(
                dict(
                    name=r["symbol"],
                    original=f["original"],
                    best=f["best"],
                    size=int(f["size"]),
                    spPC=f["sp"],
                    spSize=int(f["size"]),
                    src="../battle/choices/" + f["unit"] + ".c",
                    state=r["sp"],
                    first=r["first"],
                    words=int(r["words"]),
                    hashes=hashes,
                )
            )
    return dict(
        step=proof["step"],
        versions=versions,
        items=items,
        shared=dict(Counter(f["state"] for f in items)),
        calls=contacts,
        services=boundary,
    )


def promote(args):
    roots = (args.build, args.repeat)
    sr.compare_objects(*roots, cb)
    old = json.loads((sb.V / "build.json").read_text())["editions"]
    records, parts, calls = {}, {}, {}
    services = []
    for key in ED:
        records[key], parts[key], calls[key], dep = edition(
            roots, key, sb.reference(args.elf_dir, key), old[key]
        )
        services.extend(dep)
    proof = dict(step="RE1-W", compilers=list(ab.BUILDS.values()), editions=records)
    outputs = {
        "calls.tsv": sr.calls_by_site(calls),
        "services.tsv": services,
        "baseline.tsv": sr.compare_parts(parts, entries()),
    }
    with TemporaryDirectory(dir=match.ROOT / "work") as tmp:
        folder = Path(tmp)
        for f, rows in outputs.items():
            match.write_report(folder / f, rows)
        proof["ledgers"] = {f: digest((folder / f).read_bytes()) for f in outputs}
        (folder / "build.json").write_text(json.dumps(proof, indent=2) + "\n")
        data = report(folder)
        for f in (*outputs, "build.json"):
            (W / f).write_bytes((folder / f).read_bytes())
    print(data["shared"])
    for k, v in data["versions"].items():
        print(
            k,
            v["mw"]["functions"],
            v["mw"]["checked_bytes"],
            v["mutations"],
            v["external"],
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--elf-dir", type=Path, required=True)
    p.add_argument("--build", type=Path, required=True)
    p.add_argument("--repeat", type=Path, required=True)
    promote(p.parse_args())
