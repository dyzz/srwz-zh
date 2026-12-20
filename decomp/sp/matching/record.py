"""Promote mutually verified GNU/MW results to the incremental SP battle ledger."""

import argparse
import hashlib
import json
import re
import struct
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


def check_native(ref, mw, report, ranges, *, animation=None):
    data = mw.read_bytes()
    if (
        report["result"] != "MATCH"
        or report["elf_sha256"] != digest(data)
        or int(report["regions"]) != len(ranges)
        or int(report["checked_bytes"]) != sum(map(len, ranges.values()))
    ):
        raise ValueError("MWLDPS2 report mismatch")
    main = mwlink.section(data, "MAIN")
    addresses = None
    child = {}
    if animation is not None:
        layout, tables = animation
        addresses = {r["symbol"]: int(r["address"], 0) for r in layout + tables}
        start = addresses["tick_child"]
        size = next(int(r["size"]) for r in layout if r["symbol"] == "tick_child")
        child = dict(start=start, end=start + size, matrix=addresses["combine_matrix"])
    if stages(main, addresses) != stages(ref, addresses):
        raise ValueError("different world dispatch")
    if (addresses or core_graph.SCENE_TABLE in ranges) and core_graph.scenes(
        main, addresses
    ) != core_graph.scenes(ref, addresses):
        raise ValueError("different scene dispatch")
    if (addresses or core_graph.ACTOR_TABLE in ranges) and core_graph.actors(
        main, addresses
    ) != core_graph.actors(ref, addresses):
        raise ValueError("different actor dispatch")
    if list(core_graph.child_routes(main, **child)) != list(
        core_graph.child_routes(ref, **child)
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


def verify_core_calls(blob, text, layout, tables):
    """Require an actual function definition at every internal J or JAL.

    Recover external names from the relocation, even when several ABI names
    point at the same address. Never infer a symbol from proximity.
    """
    lo, hi = core_graph.CORE
    names = {int(r["address"], 0): r["symbol"] for r in layout}
    imported = re.findall(r"(\w+)\s*=\s*(0x[0-9a-fA-F]+)", match.linker_symbols(True))
    if any(lo <= int(pc, 0) < hi for _, pc in imported):
        raise ValueError("absolute battle entry in linker symbols")
    syms = list(mwlink.symbols(blob, tables=tables))
    calls = {}
    for site, info in struct.iter_unpack("<II", mwlink.section(blob, ".relMAIN")):
        if lo <= site < hi and info & 255 == 4:  # R_MIPS_26
            if site in calls or info >> 8 >= len(syms):
                raise ValueError(f"invalid call relocation at {site:#x}")
            calls[site] = syms[info >> 8]
    external = {}
    for pc in range(lo, hi, 4):
        word = core_graph.word(text, pc)
        if word >> 26 not in (2, 3):
            continue
        target = core_graph.direct_target(word)
        if pc not in calls:
            raise ValueError(f"missing call relocation at {pc:#x}")
        name, addr, _, kind, section = calls.pop(pc)
        if addr != target:
            raise ValueError(f"wrong call target at {pc:#x}")
        if lo <= target < hi:
            if not (kind == 2 and 0 < section < 0xFF00 and names.get(target) == name):
                raise ValueError(f"undefined internal call at {pc:#x}")
        elif external.setdefault(target, name) != name:
            raise ValueError(f"ambiguous external symbol at {target:#x}")
    if calls:
        raise ValueError("extra battle call relocations")
    return external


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
    window = core_graph.window_proof(text, core, layout, ranges)
    if window["sha256"] != core_graph.CORE_SHA256:
        raise ValueError("battle window checksum")
    writers = list(core_graph.sprite_writers(text))
    if not any(r["symbol"] == "emit_sprite" for r in layout):
        raise ValueError("missing sprite renderer")
    calls = list(core_graph.direct_calls(text, core))
    enqueues = list(queue_graph.enqueues(text, core, calls))
    queue_graph.position_writes(text)
    pairs = match.rows(args.mw / "mwlink.tsv")
    if not pairs or not any(r["compiler"] == match.DEFAULT_COMPILER for r in pairs):
        raise ValueError("missing primary MW build")
    boundary = None
    for report in pairs:
        if int(report["functions"]) != len(layout):
            raise ValueError("MW function count")
        name = report["compiler"][-6:] + "-" + report["linker_from"][-6:] + ".elf"
        path = args.mw / name
        main = check_native(text, path, report, ranges)
        external = verify_core_calls(path.read_bytes(), text, layout, tables)
        edges = list(core_graph.boundary_calls(text, core, external))
        if boundary is not None and boundary != edges:
            raise ValueError("different battle entry or dependency")
        boundary = edges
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
            "boundary.tsv": boundary,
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
        window=window,
    )
    if max(r["first"] for r in verified["milestones.tsv"]) != args.step:
        raise ValueError("milestone must correspond to the last new functions")
    for path, rows in verified.items():
        match.write_report(B / path, rows)
    info["core_sha256"] = digest((B / "core.tsv").read_bytes())
    info["sprite_sha256"] = digest((B / "sprite-branches.tsv").read_bytes())
    info["calls_sha256"] = digest((B / "calls.tsv").read_bytes())
    info["boundary_sha256"] = digest((B / "boundary.tsv").read_bytes())
    info["negative_sha256"] = digest((B / "negative.tsv").read_bytes())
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
