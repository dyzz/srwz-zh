"""Audit the three full links and store the map-to-animation increment only."""

import argparse
from collections import Counter
import json
from pathlib import Path
from struct import unpack_from, iter_unpack
import tempfile

import animation_build as ab
import animation_record as ar
import audit
import mainline_record as mr
import match
import setup_build as sb
from setup_build import V, ED, z
from record import digest


def unit_files():
    return match.rows(V / "layout.tsv") + match.rows(V / "tables.tsv")


def parent(key):
    if key == "sp":
        info = ar.report()
        m = info["info"]
        return dict(
            mw=m["mw"],
            window=m["window"],
            text=info["text"],
            body=info["body"],
            data=info["tablebytes"],
        )
    return mr.report()["versions"][key]


def object_files(folder, key, project=sb):
    tag = "sp" if key == "sp" else "z"
    objs = sorted((folder / (tag + "-objects")).glob("*.o"))
    if {p.stem for p in objs} != {r["unit"] for r in project.settings(key)[0]}:
        raise ValueError("different object set")
    return objs


def compare_objects(left, right, project=sb):
    for key in ("original", "sp"):
        for a, b in zip(
            object_files(left, key, project), object_files(right, key, project)
        ):
            if a.name == "z_target_meters.o":
                mr.check_meter_label(a.read_bytes(), b.read_bytes(), 0)
            elif a.read_bytes() != b.read_bytes():
                raise ValueError("compiler difference: " + a.name)


def checked_build(root, key, ref, project):
    layout, tables = project.settings(key)
    first, second = root
    left, right = first / key, second / key
    for f in (
        "imports.ld",
        "report.tsv",
        "calls.tsv",
        "tables.tsv",
        "world.tsv",
        "joined.ld",
        "joined.lcf",
    ):
        if (left / f).read_bytes() != (right / f).read_bytes():
            raise ValueError("different builds: " + f)
    for f in ("joined.elf", "native.elf"):
        a, b = (left / f).read_bytes(), (right / f).read_bytes()
        if key == "sp":
            if a != b:
                raise ValueError("different SP links")
        else:
            meter = next(r for r in tables if r["symbol"] == "meter_cases")
            mr.check_meter_label(a, b, int(meter["address"], 0))
    results = []
    products = {}
    for folder, compiler in zip(root, ab.BUILDS.values()):
        build = folder / key
        obj = object_files(folder, key, project)
        receipt = json.loads((build / "receipt.json").read_text())
        if (
            receipt.pop("compiler") != compiler
            or receipt["edition"] != key
            or receipt["source_sha256"] != project.source_digest(key)
            or receipt["object_sha256"] != z.object_hash(obj)
            or (build / "imports.ld").read_text()
            != project.imports_for(key, obj, layout, tables)
        ):
            raise ValueError("stale inputs: " + key)
        ranges, parts, calls = mr.inspect_build(
            build, obj, ref, layout, tables, receipt
        )
        if receipt["window"] != project.verify_window(ref[1], layout, ranges, key=key):
            raise ValueError("different map-to-animation paths")
        products[compiler] = dict(
            objects=receipt.pop("object_sha256"),
            gnu=receipt.pop("gnu_sha256"),
            mw=receipt["mw"].pop("elf_sha256"),
        )
        results.append((receipt, parts, calls))
    if results[0] != results[1]:
        raise ValueError("link data or REL records differ")
    info, parts, calls = results[0]
    # Derive the addresses independently from the original function extents.
    probes = audit.check_mutations(
        (left / "joined.elf").read_bytes(),
        ref[1],
        layout,
        tables,
        ar.cases(layout, tables),
    )
    info.update(mutations=dict(Counter(p["role"] for p in probes)), products=products)
    return info, parts, calls


def edition(root, key, ref):
    info, parts, calls = checked_build(root, key, ref, sb)
    layout, _ = sb.settings(key)
    names = {r["address"]: r["symbol"] for r in layout if r["unit"] == sb.UNIT}
    info["parent_calls"] = digest(
        pack_calls([r for r in calls if r["owner"] not in names])
    )
    edges = [
        dict(
            owner=names[r["owner"]],
            site=r["site"],
            op=r["op"],
            target=r["target"],
            symbol=r["symbol"],
            scope=r["scope"],
        )
        for r in calls
        if r["owner"] in names
    ]
    return info, parts, edges


def pack_calls(rows):
    keys = ("owner", "site", "op", "target", "symbol", "scope")
    return (
        "\t".join(keys)
        + "\n"
        + "".join("\t".join(r[k] for k in keys) + "\n" for r in rows)
    ).encode()


def calls_by_site(edges):
    if len({len(edges[k]) for k in ED}) != 1:
        raise ValueError("different numbers of setup calls")
    result = []
    for batch in zip(*(edges[k] for k in ED)):
        if any(
            len({r[k] for r in batch}) != 1 for k in ("owner", "op", "symbol", "scope")
        ):
            raise ValueError("different setup call graph")
        a = batch[0]
        result.append(
            dict(
                owner=a["owner"],
                op=a["op"],
                symbol=a["symbol"],
                scope=a["scope"],
                **{k: r["site"] for k, r in zip(ED, batch)},
            )
        )
    return result


def compare_parts(parts, rows=None):
    summary = []
    for r in unit_files() if rows is None else rows:
        name = r["symbol"]
        a, b, s = [parts[k][name] for k in ED]
        diffs = list(mr.changes(a, b))
        state, first = mr.vs_sp(a, s)
        summary.append(
            dict(
                symbol=name,
                original_sha256=digest(a.data),
                best_sha256=digest(b.data),
                sp_sha256=digest(s.data),
                words=len(diffs),
                sp=state,
                first=first,
            )
        )
    return summary


def crew_scan(blob, key):
    """Walk the list as the game does, retaining both nominal rows and scan limits."""
    if len(blob) != 95 * 16:
        raise ValueError("pilot group length")
    values = unpack_from("<760h", blob)
    rows = []
    seen = set()
    for offset in range(0, len(values), 8):
        row = values[offset : offset + 8]
        if row[0] < 0:
            if offset + 8 != len(values) or row != (-1, 0, 0, 0, 0, 0, 0, 0):
                raise ValueError("bad pilot group sentinel")
            return rows
        nominal = [n for n in row[1:7] if n >= 0]
        if (
            row[0] in seen
            or row[-1]
            or len(set(nominal)) != len(nominal)
            or list(row[1:7]) != nominal + [-1] * (6 - len(nominal))
        ):
            raise ValueError("invalid pilot group")
        seen.add(row[0])
        j = 1
        while (
            offset + j < len(values)
            and values[offset + j] >= 0
            and (key != "sp" or j < 7)
        ):
            j += 1
        if offset + j >= len(values):
            raise ValueError("no end of extra pilot list")
        rows.append(dict(lead=row[0], count=len(nominal), scan=j - 1))
    raise ValueError("missing pilot group sentinel")


def verify_calls(key, info, layout, tables, calls):
    targets = {r["symbol"]: r[key] for r in match.rows(V / "imports.tsv")}
    funcs = {r["symbol"]: r for r in layout}
    targets.update({n: r["address"] for n, r in funcs.items()})
    rows = []
    seen = set()
    for c in calls:
        f = funcs[c["owner"]]
        pc = int(c[key], 0)
        start = int(f["address"], 0)
        if (
            pc in seen
            or (seen and pc <= max(seen))
            or pc % 4
            or f["unit"] != sb.UNIT
            or not start <= pc < start + int(f["size"])
            or c["op"] not in ("j", "jal")
            or c["scope"] != ("local" if c["symbol"] in funcs else "external")
        ):
            raise ValueError("invalid setup call")
        seen.add(pc)
        rows.append(
            dict(
                owner=f["address"],
                site=c[key],
                op=c["op"],
                target=targets[c["symbol"]],
                symbol=c["symbol"],
                scope=c["scope"],
            )
        )
    # The new setup unit follows all earlier functions in the complete ledger.
    detail = json.loads(((ab.A if key == "sp" else z.Z) / "build.json").read_text())
    prior = detail if key == "sp" else detail["editions"][key]
    if (
        info["parent_calls"] != prior["calls_sha256"]
        or info["reference_sha256"] != prior["reference_sha256"]
    ):
        raise ValueError("parent graph changed")
    if digest(pack_calls(rows)) != info["setup_calls"]:
        raise ValueError("changed setup call ledger")
    local = [r for r in rows if r["scope"] == "local"]
    intra = sum(funcs[r["symbol"]]["unit"] == sb.UNIT for r in local)
    return len(rows), len(local), intra


def validate(key, info, calls):
    if info["edition"] != key or info["source_sha256"] != sb.source_digest(key):
        raise ValueError("stale battle setup: " + key)
    layout, tables = sb.settings(key)
    previous = parent(key)
    lo, start = sb.window(key)
    hi = sb.LIMITS[key]
    w = info["window"]
    setup = w["setup"]
    m = info["mw"]
    segment = [r for r in layout if r["unit"] == sb.UNIT]
    bytes_setup = sum(int(r["size"]) for r in segment)
    extra_data = sum(int(r["size"]) for r in tables if r["unit"] == sb.UNIT)
    text = previous["text"] + hi - start
    data = previous["data"] + extra_data
    count, local, intra = verify_calls(key, info, layout, tables, calls)
    if (
        setup["functions"] != len(segment)
        or setup["body"] != bytes_setup
        or setup["start"] != hex(start)
        or setup["end"] != hex(hi)
        or setup["size"] != hi - start
        or setup["padding"] != hi - start - bytes_setup
        or setup["map_sites"] != [hex(sb.CALLERS[key] + j) for j in (0, 8)]
        or setup["calls"] != count
        or setup["internal"] != intra
        or w["functions"] != previous["window"]["functions"] + len(segment)
        or w["size"] != hi - lo
        or w["start"] != hex(lo)
        or w["end"] != hex(hi)
        or w["body"] != previous["window"]["body"] + bytes_setup
        or w["padding"] != w["size"] - w["body"]
        or w["gaps"]
        != previous["window"]["gaps"] + sum(int(r["size"]) % 16 != 0 for r in segment)
        or info["objects"] != len({r["unit"] for r in layout})
        or m["result"] != "MATCH"
        or not m["same_comment"]
        or m["menu_sites"]
        or m["functions"] != len(layout)
        or m["regions"] != len(match.spans(layout)) + len(tables)
        or m["checked_bytes"] != text + data
        or m["r26"] != previous["mw"]["r26"] + count
        or m["internal_r26"] != previous["mw"]["internal_r26"] + local
        or m["hi16"] != m["lo16"]
        or m["r32"] != previous["mw"]["r32"]
        or info["mutations"] != Counter(ar.cases(layout, tables).values())
    ):
        raise ValueError("incomplete setup build: " + key)
    return dict(
        window=w,
        mw=m,
        body=previous["body"] + bytes_setup,
        text=text,
        data=data,
        objects=info["objects"],
        mutations=sum(info["mutations"].values()),
        gnu=info["products"][ab.BUILDS["b50"]]["gnu"],
        member=z.EDITIONS[key].member if key != "sp" else "SLPS_259.20",
        external=info["external"],
        tables=len(tables),
    )


def report(directory=V):
    proof = json.loads((directory / "build.json").read_text())
    if (
        proof["step"] != "RE1-V"
        or proof["compilers"] != list(ab.BUILDS.values())
        or tuple(proof["editions"]) != ED
    ):
        raise ValueError("unexpected setup editions")
    for f in ("baseline.tsv", "calls.tsv"):
        if digest((directory / f).read_bytes()) != proof["ledgers"][f]:
            raise ValueError("stale " + f)
    for c in ab.BUILDS.values():
        if (
            len({proof["editions"][k]["products"][c]["objects"] for k in z.EDITIONS})
            != 1
        ):
            raise ValueError("different retail objects")
    calls = match.rows(directory / "calls.tsv")
    versions = {k: validate(k, proof["editions"][k], calls) for k in ED}
    baseline = match.rows(directory / "baseline.tsv")
    rows = unit_files()
    if [r["symbol"] for r in baseline] != [r["symbol"] for r in rows]:
        raise ValueError("incomplete setup ledger")
    items = []
    for r, b in zip(rows, baseline):
        hashes = [b[k + "_sha256"] for k in ED]
        state = b["sp"]
        first = b["first"]
        if (
            any(len(bytes.fromhex(h)) != 32 for h in hashes)
            or (hashes[0] != hashes[1]) != bool(int(b["words"]))
            or state not in ("identical", "changed", "relocated")
            or (hashes[0] == hashes[2]) != (state == "identical")
            or (first != "-") != (state == "changed")
            or (
                first != "-"
                and (
                    int(first, 0) % 4
                    or not 0 <= int(first, 0) <= min(int(r["size"]), int(r["sp_size"]))
                )
            )
            or (state != "changed" and r["size"] != r["sp_size"])
        ):
            raise ValueError("wrong comparison state")
        if "section" in r:
            continue
        items.append(
            dict(
                name=r["symbol"],
                original=r["original"],
                best=r["best"],
                size=int(r["size"]),
                spPC=r["sp"],
                spSize=int(r["sp_size"]),
                src="../battle/setup/map_setup.c",
                state=state,
                first=first,
                words=int(b["words"]),
                hashes=hashes,
            )
        )
    return dict(
        step=proof["step"],
        versions=versions,
        items=items,
        crew=proof["crew"],
        shared=dict(Counter(r["state"] for r in items)),
        calls=calls,
    )


def promote(args):
    folders = (args.build, args.repeat)
    compare_objects(*folders)
    records = {}
    edges = {}
    parts = {}
    for key in ED:
        info, parts[key], edges[key] = edition(
            folders, key, sb.reference(args.elf_dir, key)
        )
        raw = match.rows(args.build / key / "calls.tsv")
        new = [r for r in raw if int(r["owner"], 0) >= sb.window(key)[1]]
        info["setup_calls"] = digest(pack_calls(new))
        info["external"] = len({r["target"] for r in raw if r["scope"] == "external"})
        records[key] = info
    groups = {k: crew_scan(parts[k]["pilot_groups"].data, k) for k in ED}
    if groups["original"] != groups["best"]:
        raise ValueError("different crew tables on the two releases")
    crew = dict(
        rows=len(groups["sp"]),
        nominal=sum(r["count"] for r in groups["sp"]),
        changed=sum(
            a != b
            for a, b in zip(
                *[
                    list(iter_unpack("<8h", parts[k]["pilot_groups"].data))
                    for k in ("original", "sp")
                ]
            )
        ),
        full={k: [r for r in groups[k] if r["count"] == 6] for k in ED},
    )
    proof = dict(
        step="RE1-V", compilers=list(ab.BUILDS.values()), editions=records, crew=crew
    )
    outputs = {"baseline.tsv": compare_parts(parts), "calls.tsv": calls_by_site(edges)}
    with tempfile.TemporaryDirectory(dir=match.ROOT / "work") as tmp:
        folder = Path(tmp)
        for name, rows in outputs.items():
            match.write_report(folder / name, rows)
        proof["ledgers"] = {f: digest((folder / f).read_bytes()) for f in outputs}
        (folder / "build.json").write_text(json.dumps(proof, indent=2) + "\n")
        summary = report(folder)
        for name in [*outputs, "build.json"]:
            (V / name).write_bytes((folder / name).read_bytes())
    print(summary["shared"], summary["crew"])
    for k, v in summary["versions"].items():
        print(k, v["mw"]["functions"], v["mw"]["checked_bytes"], v["mutations"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--elf-dir", type=Path, required=True)
    p.add_argument("--build", type=Path, required=True, help="b50 output")
    p.add_argument("--repeat", type=Path, required=True, help="b52 output")
    promote(p.parse_args())
