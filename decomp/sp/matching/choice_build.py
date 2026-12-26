"""Extend all three battle links to the exclusive callees of the setup code."""

from collections import defaultdict
import hashlib
import re
from struct import iter_unpack

import core_graph as cg
import match
import mwlink
import setup_build as sb

W = sb.V.parent / "choices"
ED = sb.ED
UNITS = {r["unit"] for r in match.rows(W / "layout.tsv")}


def settings(key):
    layout, tables = sb.settings(key)
    parent = {r["symbol"]: r[key] for r in match.rows(sb.V / "imports.tsv")}
    for r in match.rows(W / "layout.tsv"):
        if r["unit"] != r["symbol"] or r[key] != parent[r["symbol"]]:
            raise ValueError("unexpected choice helper")
        layout.append(
            dict(
                unit=r["unit"],
                symbol=r["symbol"],
                address=r[key],
                size=r["size"],
                align_end="16",
            )
        )
    for r in match.rows(W / "tables.tsv"):
        n = r["sp_size"] if key == "sp" else r["size"]
        tables.append(
            dict(
                unit=r["unit"],
                symbol=r["symbol"],
                address=r[key],
                size=n,
                section=r["section"],
            )
        )
    for a in (layout, tables):
        a.sort(key=lambda r: int(r["address"], 0))
    prev = 0
    for r in sorted(layout + tables, key=lambda r: int(r["address"], 0)):
        addr = int(r["address"], 0)
        n = int(r["size"])
        alignment = 4 if "section" in r else 16
        if addr % alignment or n <= 0 or n % 4 or addr < prev:
            raise ValueError("overlapping animation sections")
        prev = addr + n
    if len({r["symbol"] for r in layout + tables}) != len(layout) + len(tables):
        raise ValueError("duplicate symbols")
    return layout, tables


def source_digest(key):
    h = hashlib.sha256(bytes.fromhex(sb.source_digest(key)))
    files = list(match.sources([W], UNITS)) + [
        W / f for f in ("layout.tsv", "tables.tsv", "imports.tsv")
    ]
    for f in sorted(files):
        h.update(f.name.encode() + b"\0")
        h.update(hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def imports_for(key, objects, layout, tables):
    base = [o for o in objects if o.stem not in UNITS]
    old = sb.imports_for(key, base, *sb.settings(key))
    extras = {r["symbol"]: int(r[key], 0) for r in match.rows(W / "imports.tsv")}
    labels = {r["symbol"]: int(r["address"], 0) for r in layout + tables}
    externals = {n: int(v, 0) for n, v in re.findall(r"(\w+) = (0x[0-9a-f]+);", old)}
    for n in UNITS:
        if externals.pop(n) != labels[n]:
            raise ValueError("helper address drift")
    if externals.keys() & extras.keys():
        raise ValueError("choice import already exists")
    externals.update(extras)
    needed = {
        n
        for o in objects
        for n, _, _, _, idx in mwlink.symbols(o.read_bytes(), unit=o.stem)
        if n and not idx
    }
    if (needed | {"_gp"}) - labels.keys() != externals.keys():
        raise ValueError("wrong dependency set")
    areas = [match.span_bounds(g) for g in match.spans(layout)]
    areas.extend(
        (labels[r["symbol"]], labels[r["symbol"]] + int(r["size"])) for r in tables
    )
    if any(
        n in labels or any(lo <= a < hi for lo, hi in areas)
        for n, a in externals.items()
    ):
        raise ValueError("import aliases mapped bytes")
    return "".join(f"{n} = {v:#x};\n" for n, v in sorted(externals.items()))


def graph(text, layout, *, key):
    """Check the caller boundary before and after adding the three helpers."""
    end = cg.MAIN_END if key == "sp" else sb.z.EDITIONS[key].main_end
    if len(text) < end - cg.BASE:
        raise ValueError("short main program")
    names = {int(r["address"], 0): r["symbol"] for r in layout}
    inside = {
        pc: entry
        for r in layout
        for entry in [int(r["address"], 0)]
        for pc in range(entry, entry + int(r["size"]), 4)
    }
    new = {entry for entry, n in names.items() if n in UNITS}
    uses = defaultdict(list)
    indirect = []
    for i, (v,) in enumerate(iter_unpack("<I", memoryview(text)[: end - cg.BASE])):
        site = cg.BASE + i * 4
        if v >> 26 not in (2, 3):
            if site in inside and v & 0xFC00003F == 9:
                indirect.append(site)
            continue
        target = cg.direct_target(v)
        if target in inside and target not in names:
            raise ValueError("direct transfer into function")
        uses[target].append(site)
    exclusive = {
        pc
        for pc, sites in uses.items()
        if (pc not in names or pc in new)
        and all(s in inside and inside[s] not in new for s in sites)
    }
    if new != exclusive:
        raise ValueError(f"unexpected exclusive callees: {new ^ exclusive}")
    helpers = {}
    shared = {}
    for dest, sites in sorted(uses.items()):
        owned = [s for s in sites if s in inside]
        remaining = [s for s in sites if s not in inside]
        if dest in new:
            if len(owned) != 1 or remaining:
                raise ValueError("shared helper")
            helpers[names[dest]] = dict(
                site=hex(owned[0]), owner=names[inside[owned[0]]]
            )
        elif owned and dest not in names:
            if not remaining:
                raise ValueError(f"unclaimed exclusive callee {dest:#x}")
            shared[hex(dest)] = dict(
                calls=len(owned), outside=len(remaining), example=hex(remaining[0])
            )
    if indirect != ([0x2E9EFC] if key == "sp" else []):
        raise ValueError("unresolved animation callback")
    phases = (
        {names[pc]: n for pc, n in cg.phase_targets(text).items()} if indirect else {}
    )
    return dict(
        helpers=helpers, shared=shared, indirect=list(map(hex, indirect)), phases=phases
    )


def verify_window(text, layout, ranges, *, key):
    window = sb.verify_window(text, layout, ranges, key=key)
    for r in layout:
        if r["unit"] not in UNITS:
            continue
        p = int(r["address"], 0)
        n = int(r["size"])
        end = (p + n + 15) & ~15
        (extent,) = cg.extents(text, (p, end))
        if extent[:2] != (p, n) or ranges.get(p) != text[p - cg.BASE : end - cg.BASE]:
            raise ValueError("bad helper extent or alignment")
    window["choices"] = graph(text, layout, key=key)
    return window


if __name__ == "__main__":
    sb.build(
        sb.options(__doc__),
        specs=settings,
        fingerprint=source_digest,
        dependencies=imports_for,
        verify=verify_window,
        extra_roots=(W,),
    )
