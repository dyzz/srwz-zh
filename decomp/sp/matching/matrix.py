"""Rebuild the RE1-B sample on a fixed set of MWCCPS2 compiler profiles."""

import argparse
import collections
import dataclasses
import hashlib
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import match


@dataclasses.dataclass(frozen=True)
class Profile:
    compiler: str
    opt: str = "4,p"
    sdata: int = 2
    depth: str = "5"
    exceptions: str = "off"
    propagation: str = "local"
    intrinsics: str = "default"
    zero_based: bool = False


def profiles():
    builds = list(
        dict.fromkeys(r["build"] for r in match.rows(match.HERE / "toolchains.tsv"))
    )
    for build in builds:
        for opt in ("4,p", "3,p"):
            yield Profile(build, opt)
    for build in (b for b in builds if b.endswith(("030527", "030722"))):
        for opt in ("2,p", "3", "3,s", "4", "4,s"):
            yield Profile(build, opt)
        yield Profile(build, opt="3,p", intrinsics="on")
        yield Profile(build, opt="4,p", intrinsics="off")
        for size in (0, 1, 3, 4, 5, 6, 7, 8):
            yield Profile(build, sdata=size)
        for mode in ("default", "off"):
            yield Profile(build, propagation=mode)
        for depth in ("default", "1", "2", "3", "4", "6", "7", "8"):
            yield Profile(build, depth=depth)
        yield Profile(build, exceptions="on")
    for build in (b for b in builds if b.endswith(("020926", "030307"))):
        yield Profile(build, zero_based=True)


def run(profile, args, text, layout, tables):
    options = dict(
        dataclasses.asdict(profile),
        tools=args.tools,
        image=args.image,
        with_catalog=False,
    )
    units = sorted({r["unit"] for r in layout + tables})
    with tempfile.TemporaryDirectory(dir=match.ROOT / "work") as folder:
        stage = Path(folder)
        match.compile_sources(SimpleNamespace(**options), stage, survey=True)
        built = {}
        errors = {}
        notes = []
        comment = "-"
        for unit in units:
            obj = stage / (unit + ".o")
            if (stage / (unit + ".failed")).exists() or not obj.exists():
                errors[unit] = "COMPILE"
                log = next(stage.glob(unit + ".c*.log"))
                notes.append(log.read_text(errors="replace"))
                continue
            if comment == "-":
                m = re.search(rb"MW MIPS C Compiler \(([.0-9]+)\)", obj.read_bytes())
                if m:
                    comment = m[1].decode()
            try:
                group = dict(match.link(stage, unit, layout, tables, survey=True))
            except subprocess.CalledProcessError as exc:
                errors[unit] = "LINK"
                notes.append((exc.stderr or b"").decode(errors="replace"))
            except ValueError as exc:
                errors[unit] = "SYMBOL"
                notes.append(str(exc))
            else:
                built.update(group)
        details = []
        for rows in (layout, tables):
            details.extend(
                match.report([r for r in rows if r["unit"] not in errors], built, text)
            )
        if built:
            raise ValueError(f"unexpected output {list(built)}")
        matched = [r for r in details if r["status"] == "MATCH"]
        hits = [r for r in matched if "section" not in r]
        data = len(matched) - len(hits)
        joined = "-"
        digest = "-"
        if len(matched) == len(layout) + len(tables):
            match.verify_joined(stage, layout, text, tables)
            joined = "MATCH"
            digest = hashlib.sha256((stage / "joined.elf").read_bytes()).hexdigest()
        counts = collections.Counter(errors.get(r["unit"]) for r in layout)

        def examples(source):
            return " | ".join(source[:5]) or "-"

        mismatches = [
            r["symbol"] + " " + r["status"] + " " + r["first_difference"]
            for r in details
            if r["status"] != "MATCH"
        ]
        row = dict(
            **dataclasses.asdict(profile),
            comment=comment,
            functions=len(hits),
            code_bytes=sum(int(r["size"]) for r in hits),
            tables=data,
            joined=joined,
            compile_errors=counts["COMPILE"],
            link_errors=counts["LINK"],
            symbol_errors=counts["SYMBOL"],
            first_differences=examples(mismatches),
            first_errors=examples([unit + " " + err for unit, err in errors.items()]),
            joined_sha256=digest,
        )
        tag = "-".join(map(str, dataclasses.astuple(profile)))
        if notes:
            (args.out / (tag + ".log")).write_text("\n".join(notes))
        if details:
            match.write_report(
                args.out / (tag + ".tsv"),
                [
                    {
                        k: r.get(k, "")
                        for k in (
                            "unit",
                            "symbol",
                            "address",
                            "size",
                            "compiled",
                            "status",
                            "first_difference",
                            "compiled_sha256",
                        )
                    }
                    for r in details
                ],
            )
        row["compared"] = len(details)
        row["details_sha256"] = (
            hashlib.sha256((args.out / (tag + ".tsv")).read_bytes()).hexdigest()
            if details
            else "-"
        )
        print(tag, len(hits), data, joined, flush=True)
        return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--elf", type=Path)
    source.add_argument("--iso", type=Path)
    parser.add_argument("--out", type=Path, default=match.ROOT / "work/re1/matrix")
    parser.add_argument("--tools", type=Path, default=match.ROOT / "work/re1/match")
    parser.add_argument("--image", default="sdg-mwcc-qemu")
    parser.add_argument("--jobs", type=int, choices=range(1, 9), default=3)
    parser.add_argument(
        "--build",
        action="append",
        help="restrict to compiler date suffix (e.g. 030527)",
    )
    args = parser.parse_args()
    text = match.reference(args)
    args.out.mkdir(parents=True, exist_ok=True)
    layout = match.rows(match.HERE / "layout.tsv")
    tables = match.rows(match.HERE / "tables.tsv")
    trials = [
        p
        for p in profiles()
        if not args.build or p.compiler.endswith(tuple(args.build))
    ]
    if not trials:
        parser.error("no profiles selected")
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        data = []
        for row in pool.map(lambda p: run(p, args, text, layout, tables), trials):
            data.append(row)
            match.write_report(args.out / "matrix.tsv", data)
    print(
        len(data),
        "profiles,",
        sum(r["joined"] == "MATCH" for r in data),
        "joined matches",
    )


if __name__ == "__main__":
    main()
