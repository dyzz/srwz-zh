"""Validate both mainline rebuilds and explain every changed word using input REL."""

import argparse
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import tempfile

import animation_build as ab
import animation_record as ar
import audit
import core_graph as cg
import mainline_build as z
import match
import mwlink
import queue_graph
import record
from record import digest

Z = z.Z
KINDS = {2: "r32", 4: "r26", 5: "hi16", 6: "lo16", 7: "gprel16"}


@dataclass
class Region:
    data: bytes
    # Entries refer to original input objects, including target name and addend.
    rel: dict


def regions(native, objects, layout, tables):
    """Recover unrelocated words from the exact REL stream audited by mwlink."""
    data = mwlink.section(native, "MAIN")
    final = {n: a for n, a, *_ in mwlink.symbols(native, tables=tables)}
    aliases = {
        int(r["address"], 0): r["symbol"]
        for r in tables
        if r["symbol"].endswith("_cases")
    }
    fixups = {}
    for obj in objects:
        for pc, k, sym, raw, low in mwlink.input_relocs(
            obj.read_bytes(), final, unit=obj.stem
        ):
            if (
                k not in KINDS
                or pc in fixups
                or mwlink.relocated(k, raw, final[sym], final["_gp"], low)
                != cg.word(data, pc)
            ):
                raise ValueError(f"invalid input relocation at {pc:#x}")
            # Compiler-generated @NN names are local to a translation unit.
            target = aliases[final[sym]] if "::@" in sym else sym
            fixups[pc] = (k, target, raw, low)
    result = {}
    for r in layout + tables:
        start, n = int(r["address"], 0), int(r["size"])
        rel = {
            p - start: fixups.pop(p) for p in range(start, start + n, 4) if p in fixups
        }
        off = start - cg.BASE
        result[r["symbol"]] = Region(data[off : off + n], rel)
    if fixups:
        raise ValueError("relocations outside registered functions or data")
    return result


def changes(left, right):
    """Two links of a single object must differ only at matching REL sites."""
    if len(left.data) != len(right.data) or left.rel != right.rel:
        raise ValueError("input layout or relocations differ")
    for p in range(0, len(left.data), 4):
        if left.data[p : p + 4] != right.data[p : p + 4]:
            if p not in left.rel:
                raise ValueError(f"unexplained word at +{p:#x}")
            kind, symbol, _, _ = left.rel[p]
            yield p, KINDS[kind], symbol


def vs_sp(left, right):
    """A stricter comparison than masking all immediates or branch destinations."""
    size = min(len(left.data), len(right.data))
    for p in range(0, size, 4):
        a, b = left.rel.get(p), right.rel.get(p)
        if a != b or (a is None and left.data[p : p + 4] != right.data[p : p + 4]):
            return "changed", hex(p)
    if len(left.data) != len(right.data):
        return "changed", hex(size)
    return ("identical" if left.data == right.data else "relocated"), "-"


def inspect_build(folder, objects, ref, layout, tables, receipt):
    original, text = ref
    image = (folder / "joined.elf").read_bytes()
    native = (folder / "native.elf").read_bytes()
    ranges = match.joined_ranges(image, text, layout, tables)
    if match.text_symbols(folder, "joined.elf") != {
        r["symbol"]: (int(r["address"], 0), int(r["size"])) for r in layout
    }:
        raise ValueError("wrong GNU function addresses or lengths")
    detail = mwlink.audit(
        native, objects, layout, ranges, original, animation_tables=tables
    )
    record.check_native(
        text, folder / "native.elf", detail, ranges, animation=(layout, tables)
    )
    imports = (folder / "imports.ld").read_text()
    calls = ab.verify_calls(native, text, layout, tables, imports)
    if (
        detail != receipt["mw"]
        or digest(original) != receipt["reference_sha256"]
        or len(objects) != receipt["objects"]
        or digest(image) != receipt["gnu_sha256"]
        or digest(imports.encode()) != receipt["imports_sha256"]
        or calls != match.rows(folder / "calls.tsv")
        or digest((folder / "calls.tsv").read_bytes()) != receipt["calls_sha256"]
    ):
        raise ValueError("stale joint build receipt")
    for rows, name in [(layout, "report.tsv"), (tables, "tables.tsv")]:
        verified = match.rows(folder / name)
        record.checked_rows(rows, verified, [])
        for r in verified:
            idx = int(r["address"], 0) - cg.BASE
            if digest(text[idx : idx + int(r["size"])]) != r["original_sha256"]:
                raise ValueError("wrong isolated reference bytes: " + r["symbol"])
    return ranges, regions(native, objects, layout, tables), calls


def check_meter_label(left, right, address):
    """The only b50/b52 difference is the name of one local case table.

    Verify the complete files and the typed symbol. Never rewrite either
    input, ignore other metadata, or relax comparison of the load image.
    """
    labels = (b"@499", b"@491")
    offsets = []
    for data, name in zip((left, right), labels):
        (section,) = [s for s in match.elf_sections(data) if s[0] == ".strtab"]
        _, kind, flags, _, start, size = section
        strings = data[start : start + size]
        symbols = [
            (addr, n, typ)
            for sym, addr, n, typ, idx in mwlink.symbols(data)
            if idx and sym == name.decode()
        ]
        token = b"\0" + name + b"\0"
        if (
            kind != 3
            or flags
            or strings.count(token) != 1
            or symbols != [(address, 32, 1)]
        ):
            raise ValueError("unexpected meter switch symbol")
        offsets.append(start + strings.index(token) + len(name))
    i, j = offsets
    if i != j or left[:i] != right[:j] or left[i + 1 :] != right[j + 1 :]:
        raise ValueError("compiler differences outside the meter label")
    return i


def compare_objects(first, second):
    objects = [sorted((folder / "objects").glob("*.o")) for folder in (first, second)]
    names = sorted({r["unit"] + ".o" for r in match.rows(Z / "layout.tsv")})
    if any([p.name for p in group] != names for group in objects):
        raise ValueError("unexpected compiler inputs")
    for left, right in zip(*objects):
        a, b = left.read_bytes(), right.read_bytes()
        if left.name == "z_target_meters.o":
            check_meter_label(a, b, 0)
        elif a != b:
            raise ValueError("compiler object difference: " + left.name)


def compare_builds(key, ref, first, second):
    layout, tables = z.specs(key)
    left = first / key
    right = second / key
    meter = next(int(t["address"], 0) for t in tables if t["symbol"] == "meter_cases")
    offsets = {
        name: check_meter_label(
            (left / name).read_bytes(), (right / name).read_bytes(), meter
        )
        for name in ("joined.elf", "native.elf")
    }
    for filename in (
        "imports.ld",
        "report.tsv",
        "tables.tsv",
        "calls.tsv",
        "world.tsv",
    ):
        if (left / filename).read_bytes() != (right / filename).read_bytes():
            raise ValueError(f"{key}: independent builds differ at {filename}")
    results = []
    hashes = {}
    for folder, compiler in zip((left, right), ab.BUILDS.values()):
        receipt = json.loads((folder / "receipt.json").read_text())
        objs = sorted((folder.parent / "objects").glob("*.o"))
        if (
            receipt.pop("compiler") != compiler
            or receipt["edition"] != key
            or receipt["source_sha256"] != z.source_digest()
            or receipt["object_sha256"] != z.object_hash(objs)
            or (folder / "imports.ld").read_text()
            != z.imports_for(key, objs, layout, tables)
        ):
            raise ValueError(f"{key}: wrong compiler, inputs or imports")
        ranges, parts, calls = inspect_build(folder, objs, ref, layout, tables, receipt)
        if receipt["window"] != z.verify_bounds(
            ref[1], layout, ranges, spec=z.EDITIONS[key]
        ):
            raise ValueError("incomplete mainline window")
        hashes[compiler] = dict(
            objects=receipt.pop("object_sha256"),
            gnu=receipt.pop("gnu_sha256"),
            mw=receipt["mw"].pop("elf_sha256"),
        )
        results.append((receipt, parts, calls))
    if results[0] != results[1]:
        raise ValueError("different loaded bytes, REL records or proofs")
    receipt, parts, calls = results[0]
    image = (left / "joined.elf").read_bytes()
    probes = audit.check_mutations(
        image, ref[1], layout, tables, ar.cases(layout, tables)
    )
    receipt["mutations"] = dict(Counter(r["role"] for r in probes))
    receipt["products"] = hashes
    receipt["meter_label_offsets"] = offsets
    return receipt, parts, calls


def sp_regions(args):
    layout, tables = ab.specs()
    folder = args.sp_build
    receipt = json.loads((folder / "receipt.json").read_text())
    sp = ar.report()["info"]
    if any(
        receipt[k] != sp[k]
        for k in ("gnu_sha256", "source_sha256", "reference_sha256", "mw", "window")
    ):
        raise ValueError("SP comparison build does not match RE1-T")
    objects = sorted((folder / "objects").glob("*.o"))
    original = match.original_elf(args)
    ref = original, original[0x980 : 0x980 + 0x3CAD80]
    _, blocks, _ = inspect_build(folder, objects, ref, layout, tables, receipt)
    return blocks


def combine(parts, sp):
    rows = []
    delta = []
    for r in match.rows(Z / "layout.tsv") + match.rows(Z / "tables.tsv"):
        name = r["symbol"]
        a, b = [parts[key][name] for key in z.EDITIONS]
        diff = list(changes(a, b))
        entry = dict(
            symbol=name,
            original_sha256=digest(a.data),
            best_sha256=digest(b.data),
            changed_words=len(diff),
        )
        if name in sp:
            entry["sp"], entry["first_sp_difference"] = vs_sp(a, sp[name])
        else:
            entry.update(sp="absent", first_sp_difference="-")
        rows.append(entry)
        delta.extend(
            dict(symbol=name, offset=hex(offset), kind=kind, target=target)
            for offset, kind, target in diff
        )
    return rows, delta


def call_rows(calls):
    """One instruction offset per source function is enough for both releases."""
    combined = []
    for key, edges in calls.items():
        owners = {r["address"]: r["symbol"] for r in z.specs(key)[0]}
        rows = [
            dict(
                owner=owners[r["owner"]],
                offset=hex(int(r["site"], 0) - int(r["owner"], 0)),
                op=r["op"],
                symbol=r["symbol"],
                scope=r["scope"],
            )
            for r in edges
        ]
        if combined and rows != combined:
            raise ValueError("different direct call records")
        combined = rows
    return combined


def queue_rows(key, text, calls):
    """Use each original instruction stream, including branch delay slots."""
    layout, _ = z.specs(key)
    names = {r["address"]: r["symbol"] for r in layout}
    target = next(int(a, 0) for a, n in names.items() if n == "queue_op")
    for r in queue_graph.enqueues(text, layout, calls, target=target):
        start = int(r["owner"], 0)
        r["owner"] = names[r["owner"]]
        for k in ("site", "pointer", "code_pc", "size_pc"):
            r[k] = hex(int(r[k], 0) - start)
        yield r


def check_queues(rows, calls, layout):
    """Check every site, then compare the C requests and SP's own EE record."""
    units = {r["symbol"]: r for r in layout}
    files = {p.stem: p for p in z.source_files() if p.suffix == ".c"}
    sites = [(r["owner"], r["offset"]) for r in calls if r["symbol"] == "queue_op"]
    if not sites or sites != [(r["owner"], r["site"]) for r in rows]:
        raise ValueError("wrong queue call sites")
    signatures = []
    for r in rows:
        owner = r["owner"]
        if queue_graph.SCRIPTS.get(int(r["displacement"])) != r["queue"]:
            raise ValueError("queue displacement mismatch")
        for k in ("pointer", "code_pc", "size_pc"):
            p = int(r[k], 0)
            if p & 3 or not 0 <= p < int(units[owner]["size"]):
                raise ValueError("misplaced queue argument")
        signatures.append((owner, r["queue"], int(r["code"]), int(r["bytes"])))
    sp = {r["symbol"]: r["address"] for r in ab.specs()[0]}
    requests = []
    for owner in sorted({r["owner"] for r in rows}):
        src = files[units[owner]["unit"]].read_text()
        # These callers share their source with SP and retain its PC markers.
        marker = f"/* {int(sp[owner], 0):08X} */"
        args = queue_graph.source_requests(src, marker, mainline=True)
        requests.extend((owner, *a) for a in args)
    if Counter(signatures) != Counter(requests):
        raise ValueError("mainline C queue calls disagree with original code")
    by_pc = {pc: n for n, pc in sp.items()}
    sp_rows = match.rows(match.BATTLE / "queues.tsv")
    if signatures != [
        (by_pc[r["owner"]], r["queue"], int(r["code"]), int(r["bytes"]))
        for r in sp_rows
    ]:
        raise ValueError("different static queue requests in SP")
    return dict(
        callers=len({s[0] for s in signatures}),
        **Counter(s[1] for s in signatures),
    )


def promote(args):
    compare_objects(args.build, args.repeat)
    parts = {}
    details = {}
    edges = {}
    queues = {}
    for key in z.EDITIONS:
        ref = z.reference(args, key)
        details[key], parts[key], edges[key] = compare_builds(
            key, ref, args.build, args.repeat
        )
        queues[key] = list(queue_rows(key, ref[1], edges[key]))
    if queues["original"] != queues["best"]:
        raise ValueError("different queue requests")
    if any(
        len({d["products"][c]["objects"] for d in details.values()}) != 1
        for c in ab.BUILDS.values()
    ):
        raise ValueError("the two editions did not use the same objects")
    baseline, delta = combine(parts, sp_regions(args))
    calls = call_rows(edges)
    proof = dict(
        step="RE1-U",
        compilers=list(ab.BUILDS.values()),
        source_sha256=z.source_digest(),
        sp_sha256=digest((ab.A / "build.json").read_bytes()),
        editions=details,
    )
    # Validate the complete offline projection before replacing any ledger.
    with tempfile.TemporaryDirectory(dir=match.ROOT / "work") as tmp:
        directory = Path(tmp)
        outputs = {
            "baseline.tsv": baseline,
            "changes.tsv": delta,
            "calls.tsv": calls,
            "queues.tsv": queues["original"],
        }
        for filename, rows in outputs.items():
            match.write_report(directory / filename, rows)
        proof["ledgers"] = {f: digest((directory / f).read_bytes()) for f in outputs}
        (directory / "build.json").write_text(json.dumps(proof, indent=2) + "\n")
        report(directory)
        for name in [*outputs, "build.json"]:
            (Z / name).write_bytes((directory / name).read_bytes())
    print(json.dumps(proof, indent=2))


def verify_calls(key, calls, layout, details):
    """Expand the compact common ledger and recover the linker-checked digest."""
    targets = {r["symbol"]: r[key] for r in match.rows(Z / "imports.tsv")}
    funcs = {r["symbol"]: r for r in layout}
    targets.update({n: r["address"] for n, r in funcs.items()})
    rows = []
    sites = set()
    for e in calls:
        r = funcs[e["owner"]]
        offset = int(e["offset"], 0)
        site = int(r["address"], 0) + offset
        scope = "local" if e["symbol"] in funcs else "external"
        if (
            site in sites
            or not 0 <= offset < int(r["size"])
            or offset & 3
            or scope != e["scope"]
            or e["op"] not in ("j", "jal")
        ):
            raise ValueError("invalid mainline call")
        sites.add(site)
        rows.append(
            [r["address"], hex(site), e["op"], targets[e["symbol"]], e["symbol"], scope]
        )
    raw = "owner\tsite\top\ttarget\tsymbol\tscope\n" + "".join(
        "\t".join(r) + "\n" for r in rows
    )
    if (
        digest(raw.encode()) != details["calls_sha256"]
        or len(sites) != details["mw"]["r26"]
        or sum(r[-1] == "local" for r in rows) != details["mw"]["internal_r26"]
    ):
        raise ValueError("incorrect mainline call ledger")
    return len({r[3] for r in rows if r[-1] == "external"})


def verify_detail(key, details, source, calls):
    spec = z.EDITIONS[key]
    layout, tables = z.specs(key)
    lo, hi = spec.window
    core = [r for r in layout if lo <= int(r["address"], 0) < hi]
    spans = list(map(match.span_bounds, match.spans(layout)))
    body = sum(int(r["size"]) for r in core)
    size = sum(b - a for a, b in spans)
    data = sum(int(r["size"]) for r in tables)
    w, m = details["window"], details["mw"]
    need = dict(
        start=hex(lo),
        end=hex(hi),
        size=hi - lo,
        functions=len(core),
        body=body,
        padding=hi - lo - body,
        gaps=sum(int(r["size"]) % 16 != 0 for r in core),
    )
    if (
        details["edition"] != key
        or details["reference_sha256"] != spec.sha256
        or details["source_sha256"] != source
        or any(w[k] != v for k, v in need.items())
        or details["objects"] != len({r["unit"] for r in layout})
        or details["mutations"] != Counter(ar.cases(layout, tables).values())
        or m["result"] != "MATCH"
        or m["menu_sites"]
        or m["functions"] != len(layout)
        or m["checked_bytes"] != size + data
        or m["regions"] != len(spans) + len(tables)
        or not m["same_comment"]
        or m["hi16"] != m["lo16"]
        or m["r32"]
        != sum(int(r["size"]) // 4 for r in tables if r["symbol"].endswith("_cases"))
    ):
        raise ValueError("stale mainline evidence for " + key)
    return dict(
        member=spec.member,
        gnu=details["products"][ab.BUILDS["b50"]]["gnu"],
        window=w,
        external=verify_calls(key, calls, layout, details),
        text=size,
        data=data,
        body=sum(int(r["size"]) for r in layout),
        mw=m,
        mutations=sum(details["mutations"].values()),
    )


def report(folder=Z):
    """Offline integrity checks and data for the comparison on the progress page."""
    info = json.loads((folder / "build.json").read_text())
    source = z.source_digest()
    if (
        info["source_sha256"] != source
        or info["step"] != "RE1-U"
        or info["compilers"] != list(ab.BUILDS.values())
        or info["sp_sha256"] != digest((ab.A / "build.json").read_bytes())
        or set(info["editions"]) != set(z.EDITIONS)
        or any(
            len({d["products"][c]["objects"] for d in info["editions"].values()}) != 1
            for c in ab.BUILDS.values()
        )
    ):
        raise ValueError("stale mainline or SP rebuild")
    for filename in ["baseline.tsv", "calls.tsv", "changes.tsv", "queues.tsv"]:
        if digest((folder / filename).read_bytes()) != info["ledgers"][filename]:
            raise ValueError("changed ledger: " + filename)
    calls = match.rows(folder / "calls.tsv")
    versions = {
        k: verify_detail(k, d, source, calls) for k, d in info["editions"].items()
    }
    layout = match.rows(Z / "layout.tsv")
    tables = match.rows(Z / "tables.tsv")
    baseline = match.rows(folder / "baseline.tsv")
    if [r["symbol"] for r in layout + tables] != [r["symbol"] for r in baseline]:
        raise ValueError("incomplete comparison")
    subjects = {r["symbol"]: r for r in layout + tables}
    funcs = {r["symbol"] for r in layout}
    targets = set(subjects) | {r["symbol"] for r in match.rows(Z / "imports.tsv")}
    changed = Counter()
    kinds = Counter()
    sites = set()
    for r in match.rows(folder / "changes.tsv"):
        n, offset, kind = r["symbol"], int(r["offset"], 0), r["kind"]
        if (
            not 0 <= offset < int(subjects[n]["size"])
            or offset & 3
            or (n, offset) in sites
            or kind not in KINDS.values()
            or r["target"] not in targets
            or (kind == "r32") == (n in funcs)
        ):
            raise ValueError("invalid relocation difference: " + n)
        sites.add((n, offset))
        changed[n] += 1
        kinds[kind] += 1
    sources = {p.stem: p for p in z.source_files() if p.suffix == ".c"}
    items = []
    shared = Counter()
    sp_layout = {r["symbol"]: r for r in ab.specs()[0]}
    sp_tables = {r["symbol"]: r for r in ab.specs()[1]}
    for row in baseline:
        n = row["symbol"]
        rec = subjects[n]
        hashes = [row[k + "_sha256"] for k in z.EDITIONS]
        if (
            any(len(bytes.fromhex(h)) != 32 for h in hashes)
            or (hashes[0] != hashes[1]) != bool(changed[n])
            or int(row["changed_words"]) != changed[n]
        ):
            raise ValueError("inconsistent mainline word count: " + n)
        compare = sp_layout if n in funcs else sp_tables
        first = row["first_sp_difference"]
        state = row["sp"]
        if (
            state not in ("identical", "relocated", "changed", "absent")
            or (state == "absent") != (n not in compare)
            or (state == "changed") != (first != "-")
            or (
                first != "-"
                and (
                    int(first, 0) & 3
                    or not 0
                    <= int(first, 0)
                    <= min(int(rec["size"]), int(compare[n]["size"]))
                )
            )
            or (
                state in ("relocated", "identical")
                and rec["size"] != compare[n]["size"]
            )
        ):
            raise ValueError("inconsistent SP correspondence: " + n)
        if n not in funcs:
            continue
        shared[state] += 1
        path = sources[rec["unit"]]
        src = (
            "../z/matching/"
            if path.parent == Z
            else "matching/" + path.parent.relative_to(match.HERE).as_posix() + "/"
        ) + path.name
        items.append(
            dict(
                name=n,
                original=rec["original"],
                best=rec["best"],
                size=int(rec["size"]),
                src=src.replace("matching/./", "matching/"),
                state=state,
                first=first,
                words=changed[n],
                hashes=hashes,
            )
        )
    if not funcs.issubset(sp_layout):
        raise ValueError("missing SP link")
    return dict(
        step=info["step"],
        versions=versions,
        objects=info["editions"]["original"]["objects"],
        items=items,
        shared=dict(shared),
        changes=dict(kinds),
        tables=len(tables),
        spOnly=[n for n in sp_layout if n not in funcs],
        queues=check_queues(match.rows(folder / "queues.tsv"), calls, layout),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    z.reference_options(parser)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--elf", type=Path, help="Special Disc ELF for the comparison")
    src.add_argument("--iso", type=Path, help="Special Disc ISO for the comparison")
    parser.add_argument("--sp-build", type=Path, required=True)
    parser.add_argument("--build", type=Path, required=True, help="b50 build directory")
    parser.add_argument(
        "--repeat", type=Path, required=True, help="b52 build directory"
    )
    promote(parser.parse_args())


if __name__ == "__main__":
    main()
