"""Determine whether the SP .comment identifies the compiler or the linker."""

import argparse
from copy import copy
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile

import match


LINKERS = {
    "mwcps2-3.0b38-030307": "7bd36d23d9f71da967ef4ba5abfd3efba19cb1b8d825be40ec057e14213470bc",
    "mwcps2-3.0b50-030527": "351ca0473e4115020613511e951f8a15ba5e76bab69e59c7f542ec6d6376ed41",
    "mwcps2-3.0b52-030722": "351ca0473e4115020613511e951f8a15ba5e76bab69e59c7f542ec6d6376ed41",
}


def comment(data):
    (result,) = (
        data[pos : pos + size]
        for name, _, _, _, pos, size in match.elf_sections(data)
        if name == ".comment"
    )
    return result


def probe(source, compiler, original):
    args = copy(source)
    args.compiler = compiler
    linker = (args.tools / compiler / "mwldps2.exe").read_bytes()
    match.checked(linker, LINKERS[compiler], "mwldps2")
    with tempfile.TemporaryDirectory(dir=match.ROOT / "work") as tmp:
        stage = Path(tmp)
        (stage / "tag.c").write_text("int __start(void) {return 0;}\n")
        subprocess.run(
            [
                *match.container_prefix(args, stage),
                """
            qemu-i386 /wibo /cc/mwccps2.exe -nostdinc -O4,p -sdatathreshold 2 -c tag.c -o tag.o
            qemu-i386 /wibo /cc/mwldps2.exe -help all > linker.txt
            qemu-i386 /wibo /cc/mwldps2.exe -nostdlib -sdatathreshold 2 -main __start -o tag.elf tag.o
        """,
            ],
            check=True,
        )
        version = re.search(
            r"^Version (.+)$", (stage / "linker.txt").read_text(errors="replace"), re.M
        )[1]
        obj = comment((stage / "tag.o").read_bytes())
        final = comment((stage / "tag.elf").read_bytes())
        return dict(
            compiler=compiler,
            linker=version,
            object_tag=obj.rstrip(b"\x00").decode(),
            linked_tag=final.rstrip(b"\x00").replace(b"\x00", b" / ").decode(),
            comment_bytes=len(final),
            matches_sp=final == original,
            comment_sha256=hashlib.sha256(final).hexdigest(),
            linker_sha256=LINKERS[compiler],
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--elf", type=Path)
    source.add_argument("--iso", type=Path)
    parser.add_argument("--tools", type=Path, default=match.ROOT / "work/re1/match")
    parser.add_argument("--out", type=Path, default=match.ROOT / "work/re1/tags.tsv")
    parser.add_argument("--image", default="sdg-mwcc-qemu")
    parser.add_argument("--build", action="append", choices=sorted(LINKERS))
    args = parser.parse_args()
    original = comment(match.original_elf(args))
    rows = [probe(args, build, original) for build in args.build or LINKERS]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    match.write_report(args.out, rows)
    for row in rows:
        print(
            row["compiler"],
            row["object_tag"],
            "->",
            row["linked_tag"],
            "matches SP",
            row["matches_sp"],
        )


if __name__ == "__main__":
    main()
