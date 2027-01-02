"""Look at the 16:9 battles of finished discs, all by numbers: run by hand, no
build waits for it.

    check_wide_discs.py [DISCS] [--editions sp original best] [--seen FILE]
                        [--base-dir DIR] [--all] [--reports DIR] [--packages DIR]

DISCS: folder with multilang-ED-release.iso and the multilang-ED.iso each was
made from (build/iso/test). Twelve questions, of every edition: is the picture past
4:3 whole (check_wide_picture.py), does a unit's shadow wait there alone
(push_wide_shadows.py), does a turning view expose a lower layer through the edge of its cover
(check_wide_caps.py), does the ground that 4:3 shows stay where it is
(check_wide_ground.py), do parts of it slide when a weapon's camera shakes
(check_wide_shake.py), do three different weapons of a triple attack cover each other
(check_wide_mixed.py), do returning TRI attacks regain their positions (check_wide_mounts.py),
do objects leaving the picture stop early (check_wide_exits.py), do the reviewed
first and last poses stay clear (check_wide_endpoints.py), do small parts reappear mid-shot
(check_wide_fragments.py), do the reviewed cut-ins, fades and moving
backings stay clear (check_wide_regressions.py), do dialogue
loops expose a cut (check_wide_dialogue.py), and is every drawn border as wide as 16:9 shows it
(check_wide_strips.py)? To look at a bake before it is packed, give
those the folder themselves. --base-dir selects a separate folder for the
source discs. --all includes shared members on every edition. --reports keeps
the raw findings, short sides (including allowances), and checks drawing
palettes and original texels against the finished discs. --packages verifies
the actual game code, tables and slots against each ED.pack before replay.

FILE (work/widesim/checked.json) keeps what was found, by the bytes of a member
and the checker's code: what is there already is not looked at again.
"""
import argparse
import csv
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

DOC = Path(__file__).resolve().parent
ROOT = DOC.parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/widescreen")]
from battle_data import offsets, slots  # noqa: E402
from make_packs import EDITIONS  # noqa: E402
from zh_hant.assemble_dual import Disc  # noqa: E402


def own(chinese, japanese):
    """(archive, member) of the scripts that a Chinese disc has otherwise, before anything is baked: those that
    make_packs.py bakes from it, and not from the Japanese."""
    for name in ("TWP", "TCI"):
        a, b = (slots(disc.read(f"BTL/{name}.BIN"), offsets(disc.read(f"BTL/{name}.SEG"))) for disc in (chinese, japanese))
        yield from ((name, n) for n, (x, y) in enumerate(zip(a, b, strict=True)) if x != y)


def japanese(edition):
    """The path that script_assets.py takes for the edition."""
    ask = "import script_assets; print(script_assets.JP)"
    return Path(subprocess.run([sys.executable, "-c", ask], env=os.environ | {"SRWZ_EDITION": edition}, cwd=DOC,
                               check=True, capture_output=True, text=True).stdout.strip())


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("discs", type=Path, nargs="?", default=ROOT / "build/iso/test")
    parser.add_argument("--editions", nargs="+", choices=EDITIONS, default=list(EDITIONS))
    parser.add_argument("--seen", type=Path, default=ROOT / "work/widesim/checked.json")
    parser.add_argument("--base-dir", type=Path)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--reports", type=Path)
    parser.add_argument("--packages", type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=8,
                        help="cap the worker count of each check")
    args = parser.parse_args()
    if args.reports:
        args.reports.mkdir(parents=True, exist_ok=True)
    base_dir = args.base_dir or args.discs
    discs = {e: ((args.discs / f"multilang-{e}-release.iso").resolve(),
                 (base_dir / f"multilang-{e}.iso").resolve()) for e in args.editions}
    if missing := [str(path) for pair in discs.values() for path in pair if not path.is_file()]:
        parser.error("no " + ", ".join(missing))
    failed = []
    with TemporaryDirectory() as folder:
        for edition, (finished, base) in discs.items():
            if args.packages:
                cmd = [sys.executable, ROOT / "tools/widescreen/check_battle.py",
                       base, args.packages / f"{edition}.pack", finished]
                if subprocess.run(cmd).returncode:
                    failed.append(f"check_battle.py {edition}")
                    continue
            table = Path(folder) / f"{edition}.csv"
            if args.all:
                selected = ["--only", "TWP", "TCI"]
            else:
                with table.open("w") as f:
                    csv.writer(f).writerows([("archive", "member"), *own(Disc(base), Disc(japanese(EDITIONS[edition])))])
                selected = ["--also", table]
            picture = ["--base", base, *selected, "--seen", args.seen.resolve()]
            strips = ["--packed", finished]
            if args.all:
                strips.append("--all")
            if args.reports:
                picture.extend(["--csv", args.reports / f"{edition}-picture.csv"])
                strips.extend(["--csv", args.reports / f"{edition}-strips.csv"])
            env = {k: v for k, v in os.environ.items() if k != "SRWZ_BAKED"} | {"SRWZ_EDITION": edition}
            for script, disc, more in (("check_wide_caps.py", finished, []),
                                       ("check_wide_ground.py", finished, []),
                                       ("check_wide_shake.py", finished, [
                                           "--csv", args.reports / f"{edition}-shake.csv",
                                           "--pictures", args.reports / "shake"] if args.reports else []),
                                       ("check_wide_mixed.py", finished, ["--base", base, *([
                                           "--csv", args.reports / f"{edition}-mixed.csv",
                                           "--pictures", args.reports / "mixed"] if args.reports else [])]),
                                       ("check_wide_mounts.py", finished, ["--tri-only"]),
                                       ("check_wide_mounts.py", finished, ["--reviewed"]),
                                       ("check_wide_picture.py", finished, picture),
                                       ("push_wide_shadows.py", base, ["--check", finished, "--seen", args.seen.resolve().with_name("shadows.json")]),
                                       ("check_wide_exits.py", finished, []),
                                       ("check_wide_endpoints.py", finished, []),
                                       ("check_wide_fragments.py", finished, []),
                                       ("check_wide_regressions.py", finished, [
                                           "--csv", args.reports / f"{edition}-regressions.csv"
                                       ] if args.reports else []),
                                       ("check_wide_dialogue.py", finished, []),
                                       ("check_wide_strips.py", base, strips)):
                began = time.perf_counter()
                cmd = [sys.executable, DOC / script, "--workers", str(args.workers), *more]
                if subprocess.run(cmd, env=env | {"SRWZ_DISC": str(disc)}).returncode:
                    failed.append(f"{script} {edition}")
                print(f"[{script} {edition}] {time.perf_counter() - began:.1f}s", flush=True)
            if args.reports:
                cmd = [sys.executable, DOC / "check_wide_art.py", "--base", base, "--csv",
                       args.reports / f"{edition}-art.csv", "--pictures", args.reports / "seams"]
                if subprocess.run(cmd, env=env | {"SRWZ_DISC": str(finished)}).returncode:
                    failed.append(f"check_wide_art.py {edition}")
    raise SystemExit("see above: " + ", ".join(failed) if failed else 0)


if __name__ == "__main__":
    main()
