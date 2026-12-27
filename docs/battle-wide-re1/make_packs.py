"""Bake the 16:9 battle data of all editions and pack it for the discs:
build/battle-wide/ED.pack, which a release takes in (tools/build_multilang.py).

What the Chinese discs leave as it was is baked from the Japanese ones: all of
SP, then of the original what is not the same there. The rest is baked from the
Chinese disc itself, and The Best's few other scripts with it. The backgrounds
all come from there; The Best takes the original's. Nothing is kept from an
earlier bake, and battle_data.pack demands a member baked from the very bytes the
disc has.

No pack is written if a member is too large or takes too many nodes
(bake_wide_library.py), or if the 16:9 picture is broken in a place that
wide-picture-known.csv does not list (check_wide_picture.py). To look at one,
bake it with bake_wide_library.py --only. What was looked at is kept beside the
packs, in checked.json: about 5 minutes the first time and after a change to
the checker or the baker's code, else only the members that changed.

usage: make_packs.py [DISCS] [--out DIR]
       DISCS: folder with multilang-ED.iso, as tools/build_multilang.py writes
       them (build/iso/test). Takes the Japanese discs, clang and the drawings.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

DOC = Path(__file__).resolve().parent
ROOT = DOC.parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/widescreen")]
from battle_data import pack, sources  # noqa: E402
from zh_hant.assemble_dual import Disc  # noqa: E402

EDITIONS = {"sp": "sp", "original": "original", "best": "original"}  # whose Japanese bake each starts from


def run(edition, disc, script, *args, baked=()):
    env = os.environ | {"SRWZ_EDITION": edition}
    for other in ("SRWZ_DISC", "SRWZ_BAKED"):
        env.pop(other, None)
    env |= {"SRWZ_DISC": str(disc)} if disc else {}
    env |= {"SRWZ_BAKED": os.pathsep.join(map(str, baked))} if baked else {}
    if subprocess.run([sys.executable, DOC / script, *args], env=env).returncode:
        raise SystemExit(f"{script} for {edition}: see above; nothing is packed")


def bake(discs, folder):
    """{edition: its folders, the table of each beside it; a later one goes before}"""
    def library(name, edition, disc, *more):
        run(edition, disc, "bake_wide_library.py", folder / f"{name}.csv", "--files", folder / name, *more)
        return folder / name
    japanese = {"sp": library("sp", "sp", None)}
    japanese["original"] = library("original", "original", None, "--sp", folder / "sp.csv", folder / "sp")
    out = {}
    for edition, base in EDITIONS.items():
        own, backgrounds = f"own-{edition}", [folder / f"tbg-{e}" for e in dict.fromkeys((base, edition))]
        run(edition, discs[edition], "bake_wide_backgrounds.py", backgrounds[-1],
            *(("--but", f"{backgrounds[0]}.csv") if len(backgrounds) > 1 else ()))
        out[edition] = [japanese[base], library(own, edition, discs[edition], "--but", folder / f"{base}.csv"), *backgrounds]
    return out


def check(discs, folders, seen):
    for edition, (japanese, own, *_) in folders.items():
        run(edition, discs[edition], "check_wide_picture.py", "--also", f"{own}.csv", "--seen", seen, baked=(own, japanese))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("discs", type=Path, nargs="?", default=ROOT / "build/iso/test")
    parser.add_argument("--out", type=Path, default=ROOT / "build/battle-wide")
    args = parser.parse_args()
    discs = {edition: (args.discs / f"multilang-{edition}.iso").resolve() for edition in EDITIONS}
    missing = [str(path) for path in discs.values() if not path.is_file()]
    if missing:
        parser.error("no " + ", ".join(missing) + ": build them with tools/build_multilang.py")
    made_by = sources()
    (ROOT / "work").mkdir(exist_ok=True)
    with TemporaryDirectory(dir=ROOT / "work") as folder:  # about 3 GB
        folders = bake(discs, Path(folder))
        check(discs, folders, args.out / "checked.json")
        if sources() != made_by:
            raise SystemExit("the baker's sources changed meanwhile: run it again")
        for edition, disc in discs.items():
            pack(Disc(disc), args.out / f"{edition}.pack", folders[edition], made_by)


if __name__ == "__main__":
    main()
