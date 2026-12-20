"""Promote mutually verified GNU/MW results to the incremental SP battle ledger."""

import argparse
import hashlib
import json
from pathlib import Path

import audit
import core_graph
import match
import mwlink
import queue_graph
from world_graph import stages

B = match.BATTLE
M = match.HERE


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def source_hash():
    h = hashlib.sha256()
    for root in (M, B):
        for path in sorted(root.iterdir()):
            if path.suffix in (".c", ".h", ".cpp", ".ld") or path.name in (
                "layout.tsv",
                "tables.tsv",
            ):
                h.update(path.relative_to(M).as_posix().encode() + b"\0")
                h.update(hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()


def checked_rows(specs, result, previous):
    """Every registered range must match and every previous hash must be retained."""
    if not specs or len(specs) != len(result):
        raise ValueError("incomplete ledger")
    for spec, r in zip(specs, result):
        if (
            any(r[k] != v for k, v in spec.items())
            or r["status"] != "MATCH"
            or (
                r["first_difference"] != "-"
                or r["size"] != r["compiled"]
                or r["original_sha256"] != r["compiled_sha256"]
                or len(bytes.fromhex(r["original_sha256"])) != 32
            )
        ):
            raise ValueError("unverified record: " + spec["symbol"])
    by_name = {r["symbol"]: r for r in result}
    if len(by_name) != len(result):
        raise ValueError("duplicate symbol")
    for r in previous:
        if by_name.get(r["symbol"]) != r:
            raise ValueError("modified historical range: " + r["symbol"])


def check_native(ref, mw, report, ranges):
    data = mw.read_bytes()
    if (
        report["result"] != "MATCH"
        or report["elf_sha256"] != digest(data)
        or int(report["regions"]) != len(ranges)
        or int(report["checked_bytes"]) != sum(map(len, ranges.values()))
    ):
        raise ValueError("MWLDPS2 report mismatch")
    main = mwlink.section(data, "MAIN")
    if stages(main) != stages(ref):
        raise ValueError("different world dispatch")
    if core_graph.SCENE_TABLE in ranges and core_graph.scenes(
        main
    ) != core_graph.scenes(ref):
        raise ValueError("different scene dispatch")
    if core_graph.ACTOR_TABLE in ranges and core_graph.actors(
        main
    ) != core_graph.actors(ref):
        raise ValueError("different actor dispatch")
    if core_graph.CHILD in ranges and list(core_graph.child_routes(main)) != list(
        core_graph.child_routes(ref)
    ):
        raise ValueError("different child dispatch")
    # The MW ELF has a sparse, zero-padded MAIN. Only count the GNU ranges.
    end = 0
    for addr, blob in sorted(ranges.items()):
        start = addr - mwlink.BASE
        if (
            start < end
            or any(main[end:start])
            or main[start : start + len(blob)] != blob
        ):
            raise ValueError(f"unexpected MW bytes at {addr:#x}")
        end = start + len(blob)
    if any(main[end:]):
        raise ValueError("trailing MW data")
    return main


def record(args):
    text = match.reference(args)
    layout, tables = match.specs(True)
    folder = args.build
    blob = (folder / "joined.elf").read_bytes()
    ranges = match.joined_ranges(blob, text, layout, tables)
    symbols = match.text_symbols(folder, "joined.elf")
    if symbols != {r["symbol"]: (int(r["address"], 0), int(r["size"])) for r in layout}:
        raise ValueError("GNU ELF symbol mismatch")
    if args.repeat:
        for name in ["report.tsv", "tables.tsv", "joined.elf", "menu-calls.tsv"]:
            if (folder / name).read_bytes() != (args.repeat / name).read_bytes():
                raise ValueError("independent rebuild differs: " + name)
    verified = {}
    for specs, tsv, report in [
        (layout, "baseline.tsv", "report.tsv"),
        (tables, "data-baseline.tsv", "tables.tsv"),
    ]:
        full = match.rows(folder / report)
        frozen = match.rows(M / tsv)
        checked_rows(specs, full, frozen + match.rows(B / tsv))
        for row in full:
            at = int(row["address"], 0) - mwlink.BASE
            if digest(text[at : at + int(row["size"])]) != row["original_sha256"]:
                raise ValueError("incorrect original hash: " + row["symbol"])
        verified[tsv] = [r for r in full if r not in frozen]
    core = core_graph.inventory(text, layout)
    writers = list(core_graph.sprite_writers(text))
    if not any(r["symbol"] == "emit_sprite" for r in layout):
        raise ValueError("missing sprite renderer")
    calls = list(core_graph.direct_calls(text, core))
    enqueues = list(queue_graph.enqueues(text, core, calls))
    queue_graph.position_writes(text)
    pairs = match.rows(args.mw / "mwlink.tsv")
    if not pairs or not any(r["compiler"] == match.DEFAULT_COMPILER for r in pairs):
        raise ValueError("missing primary MW build")
    for report in pairs:
        if int(report["functions"]) != len(layout):
            raise ValueError("MW function count")
        name = report["compiler"][-6:] + "-" + report["linker_from"][-6:] + ".elf"
        main = check_native(text, args.mw / name, report, ranges)
        if list(core_graph.sprite_writers(main)) != writers:
            raise ValueError("different sprite dispatch")
        if list(queue_graph.enqueues(main, core, calls)) != enqueues:
            raise ValueError("different script queue arguments")
        queue_graph.position_writes(main)
    failures = list(audit.negative_tests(blob, text, layout, tables))
    verified.update(
        {
            "negative.tsv": failures,
            "mwlink.tsv": pairs,
            "core.tsv": core,
            "sprite-branches.tsv": writers,
            "calls.tsv": calls,
            "queues.tsv": enqueues,
            "positions.tsv": list(queue_graph.position_rows(text)),
        }
    )
    verified["actor-states.tsv"] = [
        dict(state=k, label=hex(label), entry=hex(pc))
        for k, (label, pc) in core_graph.actors(text).items()
    ]
    verified["view-layouts.tsv"] = list(core_graph.view_layouts(text))
    verified["child-routes.tsv"] = list(core_graph.child_routes(text))
    for table, hist in [
        ("baseline.tsv", "milestones.tsv"),
        ("data-baseline.tsv", "table-history.tsv"),
    ]:
        names = {r["symbol"]: r["first"] for r in match.rows(B / hist)}
        verified[hist] = [
            dict(symbol=r["symbol"], first=names.get(r["symbol"], args.step))
            for r in verified[table]
        ]
    info = dict(
        step=args.step,
        source_sha256=source_hash(),
        reference_sha256=match.ELF_SHA,
        gnu_sha256=digest(blob),
        repeat=bool(args.repeat),
        bytes=sum(map(len, ranges.values())),
        regions=len(ranges),
        objects=len({r["unit"] for r in layout + tables}),
        vu=core_graph.vector_counts(text, verified["core.tsv"]),
    )
    if max(r["first"] for r in verified["milestones.tsv"]) != args.step:
        raise ValueError("milestone must correspond to the last new functions")
    for path, rows in verified.items():
        match.write_report(B / path, rows)
    info["core_sha256"] = digest((B / "core.tsv").read_bytes())
    info["sprite_sha256"] = digest((B / "sprite-branches.tsv").read_bytes())
    info["calls_sha256"] = digest((B / "calls.tsv").read_bytes())
    info["actor_sha256"] = digest((B / "actor-states.tsv").read_bytes())
    info["view_sha256"] = digest((B / "view-layouts.tsv").read_bytes())
    info["child_sha256"] = digest((B / "child-routes.tsv").read_bytes())
    info["queue_sha256"] = digest((B / "queues.tsv").read_bytes())
    info["position_sha256"] = digest((B / "positions.tsv").read_bytes())
    (B / "build.json").write_text(json.dumps(info, indent=2) + "\n")
    print(
        args.step,
        len(layout),
        "functions,",
        info["bytes"],
        "verified bytes,",
        len(failures),
        "mutations detected",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    sources = p.add_mutually_exclusive_group(required=True)
    sources.add_argument("--iso", type=Path)
    sources.add_argument("--elf", type=Path)
    p.add_argument("--step", required=True)
    p.add_argument("--build", type=Path, required=True)
    p.add_argument("--mw", type=Path, required=True)
    p.add_argument("--repeat", type=Path)
    record(p.parse_args())
