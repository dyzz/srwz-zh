"""Bake the 16:9 battle data of all editions and pack it for the discs:
build/battle-wide/ED.pack, which a release takes in (tools/build_multilang.py).

What the Chinese discs leave as it was is baked from the Japanese ones: all of
SP, then of the original what is not the same there. The rest is baked from the
Chinese disc itself, and The Best's few other scripts with it. The backgrounds
all come from there; The Best takes the original's. Nothing is kept from an
earlier bake, and battle_data.pack demands a member baked from the very bytes the
disc has.

No pack is written if a member is too large or takes too many nodes
(bake_wide_library.py), or if two that a split turn plays at once take too many
(check_split_turns.py): such a disc would not run. How the picture looks is not
asked here: check_wide_discs.py does that by itself.

usage: make_packs.py [DISCS] [--out DIR]
       DISCS: folder with multilang-ED.iso, as tools/build_multilang.py writes
       them (build/iso/test). Takes the Japanese discs, clang and the drawings.
       SRWZ_WORKERS limits both baking and packing, across all editions.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

DOC = Path(__file__).resolve().parent
ROOT = DOC.parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/widescreen")]
from battle_data import pack, sources  # noqa: E402
from zh_hant.assemble_dual import Disc  # noqa: E402

EDITIONS = {"sp": "sp", "original": "original", "best": "original"}  # whose Japanese bake each starts from


def workers():
    return max(1, min(8, int(os.environ.get("SRWZ_WORKERS", "8"))))


def run(edition, disc, script, *args, baked=()):
    env = os.environ | {"SRWZ_EDITION": edition}
    for other in ("SRWZ_DISC", "SRWZ_BAKED"):
        env.pop(other, None)
    env |= {"SRWZ_DISC": str(disc)} if disc else {}
    env |= {"SRWZ_BAKED": os.pathsep.join(map(str, baked))} if baked else {}
    began = time.perf_counter()
    failed = subprocess.run([sys.executable, DOC / script, "--workers", str(workers()), *args], env=env).returncode
    print(f"[{script} {edition}] {time.perf_counter() - began:.1f}s", flush=True)
    if failed:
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


def check(discs, folders):
    for edition, (japanese, own, *_) in folders.items():
        run(edition, discs[edition], "check_split_turns.py", baked=(own, japanese))


def pack_jobs(limit):
    """Divide the compression workers between the concurrent pack writers.
    The original and The Best share most members and run in one writer.
    """
    groups = (("sp",), ("original", "best"))
    if limit == 1:
        return [(group, 1) for group in groups]
    return [(groups[0], limit // 2), (groups[1], limit - limit // 2)]


def write(editions, discs, out, folders, made_by, count):
    done = {}
    for edition in editions:
        began = time.perf_counter()
        pack(Disc(discs[edition]), out / f"{edition}.pack", folders[edition], made_by, done, workers=count)
        print(f"[pack {edition}] {time.perf_counter() - began:.1f}s", flush=True)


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
        check(discs, folders)
        if sources() != made_by:
            raise SystemExit("the baker's sources changed meanwhile: run it again")
        limit = workers()
        with ProcessPoolExecutor(min(2, limit), get_context("spawn")) as pool:
            for job in [pool.submit(write, editions, discs, args.out, folders, made_by, count)
                        for editions, count in pack_jobs(limit)]:
                job.result()


if __name__ == "__main__":
    main()
