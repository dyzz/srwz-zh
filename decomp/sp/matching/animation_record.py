"""Verify and publish the SP animation-only ledger. Never open an emulator."""

import argparse
from collections import Counter
import json
from pathlib import Path

import animation_build as ab
from animation_build import A, WINDOW
import audit
import core_graph as cg
import match
from record import B, M, checked_rows, check_native, digest


def cases(layout, tables):
    """Challenge the final byte of every function, gap and table."""
    probes = {}
    for group in match.spans(layout):
        _, limit = match.span_bounds(group)
        for row in group:
            end = int(row["address"], 0) + int(row["size"])
            probes[end - 1] = "code"
            aligned = (end + 15) & ~15
            if end < aligned <= limit:
                probes[aligned - 1] = "padding"
    for t in tables:
        probes[int(t["address"], 0) + int(t["size"]) - 1] = "data"
    return probes


def subset(layout, tables):
    base = [
        r
        for root in (M, B)
        for r in match.rows(root / "baseline.tsv")
        if cg.CORE[0] <= int(r["address"], 0) < cg.CORE[1]
    ]
    base.sort(key=lambda r: int(r["address"], 0))
    data = match.rows(B / "data-baseline.tsv")
    for specs, records in [(layout, base), (tables, data)]:
        wanted = {r["symbol"] for r in records}
        checked_rows([s for s in specs if s["symbol"] in wanted], records, [])
    return base, data


def check_folders(original, primary, second):
    layout, tables = ab.specs()
    ref = original[0x980 : 0x980 + 0x3CAD80]
    reports = []
    for folder in (primary, second):
        result = json.loads((folder / "receipt.json").read_text())
        reports.append(result)
        if result["reference_sha256"] != match.ELF_SHA or result[
            "source_sha256"
        ] != ab.source_digest(layout, tables):
            raise ValueError("animation input changed")
        for filename, checksum in [
            ("joined.elf", "gnu_sha256"),
            ("calls.tsv", "calls_sha256"),
            ("imports.ld", "imports_sha256"),
        ]:
            if digest((folder / filename).read_bytes()) != result[checksum]:
                raise ValueError("stale " + filename)
        for filename in [
            "joined.elf",
            "native.elf",
            "report.tsv",
            "tables.tsv",
            "calls.tsv",
            "imports.ld",
        ]:
            if (folder / filename).read_bytes() != (primary / filename).read_bytes():
                raise ValueError("independent rebuild differs: " + filename)
    if {r.pop("compiler") for r in reports} != set(ab.BUILDS.values()) or reports[
        0
    ] != reports[1]:
        raise ValueError("need both matching b50 and b52 builds")
    info = reports[0]
    gnu = (primary / "joined.elf").read_bytes()
    ranges = match.joined_ranges(gnu, ref, layout, tables)
    if match.text_symbols(primary, "joined.elf") != {
        r["symbol"]: (int(r["address"], 0), int(r["size"])) for r in layout
    }:
        raise ValueError("GNU function mismatch")
    if info["window"] != ab.verify_bounds(ref, layout, ranges):
        raise ValueError("changed animation window")
    native = primary / "native.elf"
    check_native(ref, native, info["mw"], ranges)
    imports = (primary / "imports.ld").read_text()
    abi = {line.split()[0] for line in imports.splitlines()}
    if imports != ab.imports_for(abi, layout, tables):
        raise ValueError("unexpected imports")
    edges = ab.verify_calls(native.read_bytes(), ref, layout, tables, imports)
    if edges != match.rows(primary / "calls.tsv"):
        raise ValueError("unexpected call sites")
    # The main-code scan also catches a future omission of a dedicated callee.
    extra = match.rows(A / "layout.tsv")
    if set(ab.dedicated(ref)) != {int(r["address"], 0) for r in extra}:
        raise ValueError("dedicated call census changed")
    base, records = subset(layout, tables)
    additional = []
    for specs, name, frozen in [
        (layout, "report.tsv", base),
        (tables, "tables.tsv", records),
    ]:
        rows = match.rows(primary / name)
        checked_rows(specs, rows, frozen)
        for r in rows:
            at = int(r["address"], 0) - cg.BASE
            if digest(ref[at : at + int(r["size"])]) != r["original_sha256"]:
                raise ValueError("wrong isolated bytes at " + r["address"])
        additional.append([r for r in rows if r not in frozen])
    mutations = list(
        audit.check_mutations(gnu, ref, layout, tables, cases(layout, tables))
    )
    info.update(
        step="RE1-T",
        compilers=list(ab.BUILDS.values()),
        mutations=dict(Counter(r["role"] for r in mutations)),
    )
    return info, additional, edges


def promote(original, primary, second):
    info, (extra, tables), edges = check_folders(original, primary, second)
    if tables:
        match.write_report(A / "data-baseline.tsv", tables)
    match.write_report(A / "baseline.tsv", extra)
    match.write_report(
        A / "calls.tsv",
        [r for r in edges if not cg.CORE[0] <= int(r["owner"], 0) < cg.CORE[1]],
    )
    info["extra_calls_sha256"] = digest((A / "calls.tsv").read_bytes())
    info["extra_sha256"] = digest((A / "baseline.tsv").read_bytes())
    (A / "build.json").write_text(json.dumps(info, indent=2) + "\n")
    print(json.dumps(info, indent=2))


def report():
    """Check the offline projection against the same inputs as the rebuild."""
    info = json.loads((A / "build.json").read_text())
    layout, tables = ab.specs()
    core, data = subset(layout, tables)
    extra = match.rows(A / "baseline.tsv")
    checked_rows(match.rows(A / "layout.tsv"), extra, [])
    if len(data) != len(tables):
        more = match.rows(A / "data-baseline.tsv")
        checked_rows(
            tables, sorted(data + more, key=lambda r: int(r["address"], 0)), []
        )
    if (
        info["reference_sha256"] != match.ELF_SHA
        or info["source_sha256"] != ab.source_digest(layout, tables)
        or info["extra_sha256"] != digest((A / "baseline.tsv").read_bytes())
        or info["extra_calls_sha256"] != digest((A / "calls.tsv").read_bytes())
        or info["compilers"] != list(ab.BUILDS.values())
    ):
        raise ValueError("stale animation proof")
    spans = list(map(match.span_bounds, match.spans(layout)))
    text = sum(end - start for start, end in spans)
    body = sum(int(r["size"]) for r in layout)
    tablebytes = sum(int(r["size"]) for r in tables)
    lo, hi = WINDOW
    contiguous = [r for r in layout if lo <= int(r["address"], 0) < hi]
    size = sum(int(r["size"]) for r in contiguous)
    w = info["window"]
    need = dict(
        start=hex(lo),
        end=hex(hi),
        size=hi - lo,
        functions=len(contiguous),
        body=size,
        padding=hi - lo - size,
        gaps=sum(int(r["size"]) % 16 != 0 for r in contiguous),
    )
    if WINDOW not in spans or any(w[k] != v for k, v in need.items()):
        raise ValueError("invalid animation span")
    m = info["mw"]
    if (
        m["result"] != "MATCH"
        or m["menu_sites"]
        or m["functions"] != len(core) + len(extra)
        or m["checked_bytes"] != text + tablebytes
        or m["regions"] != len(spans) + len(tables)
        or m["hi16"] != m["lo16"]
        or info["objects"] != len(set(r["unit"] for r in layout + tables))
        or Counter(cases(layout, tables).values()) != info["mutations"]
    ):
        raise ValueError("incomplete animation proof")
    # Reassemble the complete native call ledger from the three disjoint
    # site sets. This binds the page to every symbol and every R_MIPS_26.
    names = {r["address"]: r["symbol"] for r in layout}
    extension = {r["address"] for r in extra}
    calls = match.rows(A / "calls.tsv")
    for r in match.rows(B / "calls.tsv"):
        calls.append(dict(**r, symbol=names[r["target"]], scope="local"))
    for r in match.rows(B / "boundary.tsv"):
        if r["direction"] == "out":
            calls.append(
                dict(
                    owner=r["entry"],
                    site=r["site"],
                    op=r["op"],
                    target=r["target"],
                    symbol=r["symbol"],
                    scope="local" if r["target"] in names else "external",
                )
            )
    calls.sort(key=lambda r: int(r["site"], 0))
    keys = ("owner", "site", "op", "target", "symbol", "scope")
    packed = (
        "\t".join(keys)
        + "\n"
        + "".join("\t".join(r[k] for k in keys) + "\n" for r in calls)
    )
    if (
        len(set(r["site"] for r in calls)) != m["r26"]
        or len(calls) != m["r26"]
        or sum(r["scope"] == "local" for r in calls) != m["internal_r26"]
        or digest(packed.encode()) != info["calls_sha256"]
    ):
        raise ValueError("animation call ledger disagrees with native build")
    helpers = []
    for r in extra:
        pc = r["address"]
        owners = [e for e in calls if e["target"] == pc]
        if not owners or any(
            e["owner"] in extension or e["symbol"] != r["symbol"] for e in owners
        ):
            raise ValueError("invalid core-to-helper call")
        helpers.append(
            dict(
                pc=pc,
                name=r["symbol"],
                size=int(r["size"]),
                sha=r["original_sha256"],
                adjacent=lo <= int(pc, 0) < hi,
                src="matching/animation/" + r["unit"] + ".c",
                callers=[
                    dict(pc=e["owner"], site=e["site"], name=names[e["owner"]])
                    for e in owners
                ],
                calls=[e for e in calls if e["owner"] == pc],
            )
        )
    return dict(
        info=info,
        helpers=helpers,
        body=body,
        text=text,
        tablebytes=tablebytes,
        tables=len(tables),
        external=len(set(r["target"] for r in calls if r["scope"] == "external")),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--iso", type=Path)
    src.add_argument("--elf", type=Path)
    p.add_argument("--build", type=Path, required=True)
    p.add_argument("--repeat", type=Path, required=True)
    args = p.parse_args()
    promote(match.original_elf(args), args.build, args.repeat)
    report()
